"""What other systems last said of the things this repository links to, as `hear` wrote it down (hear.py).

    .substrate/heard/github.json     beside the manifest, one file for each adapter. Git ignores the folder

A link belongs to the adapter whose own file has a pattern for it in `links` (systems.py), and to none when no such file
does. Nothing here asks a system. `check`, `parts` and `plan` read its last answer here and say how old it is. What nobody
has asked about, or no system could tell, is `not checked`, which is no fault of the file that links to it. The one thing
`check` refuses is a link to what its system said is not there.

A system's words are another's, so they are made safe to print as they are read (adapter.one_line).
"""
from __future__ import annotations

import functools
import json
import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path

from . import bind, provenance, systems
from .adapter import Answer, Item, Said, one_line
from .model import Instance, Kind, Manifest, Rule, Violation
from .steps import LINK, WAITS
from .systems import System

HEAR = "python3 .substrate/substrate hear"
CODE = re.compile(r"`[^`\n]*`")  # a link in code shows how one is written
RULES = {"link-gone": Rule("No file links to a thing that its system said is not there.", "Whoever follows the link finds nothing, and a step that waits for it waits for good.")}


@dataclass(frozen=True)
class Told:
    """What a system last said of one thing."""

    at: str = ""  # when, in UTC. Empty when it never did
    gone: bool = False  # it said that the thing is not there
    type: str = ""
    state: str = ""
    title: str = ""
    tried: str = ""  # when it was last asked, where it gave no answer
    why: str = ""  # what stood in the way then

    @classmethod
    def of(cls, row: object) -> Told:
        """A row of the file, whoever wrote it."""
        held = row if isinstance(row, dict) else {}
        return cls(**{f.name: one_line(held[f.name]) for f in fields(cls) if f.name != "gone" and isinstance(held.get(f.name), str)}, gone=held.get("gone") is True)

    def then(self, answer: Answer[Item], now: str) -> Told:
        """What is known once a system gave this answer. One that tells nothing leaves what it said before."""
        if answer.said is Said.NOT_THERE:
            return Told(now, gone=True)
        if not answer.found:
            return replace(self, tried=now, why=one_line(answer.why))
        x = answer.found[0]
        return Told(now, type=one_line(x.type), state=one_line(x.state), title=one_line((x.text or "").strip(), 200))


