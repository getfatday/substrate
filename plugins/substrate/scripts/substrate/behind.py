"""Which files fell behind a file they depend on, as notes `check` prints.

A file names the files it is written from in the reserved field `depends-on`, one link or a list. It
is behind one of them when that file's text is not what it was at the commit that last changed this
one. Git history holds both sides, so nothing is stored, and any clone finds what an earlier session
left behind. An edit not yet committed counts as a change made now, on either side.

One change moves a chain a step at a time. When `c` depends on `b` and `b` on `a`, a change to `a`
puts `b` behind, and `c` waits for `b`. Once `b` changes, `c` is behind it. When `b` still holds as it
is, `checked-at` in its frontmatter records the commit it was read against: setting it changes `b`
and so brings it up to date, but it is no change to what `b` says, so `c` is up to date again too.

The renames git sees are followed on both sides, and moving a file is no change to it. A shallow
clone may not hold the commit that last changed a file, and says so rather than call it up to date.
A squash hides its branch: a file changed there counts as changed after everything on the target.
"""
from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from . import events, history
from .lint import values
from .model import ANY_KIND, Instance, Note
from .validate import Context

DEPENDS_ON, CHECKED_AT = "depends-on", "checked-at"
SHORT = 10  # characters of a commit id that a note shows
CHECKED = re.compile(rf"^{CHECKED_AT}:.*\n", re.M)


@dataclass(frozen=True)
class Seen:
    """A source as it was at the commit that last changed a file: where it sat there."""

    rev: str
    path: str


def dependencies(instances: Iterable[Instance], ctx: Context) -> Iterator[tuple[str, str, str | None]]:
    """Each value of a file's `depends-on`: the file, the value, and the path it names or None.

    A kind may declare the field itself, with its own target or read from the body. One it declares
    as anything but a link is another thing by the same name, and is skipped."""
    for inst in instances:
        kind = ctx.kinds.get(inst.kind)
        own = kind.field(DEPENDS_ON) if kind else None
        if own is not None and not own.target:
            continue
        for value in values(inst.fields.get(DEPENDS_ON) if own else inst.frontmatter.get(DEPENDS_ON)):
            source = ctx.resolve(own.target if own else ANY_KIND, value, inst.path) or (None if own else ctx.at(value))
            if source is not None or own is None:  # `link-unresolved` reports a declared link that names nothing
                yield inst.path, value, source.path if source else None


def said(text: str) -> str:
    """What a file says: its text without its `checked-at` line."""
    return CHECKED.sub("", text.replace("\r\n", "\n"), count=1)


def last_changes(root: Path, sources: dict[str, set[str]], names: dict[str, str]) -> dict[str, dict[str, Seen]]:
    """For each file of `sources`, the commit that last changed it and where each of its sources sat
    there. `names` is the path at HEAD of each file HEAD holds, and it may differ from the path now.

    One walk back from HEAD, which ends once every file is found. A pure rename is followed, not found."""
    at = {old: now for now, old in names.items()}  # the path at the commit the walk is on -> the path now
    todo = {path for path in sources if path in names}
    found: dict[str, dict[str, Seen]] = {}
    command = ["git", "-C", str(root), "-c", "log.showRoot=true", "log", "-M", "--no-show-signature", "--no-diff-merges", "--name-status", "-z", "--relative", "--format=%x01%H", "HEAD", "--", *events.DOCUMENTS]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as log:
        rev = ""
        moves: list[tuple[str, str]] = []

        def step() -> None:  # to the parent: files moved in this commit go by their old names there
            for now, old in [(at.pop(new), old) for old, new in moves if new in at]:
                at[old] = now
            moves.clear()

        tokens = _tokens(log.stdout)
        for token in tokens:
            if token.startswith("\x01"):
                step()
                if not todo:
                    break
                rev = token[1:]
                continue
            old = path = next(tokens)
            if token[0] in "RC":
                path = next(tokens)
                if token[0] == "R":
                    moves.append((old, path))
            now = at.get(path)
            if now in todo and token != "R100":
                todo.discard(now)
                here = {n: p for p, n in at.items()}
                found[now] = {s: Seen(rev, here.get(s, s)) for s in sources[now]}
        log.kill()
    return found


