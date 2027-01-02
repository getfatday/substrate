"""What other systems last said of the things this repository links to, as `hear` wrote it down (hear.py).

    .substrate/heard/github.json     beside the manifest, one file for each adapter. Git ignores the folder

A link belongs to the adapter whose own file has a pattern for it in `links` (systems.py), and to none when no such file
does. Nothing here asks a system. `check`, `parts` and `plan` read its last answer here and say how old it is. What nobody
has asked about, or no system could tell, is `not checked`, which is no fault of the file that links to it. The one thing
`check` refuses is a link to what its system said is not there.

A row of the manifest may bind a type to a system in place of a folder, such as `| jira:issue | jira-issue |`. Each issue
is then a thing of that type, and instances() gives it in the form a file has, so that no command sees which system told
of it. Its `path` is the link a person opens it by.

A system's words are another's, so they are made safe to print as they are read (adapter.one_line).
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, fields, replace
from datetime import datetime, timezone
from pathlib import Path

from . import bind, git, provenance, systems, validate
from .adapter import Answer, Item, Said, one_line
from .lint import values
from .model import ANY_KIND, Bound, Instance, Kind, Manifest, Note, Rule, Violation
from .steps import LINK, WAITS
from .systems import System

HEAR = "python3 .substrate/substrate hear"
CODE = re.compile(r"`[^`\n]*`")  # a link in code shows how one is written
RULES = {"link-gone": Rule("No file links to a thing that its system said is not there.", "Whoever follows the link finds nothing, and a step that waits for it waits for good.")}


def _safe(value: object) -> object:
    """A value that a system gave, with each text in it safe to print."""
    if isinstance(value, str):
        return one_line(value)
    if isinstance(value, list):
        return [_safe(v) for v in value]
    return {one_line(str(k)): _safe(v) for k, v in value.items()} if isinstance(value, dict) else value


@dataclass(frozen=True)
class Told:
    """What a system last said of one thing."""

    at: str = ""  # when, in UTC. Empty when it never did
    gone: bool = False  # it said that the thing is not there
    type: str = ""
    state: str = ""
    title: str = ""
    version: str = ""
    link: str = ""  # where a person opens it
    fields: Mapping[str, object] = field(default_factory=dict)
    change: str = ""  # the last change heard of it: new, edited or gone. Empty while it is as it was first heard
    was: str = ""  # the state it was in before that change
    heard: str = ""  # when that change was heard
    tried: str = ""  # when it was last asked, where it gave no answer
    why: str = ""  # what stood in the way then

    @classmethod
    def of(cls, row: object) -> Told:
        """A row of the file, whoever wrote it."""
        held = row if isinstance(row, dict) else {}
        said = held.get("fields")
        return cls(**{n: one_line(held[n]) for n in TEXTS if isinstance(held.get(n), str)}, gone=held.get("gone") is True, fields=_safe(said) if isinstance(said, dict) else {})

    @classmethod
    def item(cls, x: Item, now: str) -> Told:
        return cls(now, type=one_line(x.type), state=one_line(x.state), title=one_line((x.text or "").strip(), 200), version=one_line(x.version), link=one_line(x.link), fields=_safe(dict(x.fields)))

    def row(self) -> dict[str, object]:
        return {f.name: v for f in fields(self) if (v := getattr(self, f.name))}

    def same(self, other: Told) -> bool:
        """Whether the system says of it what it said then."""
        return all(getattr(self, n) == getattr(other, n) for n in ("gone", "type", "state", "title", "version", "link", "fields"))

    def then(self, answer: Answer[Item], now: str, listed: bool = False) -> Told:
        """What is known once a system gave this answer. One that tells nothing leaves what it said before. `listed` says
        that the system told of every such thing before, so that one nobody heard of is new."""
        if answer.said is Said.NOT_THERE:
            return replace(self, gone=True, state="", version="", fields={}, at=now, tried="", why="").after(self, now)
        if not answer.found:
            return replace(self, tried=now, why=one_line(answer.why))
        return Told.item(answer.found[0], now).after(self, now, listed)

    def after(self, before: Told, now: str, listed: bool = False) -> Told:
        """The same, with the change that led to it: what is different from before, else the one before had."""
        if self.same(before):
            return replace(self, change=before.change, was=before.was, heard=before.heard)
        if not before.at and (self.gone or not listed):  # heard of for the first time, which is no change in it
            return replace(self, change="", was="", heard="")
        return replace(self, change="gone" if self.gone else "new" if before.gone or not before.at else "edited", was=before.state, heard=now)


TEXTS = tuple(f.name for f in fields(Told) if f.type == "str")


@dataclass(frozen=True)
class Record:
    """All that one system last said, and where to go on from."""

    things: Mapping[str, Told] = field(default_factory=dict)  # by the id of each
    next: str = ""  # the bookmark `changes` goes on from
    listed: tuple[str, ...] = ()  # the types of which it told everything there is


@dataclass(frozen=True)
class Outside:
    """A thing in another system: one that a file links to, or one of a type that a row binds to that system."""

    link: str  # the part of a link that names the thing
    id: str = ""
    system: System | None = None  # None when no adapter that runs has such links
    told: Told = Told()
    why: str = "no adapter the manifest names holds such links"  # with no system, the reason
    kind: str = ""  # the type of this repository it is of, where a row binds one
    away: bool = False  # it is a file of another repository, whose types are not the ones here

    @property
    def path(self) -> str:
        """What it goes by here, in place of a file's path. Two links to a thing of a type are one thing."""
        return self.told.link if self.kind and "://" in self.told.link else self.link

    @property
    def means(self) -> str:
        """`done` or `given up` once its state says so, `gone` when it is not there, and nothing while it goes on or nobody knows."""
        return "gone" if self.told.gone else self.system.states.get((self.told.type, self.told.state), "") if self.system and self.told.at else ""

    def says(self) -> str:
        """What was last heard of it and when, or why it is not checked."""
        if not self.system:
            return f"not checked, since {self.why}"
        name, t = self.system.name, self.told
        if not t.at:
            return f"not checked, since {f'{name} gave no answer {ago(t.tried)}: {t.why}' if t.tried else f'nobody has asked {name}'}"
        return f"{'not there' if t.gone else t.state or 'there'}, as {name} said {ago(t.at)}" + (f". It gave no answer {ago(t.tried)}: {t.why}" if t.tried else "")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def since(when: str) -> float:
    """The seconds since a time in UTC."""
    return (datetime.now(timezone.utc) - datetime.fromisoformat(when.replace("Z", "+00:00"))).total_seconds()


