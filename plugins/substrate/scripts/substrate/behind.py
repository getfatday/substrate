"""What is behind, and because of what. The one place that works it out, for `check`, `changed` and `parts`.

A thing is behind when it holds a link whose other end changed since the link was last known to hold (model.Behind). What
differs from link to link is how we know when that was, and there are three ways:

    made       the other end gives the thing, so it is made again in memory and the two are compared. Nothing is stored.
               The index, the routing table, each copy of the library for a harness, and each type's skill
    written    a person wrote it from the other end, which it names in `depends-on`. Git history has when it last
               changed, and what the other end said then
    tested,    a test ran on it, which no file can show. `tested.json` beside the manifest keeps a hash of each text and
    tried      each rule, and of each file of an adapter, as they were at the last test or run (parts.py, systems.py)

An edit to the thing itself is a change to the other end of its test, and to no other of these links.

Being behind is a statement. `check` prints it as a note, and refuses only what one of its rules refused already: an index,
a table or a copy that agents read in place of its source, and an adapter whose program would run untried. `changed` and
a commit say it of the change in hand, under the file that caused it.

    written from: how git tells

A file is behind a source when that source's text is not what it was at the commit that last changed the file, so any
clone finds what an earlier session left behind. An edit not yet committed counts as a change made now, on either side.

One change moves a chain a step at a time. When `c` depends on `b` and `b` on `a`, a change to `a` puts `b` behind, and
`c` waits for `b`. Once `b` changes, `c` is behind it. When `b` still holds as it is, `checked-at` in its frontmatter
records the commit it was read against: setting it brings `b` up to date, but it is no change to what `b` says, so `c` is
up to date again too.

Git cannot tell an edit that catches up from one that mends a typo. So any edit counts as reading the sources again,
until the file holds a `checked-at`. From then on only a change to that line does, and the line's value is for a person:
a squash may drop the commit it names, and then this still works.

The renames git sees are followed on both sides, and moving a file is no change to it. A shallow clone may not hold the
commit that last changed a file, and says so rather than call it up to date. A squash hides its branch: a file changed
there counts as changed after everything on the target.

Only `depends-on` leaves a file behind, since it says that the file is written from the other. A link of another name that
its type marks `follows` is passed along once, by `changed`, and nothing is said of it here later. With each such link
read here, one repository of 354 files had 579 notes on 273 of them at every check (D231).
"""
from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import bind, events, git, harness, index, kindskill, parts, provenance, rendered, routes
from .files import Files
from .lint import values
from .model import ANY_KIND, DEPENDS_ON, MADE, TESTED, TRIED, WRITTEN, Behind, FieldType, Instance, Kind, Manifest, Note, Violation
from .validate import Context, link_items, path_key

CHECKED_AT = "checked-at"
SHORT = 10  # characters of a commit id that a note shows
CHECKED = re.compile(rf"^{CHECKED_AT}:.*\n", re.M)
NAMED = 3  # the texts one line names before it counts the rest

# How one is said, in each place. `{}` is its path.
SUBJECT = {MADE: "`{}`", WRITTEN: "`{}`", TESTED: "the last test of `{}`", TRIED: "the last try of `{}`"}


def subject(b: Behind) -> str:
    """The thing that is behind: a file, or the last test of one."""
    return SUBJECT[b.how].format(b.path)


def said_of(b: Behind) -> str:
    """What `check` says on the line of the file it is about."""
    other = f"`{b.of[0]}`" if len(b.of) == 1 else "the files"
    if b.how == MADE:
        return f"behind {other}, which it is made from"
    if b.how == WRITTEN:
        return f"behind {other}, which it depends on and which {b.why[0]}"
    return f"{subject(b)} is behind " + ("it" if b.file else other) + "".join(f": {w}" for w in b.why[:1])