def _tokens(stream: IO[bytes]) -> Iterator[str]:
    """The log's NUL-ended tokens, read as they come: a commit, a status or a path."""
    rest = b""
    while chunk := stream.read1(1 << 16):
        *whole, rest = (rest + chunk).split(b"\0")
        yield from (t for t in (w.decode("utf-8", "replace").lstrip("\n") for w in whole) if t)
    if rest.strip():
        yield rest.decode("utf-8", "replace").strip("\n")


def notes(root: Path, manifest: str, instances: Iterable[Instance], ctx: Context) -> list[Note]:
    """A note for each source a file is behind, for each source that is itself behind, for each
    `depends-on` that names no file, and one when the clone's history is too short to tell."""
    out: list[Note] = []
    sources: dict[str, set[str]] = {}
    for path, value, source in dependencies(instances, ctx):
        if source is None:
            out.append(Note(path, f"`{DEPENDS_ON}` names `{value}`, which is no file a kind binds, so no change to it shows here"))
        elif source != path:
            sources.setdefault(path, set()).add(source)
    if not sources:
        return out
    root = root.resolve()
    files = {*sources, *(s for named in sources.values() for s in named)}
    try:
        head = history.at(root, "HEAD", files).texts
        moved = history.renames(root, "HEAD")
        prefix = history.readable(root, "HEAD")
        edge = history.boundary(root)
        rev = history.commit(root, "HEAD")[:SHORT]
    except history.NoBase:  # no git, or no commit yet: nothing to be behind
        return out
    now = {p: (root / p).read_text(encoding="utf-8") for p in files}
    settled = {p: named for p, named in sources.items() if head[p] is not None and now[p] == head[p].replace("\r\n", "\n")}
    found = last_changes(root, settled, {p: moved.get(p, p) for p in files if head[p] is not None})
    short = sorted(p for p, seen in found.items() if any(s.rev in edge for s in seen.values()))
    if short:
        out.append(Note(manifest, f"this clone's history is too short to say whether {_count(short)} behind a file it depends on. Run `git fetch --unshallow`, then check again"))
    pairs = [(p, s, seen) for p, named in found.items() if p not in short for s, seen in named.items() if head[s] is not None]  # one git does not hold has no change to show
    then = events.Git(root).texts([(seen.rev, prefix + seen.path) for _, _, seen in pairs]) if pairs else []
    changed = [(*pair, was) for pair, was in zip(pairs, then) if was is None or said(was) != said(now[pair[1]])]
    waits = set(_waiting(sources, {path for path, *_ in changed}))
    for path, source, seen, was in changed:
        if (path, source) in waits:  # it may change again, so there is nothing to read yet
            continue
        read = f"changed after this file last did. Read `git diff {seen.rev[:SHORT]}:./{seen.path} {source}`" if was is not None else "is newer than this file's last change. Read it"
        out.append(Note(path, f"behind `{source}`, which it depends on and which {read}. Then update this file, or, if it still holds, set `{CHECKED_AT}: \"{rev}\"` in its frontmatter. Commit either one"))
    out += [Note(path, f"depends on `{source}`, which is behind or waits itself. Settle that file first") for path, source in waits]
    return out


def _waiting(sources: dict[str, set[str]], behind: set[str]) -> Iterator[tuple[str, str]]:
    """Each file and a source of it that a change has still to pass through, however long the chain."""
    unsettled, todo = set(behind), list(behind)
    while todo:
        source = todo.pop()
        for path, named in sources.items():
            if source in named and path not in _upstream(sources, source):  # files in a loop never wait for each other
                yield path, source
                if path not in unsettled:
                    unsettled.add(path)
                    todo.append(path)


def _upstream(sources: dict[str, set[str]], path: str) -> set[str]:
    """Every file `path` depends on, through any number of others."""
    seen: set[str] = set()
    todo = [path]
    while todo:
        new = sources.get(todo.pop(), set()) - seen
        seen |= new
        todo += new
    return seen


def _count(paths: list[str]) -> str:
    return f"`{paths[0]}` is" if len(paths) == 1 else f"any of {len(paths)} files is"
