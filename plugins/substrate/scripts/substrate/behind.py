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

Only `depends-on` leaves a file behind, since it says that the file is written from the other. A link of another name that
its type marks `follows` is passed along once, by `changed`, and nothing is said of it here later. With each such link
read here, one repository of 354 files had 579 notes on 273 of them at every check (D231).
"""
from __future__ import annotations

import contextlib
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from . import events, git
from .files import Files
from .lint import values
from .model import ANY_KIND, DEPENDS_ON, FieldType, Instance, Note
from .validate import Context, link_items, path_key

CHECKED_AT = "checked-at"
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
        for value in link_items(inst.fields.get(DEPENDS_ON), own.type is FieldType.LINKS) if own else values(inst.frontmatter.get(DEPENDS_ON)):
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
    log = git.stream(root, "-c", "log.showRoot=true", "log", "-M", "--no-show-signature", "--no-diff-merges", "--name-status", "-z", "--relative", "--format=%x01%H", "HEAD", "--", *events.DOCUMENTS)
    with contextlib.closing(log):
        rev = ""
        moves: list[tuple[str, str]] = []

        def step() -> None:  # to the parent: files moved in this commit go by their old names there
            for now, old in [(at.pop(new), old) for old, new in moves if new in at]:
                at[old] = now
            moves.clear()

        tokens = filter(None, (word.lstrip("\n") for word in log))  # a commit, a status or a path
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
    return found


def notes(root: Path, manifest: str, instances: Iterable[Instance], ctx: Context) -> list[Note]:
    """A note for each source a file is behind, for each source that is itself behind, for each
    `depends-on` that names no file, and one when the clone's history is too short to tell."""
    out: list[Note] = []
    sources: dict[str, set[str]] = {}
    for path, value, source in dependencies(instances, ctx):
        if source is None and "://" in value and ctx.elsewhere and ctx.elsewhere(ANY_KIND, value) or source and ctx.paths[path_key(source)].system:
            continue  # a thing in another system, whose changes `hear` tells and no commit holds
        if source is None:
            out.append(Note(path, f"`{DEPENDS_ON}` names `{value}`, which is no file a kind binds, so no change to it shows here"))
        elif source != path:
            sources.setdefault(path, set()).add(source)
    if not sources:
        return out
    root = root.resolve()
    files = {*sources, *(s for named in sources.values() for s in named)}
    last = git.Git(root)
    was = {p: a.found[0] for p, a in last.get(*files).items() if a.found}
    if not was:  # no git, no commit yet, or nothing here in one: nothing to be behind
        return out
    now = {p: a.text for p, a in Files(root).get(*files).items()}
    settled = {p: named for p, named in sources.items() if p in was and now[p] == was[p].text.replace("\r\n", "\n")}
    found = last_changes(root, settled, {p: str(item.extra.get("was", p)) for p, item in was.items()})
    edge, rev = git.shallow(root), last.commit()[:SHORT]
    short = sorted(p for p, seen in found.items() if any(s.rev in edge for s in seen.values()))
    if short:
        out.append(Note(manifest, f"this clone's history is too short to say whether {_count(short)} behind a file it depends on. Run `git fetch --unshallow`, then check again"))
    pairs = [(p, s, seen) for p, named in found.items() if p not in short for s, seen in named.items() if s in was]  # one git does not hold has no change to show
    then = [blob and blob[1] for blob in git.blobs(root, [f"{seen.rev}:./{seen.path}" for _, _, seen in pairs])]
    changed = [(*pair, text) for pair, text in zip(pairs, then) if text is None or said(text) != said(now[pair[1]])]
    waits = set(_waiting(sources, {path for path, *_ in changed}))
    for path, source, seen, text in changed:
        if (path, source) in waits:  # it may change again, so there is nothing to read yet
            continue
        read = f"changed after this file last did. Read `git diff {seen.rev[:SHORT]}:./{seen.path} {source}`" if text is not None else "is newer than this file's last change. Read it"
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
