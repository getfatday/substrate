"""`python3 .substrate/substrate supersession scan|fix --portfolio ROOT [--type KIND]`

Check the reserved supersession fields across a host's instances. A file that replaces another
names it in `supersedes`; the replaced file names its successor in `superseded-by`. `scan` reports:

    missing-back-link   A supersedes B, and B's superseded-by does not name A
    missing-forward     B is superseded by A, and A's supersedes does not name B
    orphan-forward      a supersedes link that names no file
    orphan-back-link    a superseded-by link that names no file
    cycle               following supersedes from a file leads back to it

A link may be an instance's id, Substrate's own form, a wikilink `[[path]]` from the root, or a
markdown link from the file's folder (lint.Host.resolve). `fix` writes the missing half of each
missing-back-link and missing-forward pair, as the target's id, and `supersedes-propagated: true`
on the successor. It sets the replaced file's status to `superseded` when its kind's lifecycle has
that state and reaches it from the file's state, so the write is one `check` accepts. It refuses
cycles, orphans, and a pair whose missing half would overwrite a link to some other file, with
every other pair on that file, and names each file it refused with the reason under `refusals`.
A rerun writes nothing.

Both exit 2 when ROOT is missing or holds no manifest, and 0 otherwise. `scan` prints a report,
`# clean` when there is nothing to report; `fix` prints its counts as JSON.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import lint, parse
from .lint import Host

SUPERSEDES, SUPERSEDED_BY, PROPAGATED = "supersedes", "superseded-by", "supersedes-propagated"
SUPERSEDED = "superseded"
# A value a frontmatter line holds bare. Anything else is written in double quotes.
BARE = re.compile(r"[\w][\w./-]*")


@dataclass(frozen=True)
class Link:
    """A link field's value and the host path of the file it names, None when it names none."""

    raw: str
    target: str | None


@dataclass(frozen=True)
class Record:
    """One instance's supersession fields."""

    path: str
    kind: str
    supersedes: Link | None
    superseded_by: Link | None
    propagated: bool


@dataclass(frozen=True)
class Finding:
    kind: str
    doc: str
    detail: str
    extra: dict = field(default_factory=dict)


@dataclass
class Counts:
    propagated: int = 0
    skipped: int = 0
    refused: int = 0
    refusals: list[dict[str, str]] = field(default_factory=list)  # one {file, reason} per refusal, so a person knows what to settle
    errors: list[str] = field(default_factory=list)

    def refuse(self, file: str, reason: str) -> None:
        self.refused += 1
        self.refusals.append({"file": file, "reason": reason})


def _link(host: Host, path: str, name: str) -> Link | None:
    inst = host.by_path[path]
    found = lint.values(inst.frontmatter.get(name))
    return Link(found[0], host.resolve(inst.file, found[0])) if found else None


def record(host: Host, path: str) -> Record:
    inst = host.by_path[path]
    return Record(path, inst.kind, _link(host, path, SUPERSEDES), _link(host, path, SUPERSEDED_BY), inst.frontmatter.get(PROPAGATED) is True)


def records(host: Host, kind: str | None = None) -> dict[str, Record]:
    """Every instance that names a supersession link, by host path, of one kind when `kind` is given."""
    out = {}
    for inst in host.instances:
        if kind and inst.kind != kind:
            continue
        r = record(host, inst.path)
        if r.supersedes or r.superseded_by:
            out[inst.path] = r
    return out


def cycles(recs: dict[str, Record]) -> dict[str, list[str]]:
    """Each record on a supersedes cycle, with the cycle from it back to it, as documents."""
    out: dict[str, list[str]] = {}
    for start in recs:
        chain, cur = [start], start
        while (r := recs.get(cur)) and r.supersedes and r.supersedes.target:
            nxt = r.supersedes.target
            if nxt == start:
                out[start] = [lint.doc(p) for p in chain + [start]]
                break
            if nxt in chain:
                break
            chain.append(nxt)
            cur = nxt
    return out


