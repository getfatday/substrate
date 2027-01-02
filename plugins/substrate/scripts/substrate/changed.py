"""`substrate changed`: what differs between a commit and the repository as it is, and what each difference sets off.

    changed [REV]             the working tree against REV, with new files that git does not track yet (default: HEAD)
    changed [REV] --staged    the files a commit will record, against REV
    changed ... --json        the same as data

A commit, a branch, a staged change and an unsaved edit are one question here: what was there, and what is there now.
For each thing that differs it prints the move, such as `draft -> approved`, then what follows from what its type and its
links already say: a hook on that move, a subscription to it, a file written or generated from it, a file that names it in
a link its type marks `follows`, a part of a goal that wants its proof, a text whose test no longer counts, a link that
now leads nowhere. `check --staged` and `check --base` print the
same lines as notes. It looks at nothing else, so an old gap never shows up under a new change.

A thing of a type in another system has no commit. It differs from one when `hear` heard a change in it after that commit
was made, and it goes to the same hooks and subscriptions as a file.

It reads and prints. It runs nothing, and it exits 0 whatever it finds, except that a broken link exits 1.
"""
from __future__ import annotations

import argparse
import functools
import json
import sys
from collections.abc import Collection, Container, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import behind, bind, dispatch, git, githooks, graph, heard, index, kindskill, parse, parts, provenance, validate
from .adapter import NoAnswer
from .files import Files
from .git import Git
from .heard import Outside
from .model import BUILTIN, DEPENDS_ON, TEXT_KINDS, HookKind, Kind, Manifest, Note, Violation, linked_from

HEARD = ("document-created", "document-updated", "lifecycle-changed")  # the events a difference between two commits can be


@dataclass(frozen=True)
class Change:
    path: str
    type: str
    move: str  # new, edited, gone, moved, or the state it left and the one it is in
    was: str = ""  # where a moved file sat


@dataclass(frozen=True)
class Next:
    """One thing a change sets off."""

    path: str  # the change
    why: str
    do: str
    broken: bool = False


MOST = 20  # the changes in other systems, of those that set nothing off, which one answer shows


def told(found: Iterable[Change], after: Iterable[Next], outside: Container[str] = ()) -> list[str]:
    """A line for each change, with what it sets off under it, and the count. Another system may have changed in a thousand
    places. So of the changes `outside`, by path, those that set nothing off are shown up to MOST, and then counted."""
    found, after = list(found), list(after)
    acts, last, lines, idle = {n.path for n in after}, {c.path: c for c in found}, [], 0
    for c in found:
        if c.path in outside and c.path not in acts and (idle := idle + 1) > MOST:
            continue
        lines.append(f"{c.path}: {c.type}, {c.move}" + (f", from {c.was}" if c.was else ""))
        lines += [f"  {n.why}. Next: {n.do}." for n in after if n.path == c.path and c is last[c.path]]
    more = [f"And {idle - MOST} more, which set nothing off."] if idle > MOST else []
    return [*lines, *more, f"{len(found)} changed, {len(after)} to follow up."]


@dataclass(frozen=True)
class State:
    """The repository as it is, or as the index holds it."""

    root: Path
    manifest: Path
    report: object  # cli.Report

    @functools.cached_property
    def graph(self) -> graph.Graph:
        return graph.of(self.root, self.report)


def read(root: Path, manifest: Path) -> State | None:
    from . import cli  # cli runs this module, so it is read only here

    report = cli.check(root, manifest)
    return State(root, manifest, report) if report.manifest else None


def _state(kind: Kind | None, inst) -> str:
    return str(inst.fields.get(kind.lifecycle.field) or "") if kind and kind.lifecycle and inst else ""


def _bound(manifest: Manifest, kinds: Mapping[str, Kind], path: str, text: str) -> str | None:
    """The kind a file that is gone was of, as the manifest binds its path now."""
    rules = [(bind.glob_regex(c.glob), c) for c in manifest.collections if bind.reads(kinds.get(c.kind), path)]
    try:
        bound = bind.bind(path, parse.parse_document(text).frontmatter, manifest.discriminator, rules)
    except parse.ParseError:
        return None
    return bound.kind if bound and bound.kind in kinds else None


