"""`substrate changed`: what differs between a commit and the repository as it is, and what each difference sets off.

    changed [REV]             the working tree against REV, with new files that git does not track yet (default: HEAD)
    changed [REV] --staged    the files a commit will record, against REV
    changed ... --json        the same as data

A commit, a branch, a staged change and an unsaved edit are one question here: what was there, and what is there now.
For each thing that differs it prints the move, such as `draft -> approved`, then what follows from what its type and its
links already say: a hook on that move, a subscription to it, each thing that is now behind it (behind.py), a file that
names it in a link its type marks `follows`, a part of a goal that wants its proof, a link that now leads nowhere. `check --staged` and `check --base` print the
same lines as notes. It looks at nothing else, so an old gap never shows up under a new change.

A manifest's `also` names others, each for a folder of its own, as `library/workflow.manifest.md` is for
`library/workflow/`. A change there is told here too, as that manifest reads it.

A thing of a type in another system has no commit. It differs from one when `hear` heard a change in it after that commit
was made, and it goes to the same hooks and subscriptions as a file.

It reads and prints. It runs nothing, and it exits 0 whatever it finds, except that a broken link exits 1.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
from collections.abc import Callable, Collection, Container, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import behind, bind, dispatch, git, githooks, graph, heard, kindskill, parse, provenance, steps, validate
from .adapter import NoAnswer
from .files import Files
from .git import Git
from .heard import Outside
from .model import BUILTIN, DEPENDS_ON, NESTED, TESTED, TEXT_KINDS, WRITTEN, Behind, HookKind, Kind, Link, Manifest, Note, Source, Violation, linked_from

WRITES = "scripts/substrate/define.py"  # what the stamp of a file that `define` wrote gives as its source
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

    @functools.cached_property
    def types(self) -> list[kindskill.Source]:
        return kindskill.held(self.root, self.report.manifest)

    @functools.cached_property
    def parts(self) -> dict[str, str]:
        """Each file that is no thing of its own, but that a thing is made from or tried with, and what to call it."""
        found = dict.fromkeys((p for b in self.report.behind for p in b.of), graph.FILE)
        return found | {p: "kind" for s in self.types for p in (s.answers, s.logic, *s.steps) if p}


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
    told = {e.subject: e for e in Git(now.root).changes(rev).whole() if e.type == "gone" or e.subject in now.graph.things or e.subject in now.parts}
    then, at_hand = Git(now.root, rev).get(*told), Files(now.root).get(*told)
    here = {i.path: i for i in now.report.instances}
    kinds = now.report.kinds
    for p, event in told.items():
        said = then[p].text
        if event.type == "gone":
            kind_name = _bound(now.report.manifest, kinds, p, said) if said is not None else None
            if kind_name or p in now.parts or now.graph.to(p):
                yield Seen(Change(p, kind_name or now.parts.get(p, graph.FILE), "gone"), said or "")
            continue
        thing = now.graph.things.get(p) or graph.Thing(p, p, now.parts[p], "", "")
        kind = kinds.get(here[p].kind) if p in here else None
        if said is None:
            yield Seen(Change(p, thing.type, "new"), "", "", thing.state)
            continue
        old, _ = bind.read(now.root / p, now.root, kind, said) if kind and kind.lifecycle else (None, [])
        before, was = _state(kind, old), str(event.data.get("was", ""))
        if before != thing.state and before:
            yield Seen(Change(p, thing.type, f"{before} -> {thing.state or 'no state'}", was), said, before, thing.state)
        elif behind.said(said) != behind.said(at_hand[p].text or ""):
            yield Seen(Change(p, thing.type, "edited", was), said, before, thing.state)
        elif was:
            yield Seen(Change(p, thing.type, "moved", was), said, before, thing.state)


def _left(now: State, c: Change, said: str) -> Iterator[tuple[Link, bool]]:
    """Each field of a file that led to the one this change took away or moved, and leads nowhere now, and whether its type
    declares that field. A field may name a file by its number or its name, so the file as it was says which ones meant it."""
    kind, old = now.report.kinds.get(c.type), now.root / (c.was or c.path)
    ghost = bind.read(old, now.root, kind, said)[0] if kind else None
    if ghost is None:
        return
    every = {**BUILTIN, **now.report.kinds}
    here, there = (validate.Context.of(every, things, now.report.manifest.discriminator) for things in (now.report.instances, [ghost]))
    for i in now.report.instances:
        for f, v in validate.link_values(i, every[i.kind]) if i.kind in every else ():
            if here.resolve(f.target, v, i.path) is None and there.resolve(f.target, v, i.path):
                yield Link(i.path, f.name, v), f.source is not Source.PATH or f.required  # its path alone claims no file
    still = {(path, value) for path, value, source in behind.dependencies(now.report.instances, here) if source}
    for path, value, source in behind.dependencies(now.report.instances, there):
        if source == ghost.path and (path, value) not in still:
            yield Link(path, DEPENDS_ON, value), False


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
        for link, declared in _left(now, c, said[c.path]) if c.was or c.move == "gone" else ():
            if link.source not in {x.source for x in lost}:
                lost.add(link)
                yield Next(c.path, f"`{link.source}` still names it in `{link.field}`, as `{link.target}`", "change that link", declared)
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
    try:
        _, found, _ = answer(State(root, manifest, report), rev, told=False)
    except NoAnswer:
        return [], []
    return ([Violation(n.path, "link-unresolved", n.why, n.do) for n in found if n.broken],
            [Note(n.path, f"{n.why}. Next: {n.do}") for n in found if not n.broken])


def late(now: State, found: Iterable[Change], all_: Iterable[Behind]) -> Iterator[Next]:
    """What each change has left behind (behind.py), and, of the files `define` writes from a type's answers, what one edit
    left out. `define` is no part of a repository's copy, so there only the change in hand can show that one end moved alone.
    The page of a type in TEXT_KINDS is written by hand and not from its answers. Of what names the changed file in
    `depends-on`, `follows` tells, except where that file changed too and still did not catch up."""
    found, all_ = list(found), list(all_)
    touched = {c.path for c in found}
    for c in found:
        tests = []
        for b in all_:
            if c.path not in b.of or b.how == WRITTEN and b.path not in touched:
                continue
            if c.path == bind.display(now.manifest, now.root) and not touched.isdisjoint({*b.of} - {c.path}):
                continue  # a new type changes the manifest too, and it is the type that has something to say
            if b.how != TESTED:
                yield Next(c.path, f"{behind.subject(b)} is behind it", b.do)
            elif b.path == c.path or b.path not in touched:  # one that changed too is told under its own name
                tests.append(b)
        own = next((b for b in tests if b.path == c.path), None)
        others = {b.path: b for b in tests if b.path != c.path}
        if own:
            yield Next(c.path, "its last test is behind it", own.do)
        if len(others) == 1:
            yield from (Next(c.path, f"{behind.subject(b)} is behind it", b.do) for b in others.values())
        elif others:
            yield Next(c.path, f"the last test of {behind.listed(list(others))} is behind it", f"try each again. For the first, then {next(iter(others.values())).do.removeprefix('try it again, then ')}")
        for s in now.types:
            made = [p for p in (s.page, *s.steps) if (now.root / p).is_file()]
            if s.answers and c.path == s.answers and touched.isdisjoint(made):
                yield Next(c.path, f"{behind.listed(made)} {'are' if len(made) > 1 else 'is'} behind it", "run the plugin's `define` skill, which writes them again")
            elif s.answers and c.path in made and s.answers not in touched and not (c.path == s.page and s.name in TEXT_KINDS) and _by_hand(now.root / c.path):
                rest = [p for p in made if p != c.path]
                yield Next(c.path, f"`{s.answers}` is behind it" + (f", and {behind.listed(rest)} {'come' if len(rest) > 1 else 'comes'} from that" if rest else ""), f"make the same change in `{s.answers}`, then run the plugin's `define` skill")


def _by_hand(file: Path) -> bool:
    """Whether a file that `define` writes differs from what it wrote. One with no stamp, as Substrate's own types have, is
    taken for edited. One that came with Substrate has its answers there and not here."""
    stamp = provenance.peek(file)
    return stamp is None or stamp.source == WRITES and not provenance.as_written(file)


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
    for seen in found:
        c, before, after, it = seen.change, seen.before, seen.after, seen.outside
        kind = kinds.get(c.type)
        if before and after and before != after and kind:
            for h in kind.hooks_on(before, after):
                if h.hook is not HookKind.GUARD:
                    yield Next(c.path, f"`{c.type}` has a hook on {c.move}", (f"run `{h.skill}`" if h.skill else "") + (": " if h.skill and h.does else "") + h.does)
        if kind and kind.lifecycle and before != after and after and c.path in here and not kind.lifecycle.next(after):
            goal, left = validate.unproven(here[c.path], ctx)
            gives = {n for s in steps.read(here[c.path].prose) for n in s.delivers}
            named = [f"#{n}" for n, said in left.items() if (n in gives if gives else said)]
            if named and gives:
                yield Next(c.path, f"`{goal}` has no proof yet for {', '.join(named)}", f"run `{steps.ME} done {c.path}`, which writes it")
            elif named:
                yield Next(c.path, f"`{goal}` has no proof yet for {', '.join(named)}", "link where each landed in its `Proof`")
        event = {"new": "document-created", "gone": "", "moved": ""}.get(c.move, "document-updated" if before == after else "lifecycle-changed")
        payload = {**(it.told.fields if it else {}), "path": c.path, "type": c.type, "from-status": before, "to-status": after}
        for name, k in kinds.items():
            for s in k.logic.subscriptions:
                if s.event == event and dispatch.holds(dispatch.condition(s.condition), payload, now.root):
                    yield Next(c.path, f"`{name}` listens for {event} when {s.condition}", f"run its `{s.handler}`")
        for path, field in sorted(along.get(c.path, {}).items()):
            if path not in touched and c.move != "moved":  # a move is no change to what a file says (behind.py)
                yield (Next(c.path, f"`{path}` is behind it", "read that file again, and update it" + (" if it no longer holds" if it else f", and set its `{behind.CHECKED_AT}`" if here[path].frontmatter.get(behind.CHECKED_AT) else f" or set its `{behind.CHECKED_AT}`")) if field == DEPENDS_ON
                       else Next(c.path, f"`{path}` names it in `{field}`", "read that file again, and update it where it no longer holds"))
        if it and kind.lifecycle and before and after and after != before and after in kind.lifecycle.reachable(None) and after not in kind.lifecycle.reachable(before):
            yield Next(c.path, f"`{c.type}` has no move from {before} to {after}", "ask whoever made it, or add the move to the type")
        for v in now.report.unfit.get(c.path, ()) if it and not it.told.gone else ():
            yield Next(c.path, f"it does not fit `{c.type}`: {v.message}", f"mend it in {it.system.name}, or change the type")
    yield from broken(now, [s for s in found if not s.outside])


def lost(report, gone: Collection[str], known: Container[tuple[str, str]] = ()) -> Iterator[Next]:
    """Each file that still names a thing of `gone`, which its system took away, but for the pairs of a file and a thing in `known`."""
    for path, it in report.heard.linked(report.instances) if gone else ():
        if it.path in gone and it.told.gone and (path, it.path) not in known:
            yield Next(it.path, f"`{path}` still names it", "change that link", True)


def nested(now: State, rev: str) -> Iterator[tuple[State, str]]:
    """The repository as each manifest that `also` names reads it, with its folder, when anything beside that manifest
    differs from `rev`."""
    also = now.report.manifest.also
    moved = [e.subject for e in Git(now.root).changes(rev).whole()] if also else []
    for file in also:
        home = bind.display(file.parent, now.root)
        if home == "." or any(p.startswith(home + "/") for p in moved):
            if inner := read(file.with_name(file.name.removesuffix(NESTED)), file):
                yield inner, bind.display(inner.root, now.root)


def from_outside(now: State, inner: State, folder: str, found: Iterable[Change]) -> Callable[[str], str]:
    """Gives a path, or a sentence of the inner repository that names some, as one reads it from the outer root. A command
    in it gets the two flags that send it to the inner one."""
    known = {*inner.graph.things, *inner.parts, *(b.path for b in inner.report.behind), *(p for c in found for p in (c.path, c.was) if p)}
    flags = f" --root {folder} --manifest {bind.display(inner.manifest, now.root)}"

    def path(p: str) -> str:
        return os.path.relpath(p, now.root) if p.startswith("/") else f"{folder}/{p}" if p in known else p

    return lambda text: re.sub(r"`([^`\n]+)`", lambda m: f"`{m[1]}{flags}`" if m[1].startswith("substrate ") else f"`{path(m[1])}`", text) if "`" in text else path(text)


def answer(now: State, rev: str, told: bool = True) -> tuple[list[Change], list[Next], set[str]]:
    """Each change since `rev`, what it sets off, and the changes that are in other systems, which `told` asks for."""
    seen = [*changes(now, rev), *(since(now, rev) if told else ())]
    away = {s.change.path for s in seen if s.outside}
    found, after, old = {s.change.path: s.change for s in seen}, [*follows(now, seen)], list(now.report.behind)
    for inner, folder in nested(now, rev):
        seen = list(changes(inner, rev))
        out = from_outside(now, inner, folder, [s.change for s in seen])
        found |= {out(s.change.path): replace(s.change, path=out(s.change.path), was=out(s.change.was)) for s in seen}
        after += [replace(n, path=out(n.path), why=out(n.why), do=out(n.do)) for n in follows(inner, seen)]
        old += [replace(b, path=out(b.path), of=tuple(map(out, b.of)), do=out(b.do)) for b in inner.report.behind]
    after += [*late(now, found.values(), old), *(lost(now.report, away) if told else ())]
    last = {(n.path, n.why, n.do): n for n in sorted(after, key=lambda n: n.broken)}  # two manifests may both tell of one link, and the one that refuses it counts
    return list(found.values()), [last[k] for k in dict.fromkeys((n.path, n.why, n.do) for n in after)], away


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
        return answer(now, args.rev)

    try:
        if args.staged:
            with githooks.staged(root) as tree:
                inside = githooks.copied(manifest, root, tree)
                heard.carry(manifest, inside)
                out = run(tree, inside)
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