def scan(host: Host, kind: str | None = None) -> tuple[dict[str, Record], list[Finding]]:
    recs = records(host, kind)
    looped = cycles(recs)
    found: list[Finding] = []
    for path, r in recs.items():
        me = lint.doc(path)
        if path in looped:
            found.append(Finding("cycle", me, f"supersession cycle: {' -> '.join(looped[path])}", {"chain": looped[path]}))
        for link, orphan, missing, back in ((r.supersedes, "orphan-forward", "missing-back-link", "superseded_by"), (r.superseded_by, "orphan-back-link", "missing-forward", "supersedes")):
            if link is None:
                continue
            name = SUPERSEDES if back == "superseded_by" else SUPERSEDED_BY
            if link.target is None:
                found.append(Finding(orphan, me, f"{name} names {link.raw!r}, which is no file", {"target": link.raw}))
                continue
            other = recs.get(link.target)
            answer = getattr(other, back) if other else None
            if (answer is None or answer.target != path) and path not in looped:
                them = lint.doc(link.target)
                found.append(Finding(missing, me, f"{name} names {them}, whose {SUPERSEDED_BY if back == 'superseded_by' else SUPERSEDES} does not name {me}", {"target": link.target}))
    return recs, found


# ---------------------------------------------------------------- fix


def literal(value: str) -> str:
    return value if BARE.fullmatch(value) and value not in parse.RESERVED else json.dumps(value)