@dataclass(frozen=True)
class Seen:
    """A change, with what the file said before and the states it moved between."""

    change: Change
    said: str  # its text at the commit, empty for a new file
    before: str = ""
    after: str = ""
    outside: Outside | None = None  # the thing as its system told of it, for one in another system


def outside(it: Outside, kinds: Mapping[str, Kind]) -> Seen:
    """The last change heard of a thing of a type in another system."""
    t, cycle = it.told, kinds[it.kind].lifecycle
    move = f"{t.was or 'no state'} -> {t.state or 'no state'}" if t.change == "edited" and t.was != t.state else t.change
    return Seen(Change(it.path, it.kind, move), "", t.was if cycle and t.change != "new" else "", t.state if cycle else "", it)


def since(now: State, rev: str) -> Iterator[Seen]:
    """Each thing of a type in another system in which a change was heard after the commit `rev` was made."""
    moved = [it for it in now.report.heard.things() if it.told.heard]
    if moved:
        made = datetime.fromtimestamp(int(git.line(now.root, "log", "-1", "--format=%ct", rev, "--")), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        yield from (outside(it, now.report.kinds) for it in moved if it.told.heard >= made)


def changes(now: State, rev: str) -> Iterator[Seen]:
    """Each thing that differs from `rev`."""
    told = {e.subject: e for e in Git(now.root).changes(rev).whole() if e.type == "gone" or e.subject in now.graph.things}
    then, at_hand = Git(now.root, rev).get(*told), Files(now.root).get(*told)
    here = {i.path: i for i in now.report.instances}
    kinds = now.report.kinds
    for p, event in told.items():
        said = then[p].text
        if event.type == "gone":
            kind_name = _bound(now.report.manifest, kinds, p, said) if said is not None else None
            if kind_name or now.graph.to(p):
                yield Seen(Change(p, kind_name or "file", "gone"), said or "")
            continue
        thing, kind = now.graph.things[p], kinds.get(here[p].kind) if p in here else None
        if said is None:
            yield Seen(Change(p, thing.type, "new"), "", "", thing.state)
            continue
        old, _ = bind.read(now.root / p, now.root, kind, said) if kind and kind.lifecycle else (None, [])
        before, was = _state(kind, old), str(event.data.get("was", ""))
        if before != thing.state and before:
            yield Seen(Change(p, thing.type, f"{before} -> {thing.state or 'no state'}", was), said, before, thing.state)
        elif behind.said(said) != behind.said(at_hand[p].text):
            yield Seen(Change(p, thing.type, "edited", was), said, before, thing.state)
        elif was:
            yield Seen(Change(p, thing.type, "moved", was), said, before, thing.state)


def broken(now: State, found: Iterable[Seen]) -> Iterator[Next]:
    """Each link these changes leave leading nowhere: one they wrote, or one to a file they took away or moved. One in a
    markdown file with no type is told and refuses nothing, since no type says what such a file must hold."""
    found = list(found)
    typed = lambda link: now.graph.things[link.source].type != graph.FILE
    said = {s.change.path: s.said for s in found}
    lost = set()
    for c in (s.change for s in found):  # told of the file that went, since a commit answers for the files it changes (D140)
        for link in now.graph.to(c.path if c.move == "gone" else c.was) if c.was or c.move == "gone" else ():
            lost.add(link)
            yield Next(c.path, f"`{link.source}` still names `{link.target}`", "change that link", typed(link))
        if c.was or c.move == "gone":
            old = PurePosixPath(c.was or c.path)
            ghost = graph.Thing(str(old), old.parent.name if old.name == "SKILL.md" else old.stem, c.type, "", "")
            for source in graph.still_named(now.root, now.graph, ghost):
                if source not in {x.source for x in lost}:
                    yield Next(c.path, f"`{source}` may still mean it by `{ghost.name}`", "read that line")
    for link in now.graph.dangling:
        if link not in lost and link.source in said and link.target not in said[link.source]:
            yield Next(link.source, f"it names `{link.target}`, which is not there", "fix the name, or add what it names", typed(link))


def at_hand(root: Path, manifest: Path, report: object, rev: str) -> tuple[list[Violation], list[Note]]:
    """For `check`: the links it refuses in the change since `rev`, and the next step for each thing that changed.
    Both are empty when git holds no such commit."""
    now = State(root, manifest, report)
    try:
        found = list(dict.fromkeys(follows(now, changes(now, rev))))
    except NoAnswer:
        return [], []
    return ([Violation(n.path, "link-unresolved", n.why, n.do) for n in found if n.broken],
            [Note(n.path, f"{n.why}. Next: {n.do}") for n in found if not n.broken])


def made(now: State, c: Change) -> Iterator[tuple[str, str]]:
    """Each generated file that a change to a type, an adapter or a text has left old, with how to write it again."""
    if c.type in ("kind", "adapter") or c.type in TEXT_KINDS:
        yield from ((v.file, v.fix_hint) for v in now.report.violations if v.rule_id.endswith("-stale"))
    name = next((n for n, file in now.report.manifest.kinds.items() if file == now.root / c.path), None)
    if name in now.report.kinds:
        page = now.root / kindskill.path(name)
        text = kindskill.skills(now.root, now.report.manifest, now.report.kinds, index.path(now.report.manifest)).get(name)
        if text and page.is_file() and provenance.ours(page) and provenance.split(page.read_text(encoding="utf-8"), page)[0].strip() != text.strip():
            yield bind.display(page, now.root), "run the plugin's `setup` skill, which writes it again"


def sets_off(kinds: dict[str, Kind], name: str) -> bool:
    """Whether a type says what a change to a file of the type `name` sets off: what `follows` reads, before any file changes."""
    kind = kinds[name]
    heard = [dispatch.condition(s.condition) for k in kinds.values() for s in k.logic.subscriptions if s.event in HEARD and (kind.lifecycle or s.event != "lifecycle-changed")]
    return (any(h.hook is not HookKind.GUARD for h in kind.hooks)
            or any(r.follows for _, r in linked_from(kinds, name))
            or any(c.field != "type" or dispatch.holds(c, {"type": name}, Path()) for c in heard))


def follows(now: State, found: Iterable[Seen]) -> Iterator[Next]:
    """What each change sets off, from what the types and the links declare. Where the thing is makes no difference, but that
    `check` refuses a file that breaks its type, and of a thing in another system somebody has to be told."""
    found = list(found)
    kinds = now.report.kinds
    ctx = validate.Context.of({**BUILTIN, **kinds}, now.report.things, now.report.manifest.discriminator, elsewhere=now.report.heard.meant)
    touched, here = {s.change.path for s in found}, {i.path: i for i in now.report.things}
    links = [(source, path, DEPENDS_ON) for path, _, source in behind.dependencies(now.report.instances, ctx) if source]
    links += [(x.target, x.source, x.field) for x in now.report.links if ctx.kinds[here[x.source].kind].field(x.field).follows]
    along: dict[str, dict[str, str]] = {}  # a file -> each file a change to it is passed along to, and the link that says so
    for source, path, field in links:
        along.setdefault(source, {}).setdefault(path, field)
    map_ = parts.parts(now.root, now.report.manifest, kinds, now.report.instances)
    held, book = parts.texts(now.root, map_), parts.Book.beside(now.manifest)
    for seen in found:
        c, before, after, it = seen.change, seen.before, seen.after, seen.outside
        kind = kinds.get(c.type)
        if before and after and before != after and kind:
            for h in kind.hooks_on(before, after):
                if h.hook is not HookKind.GUARD:
                    yield Next(c.path, f"`{c.type}` has a hook on {c.move}", (f"run `{h.skill}`" if h.skill else "") + (": " if h.skill and h.does else "") + h.does)
        if kind and kind.lifecycle and before != after and after and c.path in here and not kind.lifecycle.next(after):
            goal, left = validate.unproven(here[c.path], ctx)
            named = [f"#{n}" for n, said in left.items() if said]
            if named:
                yield Next(c.path, f"`{goal}` has no proof yet for {', '.join(named)}", "link where each landed in its `Proof`")
        event = {"new": "document-created", "gone": "", "moved": ""}.get(c.move, "document-updated" if before == after else "lifecycle-changed")
        payload = {**(it.told.fields if it else {}), "path": c.path, "type": c.type, "from-status": before, "to-status": after}
        for name, k in kinds.items():
            for s in k.logic.subscriptions:
                if s.event == event and dispatch.holds(dispatch.condition(s.condition), payload, now.root):
                    yield Next(c.path, f"`{name}` listens for {event} when {s.condition}", f"run its `{s.handler}`")
        for path, field in sorted(along.get(c.path, {}).items()):
            if path not in touched and c.move != "moved":  # a move is no change to what a file says (behind.py)
                yield (Next(c.path, f"`{path}` is written from it", "read that file again, and update it" + (" if it no longer holds" if it else f" or set its `{behind.CHECKED_AT}`")) if field == DEPENDS_ON
                       else Next(c.path, f"`{path}` names it in `{field}`", "read that file again, and update it where it no longer holds"))
        if c.path in held and parts.behind(held[c.path], book):
            yield Next(c.path, "its last test was of other words", f"try it again, then `parts --tested WHERE {c.path}`")
        for path, do in made(now, c):
            if path not in touched:
                yield Next(c.path, f"`{path}` is made from it", do)
        if it and kind.lifecycle and before and after and after != before and after in kind.lifecycle.reachable(None) and after not in kind.lifecycle.reachable(before):
            yield Next(c.path, f"`{c.type}` has no move from {before} to {after}", "ask whoever made it, or add the move to the type")
        for v in now.report.unfit.get(c.path, ()) if it and not it.told.gone else ():
            yield Next(c.path, f"it does not fit `{c.type}`: {v.message}", f"mend it in {it.system.name}, or change the type")
        late = [t for p in map_ if c.path in p.steps for t in p.texts if t not in touched and parts.behind(held[t], book)]
        if late:
            yield Next(c.path, f"{len(late)} texts were tested under its old rules", "`parts` lists them")
    yield from broken(now, [s for s in found if not s.outside])


def lost(report, gone: Collection[str], known: Container[tuple[str, str]] = ()) -> Iterator[Next]:
    """Each file that still names a thing of `gone`, which its system took away, but for the pairs of a file and a thing in `known`."""
    for path, it in report.heard.linked(report.instances) if gone else ():
        if it.path in gone and it.told.gone and (path, it.path) not in known:
            yield Next(it.path, f"`{path}` still names it", "change that link", True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="substrate changed", description="Show what differs from a commit, and what each difference sets off.")
    parser.add_argument("rev", nargs="?", default="HEAD", help="the commit to compare with (default: HEAD)")
    parser.add_argument("--staged", action="store_true", help="compare the files the index holds")
    parser.add_argument("--json", action="store_true", help="print it as JSON")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = (args.manifest or root / ".substrate" / "manifest.md").resolve()

    def run(at: Path, file: Path) -> tuple[list[Change], list[Next], set[str]] | None:
        now = read(at, file) if file.is_file() else None
        if now is None:
            return None
        found = [*changes(now, args.rev), *since(now, args.rev)]
        away = {s.change.path for s in found if s.outside}
        return [s.change for s in found], list(dict.fromkeys([*follows(now, found), *lost(now.report, away)])), away

    try:
        if args.staged:
            with githooks.staged(root) as tree:
                heard.carry(manifest, tree / manifest.relative_to(root))
                out = run(tree, tree / manifest.relative_to(root))
        else:
            out = run(root, manifest)
    except NoAnswer as e:
        print(f"substrate changed: {e}", file=sys.stderr)
        return 2
    if out is None:
        print(f"substrate changed: no manifest at {manifest} that loads", file=sys.stderr)
        return 2
    found, after, away = out
    if args.json:
        print(json.dumps({"changes": [asdict(c) for c in found], "next": [asdict(n) for n in after]}, indent=2))
    else:
        print("\n".join(told(found, after, away)) if found else "Nothing a type holds has changed.")
    return 1 if any(n.broken for n in after) else 0