def reported(found: Iterable[Behind]) -> tuple[list[Violation], list[Note]]:
    """Each one as `check` reports it: refused where it has a rule, and else said."""
    found = list(found)
    return ([Violation(b.file or b.path, b.rule, said_of(b), b.do) for b in found if b.rule],
            [Note(b.path, f"{said_of(b)}. {b.do[:1].upper()}{b.do[1:]}") for b in found if not b.rule])


def listed(paths: list[str]) -> str:
    """The first few paths, and how many more."""
    shown = [f"`{p}`" for p in paths[:NAMED]] + ([f"{len(paths) - NAMED} more"] if len(paths) > NAMED else [])
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"


def made(root: Path, manifest: Manifest, kinds: dict[str, Kind], instances: list[Instance]) -> Iterator[Behind]:
    """Each file that Substrate makes from others here and that would now come out different. One that a person edited is
    theirs, and the next `setup` names it."""
    root = root.resolve()
    pages = tuple(bind.display(f, root) for f in manifest.kinds.values())

    def old(file: Path, want: Callable[[], str]) -> bool:
        return file.is_file() and file.read_text(encoding="utf-8") != want()

    file = index.path(manifest)
    if old(file, lambda: index.render(root, manifest, kinds, instances)):
        rows = [i.path for i in instances if index.indexed(i, kinds)]
        yield Behind(bind.display(file, root), MADE, (*pages, *rows), (), "regenerate it with `substrate index`", "index-stale")
    file = routes.path(manifest)
    if old(file, lambda: routes.render(kinds, instances, manifest.discriminator)):
        yield Behind(bind.display(file, root), MADE, (*pages, *(i.path for i in instances)), (), "regenerate it with `substrate routes`", "routes-stale")
    for adapter in rendered.adapters(manifest):
        try:
            folder = rendered.path(manifest, adapter)
            if not folder.is_dir() or folder.resolve().is_relative_to(root):
                continue
            want = rendered.tree(root, manifest, kinds, instances, adapter)
        except harness.RenderError:
            continue  # capability-unhandled names the step the adapter cannot render
        have = rendered.held(folder)
        if have != want:
            moved = [p for p in sorted({*have, *want}) if have.get(p) != want.get(p) and p != rendered.ROUTES]
            yield Behind(bind.display(folder, root), MADE, (*moved, *(bind.display(t, root) for t in manifest.targets), *pages), (), "regenerate it with `substrate render`", "render-stale")
    for page, name, _ in skills(root, manifest, kinds):
        yield Behind(bind.display(page, root), MADE, kindskill.uses(root, manifest, kinds, name), (), "regenerate it with `substrate index`")


def skills(root: Path, manifest: Manifest, kinds: dict[str, Kind]) -> Iterator[tuple[Path, str, str]]:
    """Each type's skill that is behind, its type, and what it says when it is made again."""
    for name, text in kindskill.skills(root, manifest, kinds, index.path(manifest)).items():
        for home in kindskill.folders(root, manifest)[0]:
            page = root / kindskill.path(name, home)
            if page.is_file() and provenance.as_written(page) and provenance.split(page.read_text(encoding="utf-8"), page)[0].strip() != text.strip():
                yield page, name, text


def tested(root: Path, manifest: Manifest, kinds: Mapping[str, Kind], instances: list[Instance], book: parts.Book) -> list[Behind]:
    """Each text for agents whose last test is behind its words or its rules."""
    return parts.behind(parts.texts(root, parts.parts(root, manifest, kinds, instances)), book) if book.tests else []


@dataclass(frozen=True)
class Seen:
    """A source as it was when a file was last read against it: the commit, and where it sat there."""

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


def _checked(text: str) -> str:
    """The `checked-at` line of a file's text, or nothing."""
    found = CHECKED.search(text.replace("\r\n", "\n"))
    return found[0] if found else ""