def ago(when: str) -> str:
    """How long ago a time in UTC was, in words."""
    try:
        seconds = since(when)
    except (TypeError, ValueError):  # a file that somebody edited
        return "at some time"
    for name, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            return f"{int(seconds // size)} {name}{'s' * (seconds >= 2 * size)} ago"
    return "just now"


def links(text: str) -> list[str]:
    """The links to the web a text holds. One in code is an example, but on a `Depends on:` line it is waited for."""
    if "://" not in text:
        return []
    near = "\n".join(line for line in text.split("\n") if "://" in line)
    return list(dict.fromkeys(m["url"] or m["bare"] for m in LINK.finditer("\n".join([CODE.sub("", near), *WAITS.findall(text)]))))


class Heard:
    """What each adapter the manifest names last said, of those that have `links` or that a row binds a type to. `others`
    reads the adapters beside the manifest that it does not name, which is done only for a link that none of the first has."""

    def __init__(self, manifest: Path, named: Iterable[System], others: Callable[[], Iterable[System]] = tuple, bound: Iterable[Bound] = (), kinds: Mapping[str, Kind] | None = None, called: Callable[[], Collection[str]] = tuple) -> None:
        self.folder = bind.beside(manifest, "heard")
        self.named, self.bound, self.kinds = list(named), tuple(bound), kinds or {}
        self.systems = [s for s in self.named if s.links or any(b.system == s.name for b in self.bound)]
        self.others = functools.cache(lambda: list(others()))
        self.called = functools.cache(called)
        self._kind = {(b.system, b.of): b.kind for b in self.bound if b.kind in self.kinds}
        self._told: dict[str, Record] = {}
        self._ids: dict[str, dict[str, str]] = {}

    def file(self, system: System) -> Path:
        return self.folder / f"{system.name}.json"

    def record(self, system: System) -> Record:
        """What one system last said. Nothing when nobody asked, or the file does not read."""
        if system.name not in self._told:
            try:
                held = json.loads(self.file(system).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                held = {}
            held = held if isinstance(held, dict) else {}
            things, listed = held.get("things"), held.get("listed")
            self._told[system.name] = Record({i: Told.of(row) for i, row in things.items()} if isinstance(things, dict) else {}, str(held.get("next") or ""), tuple(map(str, listed)) if isinstance(listed, list) else ())
        return self._told[system.name]

    def told(self, system: System) -> Mapping[str, Told]:
        """The same, by the id of each thing."""
        return self.record(system).things

    def having(self, told: Mapping[str, Record]) -> Heard:
        """The same once these systems, by name, have said this."""
        other = Heard.__new__(Heard)
        other.__dict__ = {**self.__dict__, "_told": {**self._told, **told}, "_ids": {}}
        return other

    def save(self, system: System) -> None:
        """Write down what one system last said, whole or not at all, in a folder that git is told to ignore."""
        self.folder.mkdir(parents=True, exist_ok=True)
        if not (ignore := self.folder / ".gitignore").is_file():
            ignore.write_text("# What other systems last said, as `substrate hear` heard it here. Each clone asks for itself.\n*\n", encoding="utf-8")
        record, text = self.record(system), lambda value: json.dumps(value, ensure_ascii=False)
        rows = ",\n".join(f"  {text(i)}: {text(t.row())}" for i, t in sorted(record.things.items()))
        part = self.file(system).with_suffix(f".{os.getpid()}.part")
        part.write_text(f'{{\n "next": {text(record.next)},\n "listed": {text(list(record.listed))},\n "things": {{\n{rows}\n }}\n}}\n', encoding="utf-8")
        os.replace(part, self.file(system))

    def types(self, system: System) -> tuple[str, ...]:
        """What the system calls its things that are of a type here."""
        return tuple(of for name, of in self._kind if name == system.name)

    def thing(self, system: System, id: str, link: str = "") -> Outside:
        told = self.told(system).get(id, Told())
        own = told.link if "://" in told.link else f"{system.name}:{id}"  # anything else a system gives could be the path of a file here
        return Outside(link or own, id, system, told, kind=self._kind.get((system.name, told.type), ""))

    def find(self, link: str) -> Outside:
        """The thing a link leads to, and whose it is. Of two adapters that hold such links, the manifest's first. A file of
        this repository is here, so no adapter is asked about it."""
        if self.away(link) is False:
            return Outside(link, why="it is a file of this repository. Link the pull request that the step waits for")
        for s in self.systems:
            if m := s.links and s.links.match(link):
                return self.thing(s, m[1], m[0])
        other = next((s for s in self.others() if s.links and s.links.match(link)), None)
        return Outside(link, why=f"{Outside.why}. {other.path} does, once `## Collections` has the row `{row(other)}` at its top") if other else Outside(link)

    def away(self, link: str) -> bool | None:
        """Whether an address on GitHub leads to a file of another repository. None for any other link, and where no remote says what
        this one is called."""
        file = validate.GITHUB_FILE.match(link)
        return file[1].lower() not in names if file and (names := self.called()) else None

    def meant(self, target: str, value: str) -> Outside | None:
        """The thing that a link field's value names, by its link or its id, where the type `target` has its things in
        another system. None when it has none there, or the value can name no such thing."""
        bound = [b for b in self.bound if b.kind in self.kinds and self.kinds[b.kind].is_a(target)]
        if "://" in value:
            it = self.find(link := next(iter(links(value)), ""))
            if self.away(link):
                return replace(it, away=True)
            return it if it.system and it.system.name in {b.system for b in bound} else None
        name = validate.wikilink(value) or value
        if target == ANY_KIND or validate.link_path(name) is not None:  # any file's name would do, or it is the path of one
            return None
        mine = [self.thing(s, self.exact(s, name)) for b in bound for s in self.systems if s.name == b.system]
        return next((it for it in mine if it.told.at), mine[0] if mine else Outside(name) if bound else None)

    def exact(self, system: System, id: str) -> str:
        """The id as its system writes it, which a file may write in other letters."""
        if id in self.told(system):
            return id
        if system.name not in self._ids:
            self._ids[system.name] = {validate.key(i): i for i in self.told(system)}
        return self._ids[system.name].get(validate.key(id), id)

    def look(self, link: str) -> tuple[bool | None, str]:
        """For a step that waits (steps.Look): whether the wait is over, None when nothing was heard, and what was last heard."""
        it = self.find(link)
        no_more = {"given up": ", so it will not be done", "gone": ""}.get(it.means)
        return (it.means == "done" if it.told.at else None), it.says() + (f"{no_more}. Change the line, or drop the PR" if no_more is not None else "")

    def _written(self, i: Instance) -> Iterator[Outside]:
        """What a file's text and frontmatter link to. An adapter shows links, and follows none."""
        if self.systems and i.kind != systems.KIND and i.path.endswith(".md") and not i.system:
            yield from (it for link in links(f"{i.frontmatter or ''}\n{i.prose}") if (it := self.find(link)).system)

    def names(self, i: Instance) -> Iterator[Outside]:
        """What the link fields of a file, or of a thing in another system, name by its id."""
        kind = self.kinds.get(i.kind) if self._kind else None
        for f in kind.links if kind else ():
            yield from (it for v in values(i.fields.get(f.name)) if "://" not in v and (it := self.meant(f.target, v)) and it.system)

    def linked(self, instances: Iterable[Instance]) -> Iterator[tuple[str, Outside]]:
        """Each thing of a system here that a file of a type links to, after the file."""
        for i in instances if self.systems else ():
            yield from ((i.path, it) for it in (*self._written(i), *self.names(i)))

    def things(self) -> Iterator[Outside]:
        """Each thing of a type here that its system told of, and those it said are gone."""
        return (it for s in self.systems if self.types(s) for i in self.told(s) if (it := self.thing(s, i)).kind and it.told.at)

    def instances(self) -> list[Instance]:
        """Each that is there, in the form of a file of its type: its id, its state and its fields, and no text but how it opens."""
        return [self.instance(it) for it in self.things() if not it.told.gone]

    def instance(self, it: Outside) -> Instance:
        kind, t = self.kinds[it.kind], it.told
        own = {f.name: v for f in kind.fields if (v := t.fields.get(f.name, f.default)) is not None}
        if kind.lifecycle and t.state:
            own[kind.lifecycle.field] = t.state
        return Instance(it.path, Path(it.path), it.kind, own, {}, (), t.title, system=it.system.name, told_id=it.id)

    def wrong(self, file: str) -> Iterator[Violation]:
        """Each row of the manifest `file` that binds a type to what no adapter tells of."""
        for b in self.bound:
            system = next((s for s in self.named if s.name == b.system), None)
            other = next((s for s in self.others() if s.name == b.system), None) if system is None else None
            if system is None:
                yield Violation(file, "manifest-invalid", f"collection `{b}` names `{b.system}`, and no adapter of that name has a row of its own", f"add the row `{row(other)}` at the top of `## Collections`" if other else "fix the name, or write the adapter")
            elif b.of not in (of := list(dict.fromkeys(t for a in ("list", "get") if a in system.abilities for t in system.abilities[a].of))):
                yield Violation(file, "manifest-invalid", f"collection `{b}`: {system.path} tells of {', '.join(of) or 'nothing'}, and of no `{b.of}`", "name one of those")

    def unfit(self, file: str, there: Iterable[Instance], wrong: Collection[str]) -> Iterator[Note]:
        """One note on the manifest `file` for each type with things in another system that break it, however many do. Whoever
        commits here did not write them, so `check` refuses nothing for one. `there` holds them all, and `wrong` the paths of those."""
        count = Counter((i.kind, i.system, i.path in wrong) for i in there)
        for (kind, system, bad), n in count.items():
            if bad:
                yield Note(file, f"{n} of {n + count[kind, system, False]} things of the type `{kind}` in {system} {'do' if n > 1 else 'does'} not fit it. `parts {kind}` names them")

    def unasked(self, file: str, instances: Iterable[Instance]) -> Iterator[Note]:
        """One note on the manifest `file` for each system that a type here has its things in, when files link to some of
        them that nobody has asked about. A link that cannot be told right from wrong must not look as if it were right."""
        silent: dict[str, dict[str, str]] = {}
        for _, it in self.linked(i for i in instances if not i.system) if self._kind else ():
            if it.system and not it.told.at and self.types(it.system):
                silent.setdefault(it.system.name, {}).setdefault(validate.key(it.id), it.id)
        for name, ids in silent.items():
            few = ", ".join(list(ids.values())[:3]) + f" and {len(ids) - 3} more" * (len(ids) > 3)
            yield Note(file, f"nothing was heard from {name} about {few}, so links to {'them are' if len(ids) > 1 else 'it are'} not checked. Run `{HEAR} {name}`, then check again")

    def holds(self, kind: str) -> Iterator[str]:
        """For each row that binds a type to a system: how many of its things that told of, and when."""
        for b in self.bound:
            if b.kind == kind:
                system = next((s for s in self.systems if s.name == b.system), None)
                at = [t.at for t in self.told(system).values() if t.type == b.of and t.at and not t.gone] if system else []
                yield f"things: {len(at)} in {b}, as {b.system} said {ago(max(at))}" if at else f"things: none heard of in {b}. `{HEAR}` asks"

    def violations(self, instances: Iterable[Instance]) -> Iterator[Violation]:
        """`link-gone` for each link to what its system said is not there. Nothing is read when none said so."""
        if any(t.gone for s in self.systems for t in self.told(s).values()):
            for i in instances:
                for it in self._written(i):
                    if it.told.gone:
                        yield Violation(i.path, "link-gone", f"{it.link} is {it.says()}", f"change the link, or run `{HEAR}` if it is there now")


def row(system: System) -> str:
    """The manifest's row that lets an adapter run."""
    return f"| {system.path} | {systems.KIND} |"


def of(root: Path, manifest: Manifest, kinds: Mapping[str, Kind]) -> Heard:
    """What was heard in a repository, from each adapter that a Collections row names by its whole path."""
    def read(files: Iterable[tuple[Path, str]]) -> list[System]:
        found = [bind.read(file, root, kinds[kind])[0] for file, kind in files if kind in kinds and kinds[kind].is_a(systems.KIND) and file.is_file()]
        return [systems.read(inst)[0] for inst in found if inst]

    beside = lambda: sorted((manifest.path.parent / provenance.ADAPTERS).glob("*.md"))  # noqa: E731
    return Heard(manifest.path, read((root / c.glob, c.kind) for c in manifest.collections), lambda: [s for s in read((f, systems.KIND) for f in beside()) if not systems.named(manifest, s)], manifest.bound, kinds, lambda: git.names(root))


def near(file: Path) -> Heard:
    """What was heard in the repository that holds a file. Nothing when it has no manifest that loads."""
    file = file.resolve()
    root = next((p for p in file.parents if (p / ".substrate/manifest.md").is_file()), None)
    manifest = bind.load_manifest(root / ".substrate/manifest.md", root)[0] if root else None
    return of(root, manifest, bind.load_kinds(manifest, root)[0]) if manifest else Heard(file, ())


def carry(manifest: Path, copy: Path) -> None:
    """Put what was heard beside a copy of the manifest, as the index holds it. Git ignores it, so the index does not."""
    if (said := bind.beside(manifest, "heard")).is_dir():
        shutil.copytree(said, bind.beside(copy, "heard"), dirs_exist_ok=True)