def put(text: str, name: str, value: str) -> str:
    """The text with frontmatter `name` set to the literal `value`, its other lines as they were."""
    raw, body, _ = parse.split_frontmatter(text)
    if raw is None:
        raise ValueError("the file has no frontmatter")
    lines = raw.split("\n") if raw else []
    line = f"{name}: {value}"
    at = next((n for n, x in enumerate(lines) if re.match(rf"{re.escape(name)}:(\s|$)", x)), None)
    if at is None:
        lines.append(line)
    else:
        end = at + 1
        while end < len(lines) and (lines[end][:1] in (" ", "\t") or lines[end].startswith("- ")):
            end += 1
        lines[at:end] = [line]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def write(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-supersession.", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def superseded(host: Host, path: str) -> str | None:
    """The status field to set to `superseded` on the replaced file, or None when its kind cannot hold it from the state it is in."""
    inst = host.by_path.get(path)
    kind = host.kinds.get(inst.kind) if inst else None
    life = kind.lifecycle if kind else None
    if life is None:
        return None
    states = {to for _, to in life.moves}
    now = inst.fields.get(life.field)
    if SUPERSEDED not in states or not (now not in states or now == SUPERSEDED or SUPERSEDED in life.reachable(now)):
        return None
    return life.field


def _set(path: Path, changes: list[tuple[str, str]]) -> bool:
    """Write each (field, literal) into the file's frontmatter. Returns whether it wrote."""
    if not changes:
        return False
    text = path.read_text(encoding="utf-8")
    for name, value in changes:
        text = put(text, name, value)
    write(path, text)
    return True


def _refusals(host: Host, new: str, old: str, clashes: bool, held: set[str]) -> list[tuple[str, str]]:
    """Each file of a refused pair, the successor `new` and the replaced `old`, with the reason it waits."""
    after, before = record(host, new), record(host, old)
    replaced = {
        new: after.supersedes if after.supersedes and after.supersedes.target != old else None,
        old: before.superseded_by if before.superseded_by and before.superseded_by.target != new else None,
    }
    out = []
    for f, other, name in ((new, old, SUPERSEDES), (old, new, SUPERSEDED_BY)):
        link = replaced[f] if clashes else None
        if link is not None:
            out.append((f, f"writing {name}: {host.named(other)} would replace its link to {link.raw}"))
        elif clashes:
            out.append((f, f"its pair with {other} would replace a link on {other}"))
        else:
            blocked = next(p for p in (new, old) if p in held)
            out.append((f, f"{blocked} is in a pair that would replace a link, so its pair with {other} waits for that one"))
    return out


def fix(host: Host, kind: str | None = None) -> Counts:
    recs, found = scan(host, kind)
    counts = Counts()
    looped = {f.doc for f in found if f.kind == "cycle"}
    pairs: set[tuple[str, str]] = set()  # (successor, replaced), as host paths
    for f in found:
        if f.kind.startswith("orphan") or f.kind == "cycle":
            counts.refuse(f"{f.doc}.md", f.detail)
        elif f.doc in looped or lint.doc(f.extra["target"]) in looped:
            counts.refuse(f"{f.doc}.md", f"{f.detail}, and a supersession cycle runs through the pair")
        elif f.kind == "missing-back-link":
            pairs.add((f"{f.doc}.md", f.extra["target"]))
        else:
            pairs.add((f.extra["target"], f"{f.doc}.md"))
    def clash(new: str, old: str) -> bool:
        """Whether the pair's missing half would overwrite a link that names another file."""
        after, before = record(host, new), record(host, old)
        return bool((after.supersedes and after.supersedes.target != old) or (before.superseded_by and before.superseded_by.target != new))

    known = {p for p in pairs if p[0] in host.by_path and p[1] in host.by_path}
    for new, old in sorted(pairs - known):
        counts.refuse(next(p for p in (new, old) if p in host.by_path), f"its pair names {next(p for p in (new, old) if p not in host.by_path)}, a file outside the scan")
    pairs = known
    # A file in a clashing pair has two claims on it, which a person settles: every pair it is in waits.
    clashing = {p for p in pairs if clash(*p)}
    held = {f for p in clashing for f in p}
    for new, old in sorted(pairs):
        if (new, old) in clashing or new in held or old in held:
            for f, why in _refusals(host, new, old, (new, old) in clashing, held):
                counts.refuse(f, why)
            continue
        after, before = record(host, new), record(host, old)
        status = superseded(host, old)
        replaced = ([] if before.superseded_by else [(SUPERSEDED_BY, literal(host.named(new)))]) + ([(status, SUPERSEDED)] if status and host.by_path[old].fields.get(status) != SUPERSEDED else [])
        successor = ([] if after.supersedes else [(SUPERSEDES, literal(host.named(old)))]) + ([] if after.propagated else [(PROPAGATED, "true")])
        try:
            wrote = _set(host.by_path[old].file, replaced)
            wrote |= _set(host.by_path[new].file, successor)
        except (OSError, ValueError, parse.ParseError) as e:
            counts.errors.append(f"{old}: {e}")
            continue
        if wrote:
            counts.propagated += 1
        else:
            counts.skipped += 1
    return counts


def report(found: list[Finding], count: int) -> str:
    lines = [f"# supersession scan: {len(found)} violation(s) across {count} doc(s) with supersedes/superseded-by"]
    if not found:
        return "\n".join(lines + ["# clean"])
    lines += ["", "violations:"]
    for f in found:
        lines += [f"  - kind: {f.kind}", f"    doc: {f.doc}", f"    detail: {f.detail}"]
        lines += [f"    extra: {json.dumps(f.extra, sort_keys=True)}"] if f.extra else []
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="substrate supersession", description="Check the supersedes and superseded-by links of a host's files.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, about in (("scan", "report each violation"), ("fix", "write each missing back-link, and refuse the rest")):
        p = sub.add_parser(name, help=about)
        p.add_argument("--portfolio", required=True, type=Path, help="the host's root")
        p.add_argument("--type", help="only the files of this kind")
    args = parser.parse_args(argv)
    try:
        host = lint.load(args.portfolio)
    except lint.NoHost as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if args.command == "scan":
        recs, found = scan(host, args.type)
        print(report(found, len(recs)))
    else:
        print(json.dumps(asdict(fix(host, args.type)), indent=2, sort_keys=True))
    return 0