def last_read(root: Path, sources: dict[str, set[str]], names: dict[str, str], lines: Mapping[str, str]) -> dict[str, dict[str, Seen]]:
    """For each file of `sources`, the commit that last read it against them and where each of them sat there. That is the
    commit that last changed the file, or for one in `lines` the one that gave it the `checked-at` line it has there.
    `names` is the path at HEAD of each file HEAD holds, and it may differ from the path now.

    One walk back from HEAD, which ends once every file is found. A pure rename is followed, not found."""
    at = {old: now for now, old in names.items()}  # the path at the commit the walk is on -> the path now
    todo = {path for path in sources if path in names}
    found: dict[str, dict[str, Seen]] = {}
    log = git.stream(root, "-c", "log.showRoot=true", "log", "-M", "--no-show-signature", "--no-diff-merges", "--name-status", "-z", "--relative", "--format=%x01%H", "HEAD", "--", *events.DOCUMENTS)
    with contextlib.closing(log), git.reader(root) if lines else contextlib.nullcontext() as text:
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
                here = {n: p for p, n in at.items()}
                seen = {s: Seen(rev, here.get(s, s)) for s in sources[now]}
                if now in lines and token != "A" and _checked(text(f"{rev}^:./{old}") or "") == lines[now]:
                    found.setdefault(now, seen)  # an edit that left the line alone. It stands only where no commit set the line, as when a merge did
                    continue
                todo.discard(now)
                found[now] = seen
    return found


def written(root: Path, manifest: str, instances: Iterable[Instance], ctx: Context) -> tuple[list[Behind], list[Note]]:
    """Each file that is behind a source. Then a note for each that waits for a source which is itself behind, for each
    `depends-on` that names no file, and one when the clone's history is too short to tell."""
    late: list[Behind] = []
    out: list[Note] = []
    sources: dict[str, set[str]] = {}
    instances = list(instances)
    for path, value, source in dependencies(instances, ctx):
        if source is None and "://" in value and ctx.elsewhere and ctx.elsewhere(ANY_KIND, value) or source and ctx.paths[path_key(source)].system:
            continue  # a thing in another system, whose changes `hear` tells and no commit holds
        if source is None:
            out.append(Note(path, f"`{DEPENDS_ON}` names `{value}`, which is no file a kind binds, so no change to it shows here"))
        elif source != path:
            sources.setdefault(path, set()).add(source)
    if not sources:
        return late, out
    root = root.resolve()
    files = {*sources, *(s for named in sources.values() for s in named)}
    last = git.Git(root)
    was = {p: a.found[0] for p, a in last.get(*files).items() if a.found}
    if not was:  # no git, no commit yet, or nothing here in one: nothing to be behind
        return late, out
    now = {p: a.text for p, a in Files(root).get(*files).items()}
    lines = {i.path: _checked(now[i.path]) for i in instances if i.path in sources and i.path in was and i.frontmatter.get(CHECKED_AT)}
    lines = {p: line for p, line in lines.items() if line and line == _checked(was[p].text)}
    settled = {p: named for p, named in sources.items() if p in lines or p in was and now[p] == was[p].text.replace("\r\n", "\n")}
    found = last_read(root, settled, {p: str(item.extra.get("was", p)) for p, item in was.items()}, lines)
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
        read = f"read `git diff {seen.rev[:SHORT]}:./{seen.path} {source}`" if text is not None else "read it"
        why = "is newer than this file's last change" if text is None else "changed after this file was last checked against it" if path in lines else "changed after this file last did"
        settle = f"update this file and set `{CHECKED_AT}: \"{rev}\"` in its frontmatter, or only set that if it still holds" if path in lines else f"update this file, or, if it still holds, set `{CHECKED_AT}: \"{rev}\"` in its frontmatter"
        late.append(Behind(path, WRITTEN, (source,), (why,), f"{read}. Then {settle}. Commit either one"))
    out += [Note(path, f"depends on `{source}`, which is behind or waits itself. Settle that file first") for path, source in waits]
    return late, out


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
