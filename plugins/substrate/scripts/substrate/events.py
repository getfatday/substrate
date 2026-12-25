"""Derive the change events of a repository's typed files from its git history.

    python3 -m scripts.substrate.events [-C REPO] derive [RANGE]
    python3 -m scripts.substrate.events [-C REPO] log [RANGE] [--type KIND] [--op OP] [--document TEXT] [--since ISO]
    python3 -m scripts.substrate.events --version

Git history is the log, and an event is one typed file's change in one commit, diffed against the
commit's first parent. Events are never stored: the same history derives the same events on every
clone. Both commands print a JSON array of events, oldest first, with sorted keys. `log` keeps the
events every filter matches. An error prints `error: ...` on stderr and exits 1.

A file is typed when it binds to a kind before or after the change, as the manifest at that commit
binds it: by a collection glob, else by its discriminator key (`type` when the commit holds no
manifest). Nothing under .substrate/, .claude/ or .config/ is a document. A change of the kind's
status field, `status` unless its definition's `status-field` names another, is a status change.
The full model is skills/events/references/event-model.md.
"""
from __future__ import annotations

import argparse
import datetime
import enum
import json
import posixpath
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TextIO

from . import bind, parse
from .model import MANIFEST, Collection, Format

VERSION = "0.1.0"
MANIFEST_PATH = ".substrate/manifest.md"
# Substrate's folder, Claude's, and the document plugin's: configuration, never documents.
EXCLUDED = (bind.HOME, bind.CLAUDE, ".config/")
STATUS = "status"
DOCUMENTS = tuple(f"*{f.suffix}" for f in Format)  # the pathspecs of every file a kind can read


class GitError(RuntimeError):
    """Git cannot answer: not a repository, a bad range, an unreadable object."""


class Op(enum.Enum):
    CREATED = "created"
    DELETED = "deleted"
    RENAMED = "renamed"
    STATUS_CHANGED = "status-changed"
    UPDATED = "updated"


@dataclass(frozen=True)
class Commit:
    sha: str
    parent: str | None  # the first parent, None for a root commit
    ts: str  # the author date in UTC, such as 2026-03-01T12:00:00Z
    actor: str  # `Name <email>`
    message: str  # the subject line


@dataclass(frozen=True)
class Change:
    """One markdown file in a commit's diff against its first parent, as git's name-status reads it."""

    status: str  # A, M, D, T, or R / C followed by a score
    path: str
    old: str | None = None  # the source path of a rename or a copy


Value = str | list[str]


@dataclass(frozen=True)
class Event:
    commit: Commit
    document: str
    type: str | None
    op: Op
    changes: tuple[dict[str, object], ...]
    seq: int
    from_path: str | None = None

    @property
    def id(self) -> str:
        return f"{self.commit.sha}:{self.document}:{self.seq}"

    def json(self) -> dict[str, object]:
        out = {
            "id": self.id,
            "ts": self.commit.ts,
            "commit": self.commit.sha,
            "actor": self.commit.actor,
            "document": self.document,
            "type": self.type,
            "op": self.op.value,
            "changes": list(self.changes),
            "message": self.commit.message,
            "seq": self.seq,
        }
        if self.from_path is not None:
            out["from-path"] = self.from_path
        return out


# ---------------------------------------------------------------- git