@dataclass(frozen=True)
class Outside:
    """A thing in another system that a file links to."""

    link: str  # the part of it that names the thing
    id: str = ""
    system: System | None = None  # None when no adapter that runs has such links
    told: Told = Told()
    hint: str = ""  # with no system, what would give it one

    @property
    def means(self) -> str:
        """`done` or `given up` once its state says so, `gone` when it is not there, and nothing while it goes on or nobody knows."""
        return "gone" if self.told.gone else self.system.states.get((self.told.type, self.told.state), "") if self.system and self.told.at else ""

    def says(self) -> str:
        """What was last heard of it and when, or why it is not checked."""
        if not self.system:
            return f"not checked, since no adapter the manifest names holds such links{self.hint}"
        name, t = self.system.name, self.told
        if not t.at:
            return f"not checked, since {f'{name} gave no answer {ago(t.tried)}: {t.why}' if t.tried else f'nobody has asked {name}'}"
        return f"{'not there' if t.gone else t.state or 'there'}, as {name} said {ago(t.at)}" + (f". It gave no answer {ago(t.tried)}: {t.why}" if t.tried else "")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ago(when: str) -> str:
    """How long ago a time in UTC was, in words."""
    try:
        seconds = (datetime.now(timezone.utc) - datetime.fromisoformat(when.replace("Z", "+00:00"))).total_seconds()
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
    """What each adapter that has `links`, and that the manifest names, last said. `others` reads the adapters beside the
    manifest that it does not name, which is done only for a link that none of the first has."""

    def __init__(self, manifest: Path, named: Iterable[System], others: Callable[[], Iterable[System]] = tuple) -> None:
        self.folder = bind.beside(manifest, "heard")
        self.systems = [s for s in named if s.links]
        self.others = functools.cache(lambda: [s for s in others() if s.links])
        self._told: dict[str, Mapping[str, Told]] = {}

    def file(self, system: System) -> Path:
        return self.folder / f"{system.name}.json"

    def told(self, system: System) -> Mapping[str, Told]:
        """What one system last said, by the id of each thing. Nothing when nobody asked, or the file does not read."""
        if system.name not in self._told:
            try:
                held = json.loads(self.file(system).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                held = {}
            self._told[system.name] = {i: Told.of(row) for i, row in held.items()} if isinstance(held, dict) else {}
        return self._told[system.name]

    def having(self, told: Mapping[str, Mapping[str, Told]]) -> Heard:
        """The same once these systems, by name, have said this."""
        other = Heard.__new__(Heard)
        other.__dict__ = {**self.__dict__, "_told": {**self._told, **told}}
        return other

    def save(self, system: System) -> None:
        """Write down what one system last said, whole or not at all, in a folder that git is told to ignore."""
        self.folder.mkdir(parents=True, exist_ok=True)
        if not (ignore := self.folder / ".gitignore").is_file():
            ignore.write_text("# What other systems last said, as `substrate hear` heard it here. Each clone asks for itself.\n*\n", encoding="utf-8")
        rows = {i: {k: v for k, v in asdict(t).items() if v} for i, t in sorted(self.told(system).items())}
        part = self.file(system).with_suffix(f".{os.getpid()}.part")
        part.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(part, self.file(system))

    def find(self, link: str) -> Outside:
        """The thing a link leads to, and whose it is. Of two adapters that hold such links, the manifest's first."""
        for s in self.systems:
            if m := s.links.match(link):
                return Outside(m[0], m[1], s, self.told(s).get(m[1], Told()))
        other = next((s for s in self.others() if s.links.match(link)), None)
        return Outside(link, hint=f". {other.path} does, once `## Collections` has the row `{row(other)}` at its top" if other else "")

    def look(self, link: str) -> tuple[bool, str]:
        """For a step that waits (steps.Look): whether the wait is over, and what was last heard."""
        it = self.find(link)
        no_more = {"given up": ", so it will not be done", "gone": ""}.get(it.means)
        return it.means == "done", it.says() + (f"{no_more}. Change the line, or drop the PR" if no_more is not None else "")

    def linked(self, instances: Iterable[Instance]) -> Iterator[tuple[str, Outside]]:
        """Each thing of a system here that a file of a type links to, after the file. An adapter shows links, and follows none."""
        for i in instances if self.systems else ():
            if i.kind != systems.KIND and i.path.endswith(".md"):
                for link in links(f"{i.frontmatter or ''}\n{i.prose}"):
                    if (it := self.find(link)).system:
                        yield i.path, it

    def violations(self, instances: Iterable[Instance]) -> Iterator[Violation]:
        """`link-gone` for each link to what its system said is not there. Nothing is read when none said so."""
        if any(t.gone for s in self.systems for t in self.told(s).values()):
            for path, it in self.linked(instances):
                if it.told.gone:
                    yield Violation(path, "link-gone", f"{it.link} is {it.says()}", f"change the link, or run `{HEAR}` if it is there now")


def row(system: System) -> str:
    """The manifest's row that lets an adapter run."""
    return f"| {system.path} | {systems.KIND} |"


def of(root: Path, manifest: Manifest, kinds: Mapping[str, Kind]) -> Heard:
    """What was heard in a repository, from each adapter that a Collections row names by its whole path."""
    def read(files: Iterable[tuple[Path, str]]) -> list[System]:
        found = [bind.read(file, root, kinds[kind])[0] for file, kind in files if kind in kinds and kinds[kind].is_a(systems.KIND) and file.is_file()]
        return [systems.read(inst)[0] for inst in found if inst]

    beside = lambda: sorted((manifest.path.parent / provenance.ADAPTERS).glob("*.md"))  # noqa: E731
    return Heard(manifest.path, read((root / c.glob, c.kind) for c in manifest.collections), lambda: [s for s in read((f, systems.KIND) for f in beside()) if not systems.named(manifest, s)])


def near(file: Path) -> Heard:
    """What was heard in the repository that holds a file. Nothing when it has no manifest that loads."""
    file = file.resolve()
    root = next((p for p in file.parents if (p / ".substrate/manifest.md").is_file()), None)
    manifest = bind.load_manifest(root / ".substrate/manifest.md", root)[0] if root else None
    return of(root, manifest, bind.load_kinds(manifest, root)[0]) if manifest else Heard(file, ())