class Git:
    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def run(self, *args: str, stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["git", "-C", str(self.repo), *args], input=stdin, capture_output=True)

    def out(self, *args: str, stdin: bytes | None = None) -> bytes:
        r = self.run(*args, stdin=stdin)
        if r.returncode:
            raise GitError(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
        return r.stdout

    def ensure(self) -> None:
        r = self.run("rev-parse", "--git-dir")
        if r.returncode:
            raise GitError(f"{str(self.repo)!r} is not a git repository: {r.stderr.decode('utf-8', 'replace').strip()}")

    def commits(self, rev_range: str | None) -> list[Commit]:
        """Every commit on the first-parent chain that changes a markdown or tsv file, oldest first."""
        sep = "\x1f"
        args = ["log", "--first-parent", "--reverse", "-z", f"--format={sep.join(['%H', '%P', '%aI', '%an <%ae>', '%s'])}"]
        r = self.run(*args, *([rev_range] if rev_range else []), "--", *DOCUMENTS)
        if r.returncode:
            err = r.stderr.decode("utf-8", "replace")
            if not rev_range and ("does not have any commits yet" in err or "bad default revision" in err):
                return []
            raise GitError(f"git log failed: {err.strip()}")
        out = []
        for record in r.stdout.decode("utf-8", "replace").split("\0"):
            parts = record.strip("\n").split(sep)
            if len(parts) == 5:
                sha, parents, ts, actor, message = parts
                out.append(Commit(sha, parents.split()[0] if parents.split() else None, utc(ts), actor, message))
        return out

    def changes(self, commit: Commit) -> list[Change]:
        """The commit's markdown and tsv files against its first parent, or against the empty tree when it
        has none or the parent is past a shallow clone's boundary."""
        base = ("diff-tree", "--no-commit-id", "-r", "-M", "--name-status", "-z")
        r = self.run(*base, commit.parent, commit.sha, "--", *DOCUMENTS) if commit.parent else None
        raw = r.stdout if r is not None and r.returncode == 0 else self.out(*base, "--root", commit.sha, "--", *DOCUMENTS)
        tokens = raw.decode("utf-8", "replace").split("\0")
        out, i = [], 0
        while i < len(tokens):
            status = tokens[i]
            if not status:
                i += 1
            elif status[0] in "RC" and i + 2 < len(tokens):
                out.append(Change(status, tokens[i + 2], tokens[i + 1]))
                i += 3
            elif status[0] not in "RC" and i + 1 < len(tokens):
                out.append(Change(status, tokens[i + 1]))
                i += 2
            else:
                break
        return out

    def texts(self, specs: Sequence[tuple[str, str]]) -> list[str | None]:
        """The text of each (revision, path), None where the revision holds no such file."""
        batched = [s for s in specs if "\n" not in s[1]]
        query = "".join(f"{rev}:{path}\n" for rev, path in batched).encode()
        out = self.out("cat-file", "--batch", stdin=query) if batched else b""
        found: dict[tuple[str, str], str | None] = {}
        pos = 0
        for spec in batched:
            end = out.index(b"\n", pos)
            header = out[pos:end].split()
            pos = end + 1
            if header[-1] in (b"missing", b"ambiguous") or len(header) != 3:
                found[spec] = None
                continue
            size = int(header[2])
            found[spec] = out[pos : pos + size].decode("utf-8", "replace") if header[1] == b"blob" else None
            pos += size + 1
        for rev, path in specs:
            if (rev, path) not in found:  # a path cat-file's line protocol cannot carry
                r = self.run("show", f"{rev}:{path}")
                found[(rev, path)] = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
        return [found[s] for s in specs]


def utc(ts: str) -> str:
    return datetime.datetime.fromisoformat(ts).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- reading a file: lenient, since history holds files no check passed


@dataclass(frozen=True)
class Text:
    lines: tuple[str, ...]

    @staticmethod
    def of(text: str | None) -> Text | None:
        return None if text is None else Text(tuple(text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n")))

    @cached_property
    def end(self) -> int | None:
        """The closing fence's line index, None when the file opens no frontmatter or never closes it."""
        if not self.lines or self.lines[0].strip() != "---":
            return None
        return next((i for i in range(1, len(self.lines)) if self.lines[i].strip() == "---"), None)

    @cached_property
    def frontmatter(self) -> dict[str, Value]:
        """Each top-level key's value as written: a string, or a list from `[a, b]` or `- item` lines.
        Nested mappings and multi-line scalars are skipped, never refused."""
        if self.end is None:
            return {}
        out: dict[str, Value] = {}
        i = 1
        while i < self.end:
            raw = self.lines[i]
            i += 1
            if not raw.strip() or raw.strip().startswith("#") or raw[:1].isspace() or ":" not in raw:
                continue
            key, _, rest = raw.partition(":")
            key, rest = key.strip(), rest.strip()
            if rest.startswith("[") and rest.endswith("]"):
                inner = rest[1:-1].strip()
                out[key] = [_unquote(p.strip()) for p in inner.split(",")] if inner else []
            elif rest:
                out[key] = _unquote(rest)
            else:
                items = []
                while i < self.end and ((item := self.lines[i].strip()) == "-" or item.startswith("- ")):
                    items.append(_unquote(item[2:].strip()))
                    i += 1
                out[key] = items if items else ""
        return out

    @cached_property
    def sections(self) -> dict[str, str]:
        """Each `##` section's body, stripped, headings and fences read as `check` reads them.
        A repeated heading keeps its last body."""
        out: dict[str, str] = {}
        current, body, fence = None, [], None
        for line in self.lines[(self.end + 1 if self.end is not None else 0) :]:
            m = parse.FENCE.match(line)
            heading = None
            if fence is None and m:
                fence = m.group(1)
            elif fence is not None:
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end() :].strip():
                    fence = None
            else:
                heading = parse.H2.fullmatch(line)
            if heading:
                if current is not None:
                    out[current] = "\n".join(body).strip()
                current, body = heading.group(1), []
            elif current is not None:
                body.append(line)
        if current is not None:
            out[current] = "\n".join(body).strip()
        return out


def _unquote(value: str) -> str:
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value


# ---------------------------------------------------------------- which files are typed, as a commit's manifest says


@dataclass(frozen=True)
class Schema:
    """How one commit binds its files to kinds."""

    discriminator: str = "type"
    collections: tuple[tuple[re.Pattern[str], Collection], ...] = ()
    ignore: tuple[re.Pattern[str], ...] = ()
    operations: frozenset[str] = frozenset()
    status: dict[str, str] = field(default_factory=dict)  # kind -> its status field, where not `status`
    tsv: frozenset[str] = frozenset()  # the kinds whose files are tsv

    def kind(self, path: str, text: Text | None) -> str | None:
        """The kind the file binds to, None when it is untyped, not a document, or of the other
        format than its kind reads: a tsv kind reads .tsv files, every other kind .md files."""
        if text is None or posixpath.dirname(path) + "/" in self.operations:
            return None
        folders = [path[: i + 1] for i, ch in enumerate(path) if ch == "/"]
        if any(rx.fullmatch(p) for rx in self.ignore for p in [*folders, path]):
            return None
        tsv = path.endswith(Format.TSV.suffix)
        binding = bind.bind(path, {} if tsv else text.frontmatter, self.discriminator, [(rx, c) for rx, c in self.collections if (c.kind in self.tsv) == tsv])
        return None if binding is None else binding.kind

    def status_field(self, kind: str | None) -> str:
        return self.status.get(kind or "", STATUS)


def schema(git: Git, rev: str) -> Schema:
    """The schema at `rev`: its manifest's discriminator, collections, ignore list and kinds. The
    default when the revision holds no manifest, or one that does not parse."""
    (text,) = git.texts([(rev, MANIFEST_PATH)])
    if text is None:
        return Schema()
    try:
        f = parse.extract(MANIFEST.fields, parse.parse_document(text))
        collections = tuple((bind.glob_regex(r["glob"]), Collection(r["glob"], r["kind"])) for r in f.get("collections") or [])
        ignore = tuple(bind.glob_regex(g) for g in f.get("ignore") or [])
        kinds = {r["name"]: posixpath.normpath(posixpath.join(posixpath.dirname(MANIFEST_PATH), r["path"])) for r in f.get("kinds") or []}
    except (parse.ParseError, ValueError, KeyError, TypeError, AttributeError):
        return Schema()
    defined = {}
    for name, text in zip(kinds, git.texts([(rev, p) for p in kinds.values()])):
        try:
            defined[name] = (parse.parse_document(text).frontmatter or {}) if text else {}
        except parse.ParseError:
            defined[name] = {}

    def status_field(name: object) -> str:
        """The kind's own `status-field`, else the nearest one its `extends` chain names."""
        seen = set()
        while isinstance(name, str) and name in defined and name not in seen:
            seen.add(name)
            if "status-field" in defined[name]:
                own = defined[name]["status-field"]
                return own if isinstance(own, str) else STATUS
            name = defined[name].get("extends")
        return STATUS

    status = {name: s for name in kinds if (s := status_field(name)) != STATUS}
    tsv = frozenset(name for name in kinds if defined[name].get("format") == Format.TSV.value)
    return Schema(str(f["discriminator"]), collections, ignore, bind.operations(MANIFEST_PATH, kinds.items()), status, tsv)


# ---------------------------------------------------------------- events


def field_deltas(before: dict[str, Value], after: dict[str, Value]) -> list[dict[str, object]]:
    return [{"field": k, "from": before.get(k), "to": after.get(k)} for k in sorted(before.keys() | after.keys()) if before.get(k) != after.get(k)]


def section_deltas(before: dict[str, str], after: dict[str, str]) -> list[dict[str, object]]:
    out = []
    for name in sorted(before.keys() | after.keys()):
        if name not in before:
            out.append({"section": name, "change": "added"})
        elif name not in after:
            out.append({"section": name, "change": "removed"})
        elif before[name] != after[name]:
            out.append({"section": name, "change": "modified"})
    return out


@dataclass(frozen=True)
class Draft:
    """An event before its commit assigns its seq."""

    document: str
    type: str | None
    op: Op
    changes: tuple[dict[str, object], ...]
    from_path: str | None


def draft(change: Change, before: Text | None, after: Text | None, then: Schema, now: Schema) -> Draft | None:
    """The event for one changed file, None when it lands outside the documents or is typed neither before nor after."""
    if change.path.startswith(EXCLUDED):
        return None
    old = change.old or change.path
    kind_before, kind_after = then.kind(old, before), now.kind(change.path, after)
    if kind_before is None and kind_after is None:
        return None
    code = change.status[0]
    if code == "R" and before is None:
        code = "A"  # a rename whose source is unreadable reads as a creation, not an every-field delta
    fields = field_deltas(before.frontmatter if before else {}, after.frontmatter if after else {})
    status = now.status_field(kind_after) if kind_after is not None else then.status_field(kind_before)
    if code == "A":
        op = Op.CREATED
    elif code == "D":
        op = Op.DELETED
    elif code == "R":
        op = Op.RENAMED
    elif any(d["field"] == status for d in fields):
        op = Op.STATUS_CHANGED
    else:
        op = Op.UPDATED
    changes = () if op in (Op.CREATED, Op.DELETED) else tuple(fields + section_deltas(before.sections if before else {}, after.sections if after else {}))
    return Draft(change.path, kind_after or kind_before or None, op, changes, change.old if op is Op.RENAMED else None)


def derive(repo: Path, rev_range: str | None = None) -> list[Event]:
    """Every event in the range, oldest first. Raises GitError when git cannot read it."""
    git = Git(repo)
    git.ensure()
    schemas: dict[str, Schema] = {}

    def at(rev: str | None) -> Schema:
        if rev is None:
            return Schema()
        if rev not in schemas:
            schemas[rev] = schema(git, rev)
        return schemas[rev]

    events: list[Event] = []
    for commit in git.commits(rev_range):
        changes = sorted(git.changes(commit), key=lambda c: c.path.encode("utf-8"))
        specs = []
        for c in changes:
            reads_before = c.status[0] != "A" and commit.parent is not None
            specs += [(commit.parent, c.old or c.path) if reads_before else None, (commit.sha, c.path) if c.status[0] != "D" else None]
        wanted = [s for s in specs if s is not None]
        texts = iter(git.texts(wanted))
        read = [Text.of(next(texts)) if s is not None else None for s in specs]
        then, now = at(commit.parent), at(commit.sha)
        drafts = [d for i, c in enumerate(changes) if (d := draft(c, read[2 * i], read[2 * i + 1], then, now))]
        events += [Event(commit, d.document, d.type, d.op, d.changes, seq, d.from_path) for seq, d in enumerate(drafts)]
    return events


@dataclass(frozen=True)
class Query:
    type: str | None = None
    op: Op | None = None
    document: str | None = None
    since: str | None = None  # a UTC timestamp in the events' own form

    def matches(self, e: Event) -> bool:
        return (
            (self.type is None or e.type == self.type)
            and (self.op is None or e.op is self.op)
            and (self.document is None or self.document in e.document)
            and (self.since is None or e.commit.ts >= self.since)
        )


def dump(events: list[Event]) -> str:
    return json.dumps([e.json() for e in events], indent=2, sort_keys=True) + "\n"


# ---------------------------------------------------------------- the command line


def since(value: str) -> str:
    """An ISO date or time, as the UTC timestamp events carry. A time without an offset is UTC."""
    try:
        moment = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"`{value}` is not an ISO date or time, such as 2026-05-01") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def revision_range(value: str) -> str:
    if value.startswith("-"):
        raise argparse.ArgumentTypeError(f"`{value}` is not a revision range, such as main~20..main")
    return value


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="events", description="Derive the change events of a repository's typed files from its git history.")
    p.add_argument("--version", action="version", version=f"events.py {VERSION}")
    p.add_argument("-C", "--repo", type=Path, default=Path("."), help="the git repository (default: the current folder)")
    sub = p.add_subparsers(dest="command", required=True)
    for name, text in (("derive", "print every event as JSON"), ("log", "print the events every filter matches")):
        s = sub.add_parser(name, help=text)
        s.add_argument("range", nargs="?", type=revision_range, help="a git revision range, such as main~20..main (default: all of HEAD)")
        if name == "log":
            s.add_argument("--type", help="only this kind")
            s.add_argument("--op", choices=[o.value for o in Op], help="only this operation")
            s.add_argument("--document", help="only documents whose path holds this text")
            s.add_argument("--since", type=since, help="only events at or after this ISO date or time")
    return p


def main(argv: list[str] | None = None, out: TextIO | None = None) -> int:
    args = parser().parse_args(argv)
    out = out or sys.stdout
    try:
        events = derive(args.repo, args.range)
    except GitError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if args.command == "log":
        q = Query(args.type, Op(args.op) if args.op else None, args.document, args.since)
        events = [e for e in events if q.matches(e)]
    out.write(dump(events))
    return 0


if __name__ == "__main__":
    sys.exit(main())
