"""The systems a repository reaches through programs of its own, as their files of type `adapter` say.

Such a file names each ability and the program it runs. The programs sit in the folder beside it, with what the system
once said:

    .substrate/adapters/tickets.md                    the typed file
    .substrate/adapters/tickets/tickets.py            a program, run from this folder
    .substrate/adapters/tickets/saved/before/...      what the system said, a folder for each moment

An adapter runs only once the manifest names its file, in a Collections row that holds the whole path. `check` takes it
only with a passing run of its present text, which `try` makes and writes down (try_adapter.py). Nothing here starts a
program: `check` compares each file's hash with the one in that run.
"""
from __future__ import annotations

import hashlib
import re
import shlex
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import git, provenance
from .adapter import ABILITIES, ACTS, Sent
from .model import TRIED, Behind, Instance, Kind, Manifest, Rule, Violation

KIND = "adapter"
CONTRACT = 1  # the form of question and answer that a program speaks (program.py). A later form goes beside it: a program written for 1 goes on being asked in 1 (D273)
WAIT = 30  # the seconds a program has, where its file names none
TAKEN = ("files", "git")  # the adapters that are built in
MOMENTS = ("before", "after", "empty", "part")  # a folder of saved answers each
RECEIPTS = tuple(s.value for s in Sent)
MEANS = ("done", "given up")  # what a state says to whoever waits for the thing. One that says neither is still going
ENV = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\??")
RULES = {"adapter-untried": Rule("An adapter with programs has a passing run of its present text.", "A change to one can turn a system that does not answer into one with nothing in it, and nobody would see it.")}


@dataclass(frozen=True)
class Ability:
    of: tuple[str, ...]  # the types of things it is about
    runs: tuple[str, ...]  # the command's words, which no shell reads


@dataclass(frozen=True)
class Thing:
    """A thing that is in the system in one moment, as a person wrote it down."""

    id: str
    type: str
    text: str | None  # None where nobody wrote down what it says
    state: str | None = None  # the same
    send: str | None = field(default=None, compare=False)  # for an agent, what the receipt says of a message to it then. Nobody has to write it down
    stop: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class System:
    name: str
    path: str  # its typed file, from the root
    file: Path
    abilities: Mapping[str, Ability]
    cannot: Mapping[str, str] = field(default_factory=dict)  # by ability, why it has none, where its file says so
    keys: tuple[str, ...] = ()  # the variables its programs need, by name
    may: tuple[str, ...] = ()  # those they read where they are set, and can do without
    wait: int = WAIT
    things: Mapping[str, tuple[Thing, ...]] = field(default_factory=dict)  # by moment
    notes: Mapping[str, str] = field(default_factory=dict)  # by moment, why it never happens, where no answers are saved for it
    links: re.Pattern[str] | None = None  # the links that lead to its things. Group 1 is the thing's id
    states: Mapping[tuple[str, str], str] = field(default_factory=dict)  # by type and state, one of MEANS
    session: str = ""  # for a harness, the variable that holds which of its sessions a command was typed in

    @property
    def folder(self) -> Path:
        return self.file.with_suffix("")

    def id_of(self, link: str) -> str | None:
        """The id of the thing a link leads to, and None for a link that is another system's."""
        return m[1] if self.links and (m := self.links.match(link)) else None


Wrong = list[tuple[str, str]]  # each thing that is wrong, and how to mend it


def read(inst: Instance) -> tuple[System, Wrong]:
    """The system a typed file describes, and each thing wrong with what the file says."""
    f, wrong = inst.fields, []
    abilities, cannot = _abilities(f.get("abilities"), inst.file.with_suffix(""), wrong)
    types = {t for a in abilities.values() for t in a.of}
    things, notes = _saved(f.get("saved"), types, wrong)
    states = _states(f.get("states"), types, things, wrong)
    links = _links(f["links"], abilities, states, wrong) if "links" in f else None
    keys, wait = f.get("keys"), f.get("wait", WAIT)
    keys = tuple(map(str, keys)) if isinstance(keys, list) else ()
    if abilities:
        if isinstance(form := f.get("contract"), (int, float)) and form > CONTRACT:
            wrong.append((f"it is written for contract {form}, and this repository's Substrate speaks {CONTRACT}", f"bring Substrate up to date here with `/substrate:setup`, or write its programs for `contract: {CONTRACT}`"))
        elif form != CONTRACT:
            wrong.append((f"`contract` is {f.get('contract', 'not there')}", f"write `contract: {CONTRACT}`, the form of question and answer this Substrate speaks"))
        if inst.id != inst.file.stem:
            wrong.append((f"`name` is `{inst.id}`, and the file is {inst.file.name}", f"write `name: {inst.file.stem}`, since its folder goes by that name too"))
        if bad := next((n for n, k in enumerate(keys, 1) if not ENV.fullmatch(k)), None):  # not shown, since it may be a key
            wrong.append((f"number {bad} of its `keys` is no name of an environment variable", "write the name alone, such as TICKETS_TOKEN, or TICKETS_TOKEN? for one it can do without, and never the key itself"))
        if (session := f.get("session")) and not (isinstance(session, str) and ENV.fullmatch(session) and session[-1] != "?"):
            wrong.append((f"`session` is `{session}`, which is no name of an environment variable", "write the name alone, such as CREW_SESSION"))
        if not isinstance(wait, int) or wait < 1:
            wrong.append((f"`wait` is {wait}", "give the seconds a program has, 1 or more"))
    return System(inst.id, inst.path, inst.file, abilities, cannot, tuple(k for k in keys if k[-1:] != "?"), tuple(k[:-1] for k in keys if k[-1:] == "?"), wait, things, notes, links, states, str(f.get("session") or "")), wrong


def _links(pattern: object, abilities: Collection[str], states: Mapping[tuple[str, str], str], wrong: Wrong) -> re.Pattern[str] | None:
    """The pattern for the links that lead to its things. What follows the part it matches starts with `/`, `?` or `#`, so
    that the link to number 123 is none to number 12."""
    try:
        re.compile(str(pattern))  # first alone, so that an error names a place in what was written
        found = re.compile(rf"(?:{pattern})(?=[/?#]|\Z)")
    except re.error as e:
        wrong.append((f"`links` is no pattern: {e}", "write a regular expression for the whole link, such as `https://tickets\\.example/(T-\\d+)`"))
        return None
    if found.groups != 1:
        wrong.append((f"`links` has {found.groups or 'no'} group{'s' * (found.groups != 1)}", "put one pair of brackets in it, around the thing's id. A pair that only holds words together starts with `(?:`"))
        return None
    if "get" not in abilities:
        wrong.append(("it has `links` and no `get`", "add `get`, which says what a thing that is linked to is"))
    if "done" not in states.values():
        wrong.append(("it has `links`, and no state in `## States` means `done`", "add the state in which a thing is done. Without one, whatever waits for a thing waits for good"))
    return found


def _states(table: object, types: Collection[str], things: Mapping[str, tuple[Thing, ...]], wrong: Wrong) -> dict[tuple[str, str], str]:
    """What each state means to whoever waits. Each was seen once at least, in a saved answer, so that its name is the program's."""
    out: dict[tuple[str, str], str] = {}
    seen = {(t.type, t.state) for there in things.values() for t in there}
    for row in _rows(table, "States", ("of", "state", "means"), wrong):
        at = row["of"], row["state"]
        if at[0] not in types:
            wrong.append((f"the States table has a state of `{at[0]}`, and no ability is of that", "write one of the types an `of` names"))
        elif row["means"] not in MEANS:
            wrong.append((f"the States table says `{at[1]}` means `{row['means']}`", f"write {' or '.join(MEANS)}. A state in which a thing is still going needs no row"))
        elif at not in seen:
            wrong.append((f"no saved {at[0]} is `{at[1]}`, which the States table names", "save one, and give its row in `## Saved` that `state`, so that a try can tell whether the program says it"))
        else:
            out[at] = row["means"]
    return out


def _abilities(table: object, folder: Path, wrong: Wrong) -> tuple[dict[str, Ability], dict[str, str]]:
    """The abilities with a program, and why there is none for each row that names no program."""
    out: dict[str, Ability] = {}
    cannot: dict[str, str] = {}
    for row in _rows(table, "Abilities", ("ability", "of", "runs"), wrong):
        name, of = row["ability"], tuple(t.strip() for t in row["of"].split(",") if t.strip())
        if name not in ABILITIES:
            wrong.append((f"`{name}` is no ability", f"use {', '.join(ABILITIES[:-1])} or {ABILITIES[-1]}"))
        elif name in out or name in cannot:
            wrong.append((f"`{name}` has two rows", "keep one, and list its types in `of` with commas between them"))
        if not of:
            wrong.append((f"`{name}` does not say what it is of", "name the types of things it is about in `of`, such as ticket"))
        if not row["runs"]:
            cannot[name] = row.get("note", "")
            if not cannot[name]:
                wrong.append((f"`{name}` has no `runs`, and does not say why", "name its program, or say in `note` why the system cannot"))
            continue
        out.setdefault(name, Ability(of, _command(row["runs"], name, folder, wrong)))
    if "changes" in out and "list" not in out:
        wrong.append(("it has `changes` and no `list`", "add `list`, whose answer holds the first bookmark"))
    if act := next((a for a in ACTS if a in out and not {"list", "get"} <= out.keys()), None):
        wrong.append((f"it has `{act}` and not both `list` and `get`", "add them. `get` says how an agent is, and `list` finds one whose start gave no answer"))
    return out, cannot


def _command(runs: str, ability: str, folder: Path, wrong: Wrong) -> tuple[str, ...]:
    """The words of a command. One of them is a file in the adapter's folder, and none a file outside it, so that the hash
    of the folder holds all that runs."""
    try:
        words = tuple(shlex.split(runs))
    except ValueError as e:
        wrong.append((f"`runs` of `{ability}` is no command: {e}", "close each quote in it"))
        return ()
    files = [w for w in words if (folder / w).is_file()]
    away = [w for w in files if not (folder / w).resolve().is_relative_to(folder.resolve()) and w != words[0]]  # the first may be what reads the program, such as /usr/bin/python3
    if away or not any((folder / w).resolve().is_relative_to(folder.resolve()) for w in files):
        what = f"`{away[0]}`, which is outside" if away else "no file that is in"
        wrong.append((f"`runs` of `{ability}` names {what} {folder.name}/, the folder beside it", f"put the program in {folder.name}/ and name it from there, as in `python3 {folder.name}.py`"))
    return words


def _saved(table: object, types: Collection[str], wrong: Wrong) -> tuple[dict[str, tuple[Thing, ...]], dict[str, str]]:
    """What is there in each moment, and the note of each moment that has a row with no thing in it."""
    things: dict[str, tuple[Thing, ...]] = dict.fromkeys(MOMENTS, ())
    notes: dict[str, str] = {}
    for row in _rows(table, "Saved", ("moment", "id", "of", "text"), wrong):
        moment, id = row["moment"], row["id"]
        if moment not in MOMENTS:
            wrong.append((f"the Saved table names the moment `{moment}`", f"use {', '.join(MOMENTS[:-1])} or {MOMENTS[-1]}"))
        elif not id:
            notes[moment] = row.get("note", "")
        elif moment == "empty":
            wrong.append((f"the Saved table puts `{id}` in `empty`, when nothing is there", "take the row out"))
        elif row["of"] not in types:
            wrong.append((f"the Saved table says `{id}` is a `{row['of']}`, and no ability is of that", "write one of the types an `of` names"))
        else:
            acts = {act: row.get(act) or None for act in ("send", "stop")}
            for act, said in acts.items():
                if said and said not in RECEIPTS:
                    wrong.append((f"the Saved table says `{act}` to `{id}` is `{said}`", f"write {', '.join(RECEIPTS[:-1])} or {RECEIPTS[-1]}"))
            things[moment] += (Thing(id, row["of"], row["text"], row.get("state") or None, **acts),)
    return things, notes


def _rows(table: object, name: str, columns: tuple[str, ...], wrong: Wrong) -> list[dict[str, str]]:
    """The rows of one of its tables. None of them when it lacks a column."""
    rows = table if isinstance(table, list) else []
    lacks = next((c for c in columns if rows and c not in rows[0]), None)
    if lacks:
        wrong.append((f"the {name} table has no column `{lacks}`", f"give it the columns {', '.join(columns)}"))
    return [] if lacks else rows


def problems(inst: Instance, target: bool) -> Wrong:
    """What keeps a file of type `adapter` from reaching anything. `target` says that the manifest writes the workflow
    library for it."""
    has, works = inst.fields.get("capabilities") is not None, bool(inst.fields.get("abilities"))
    wrong = read(inst)[1]
    if not has and not works:
        wrong.append(("it has neither `## Capabilities` nor `## Abilities`, so it reaches nothing", "give a harness its Capabilities, or any other system its Abilities"))
    elif has and not inst.fields.get("harness"):
        wrong.append(("it has `## Capabilities` and names no harness", "write its name in `harness`"))
    elif target and not has:
        wrong.append(("the manifest's `targets` names it, and it has no `## Capabilities`", "take it out of `targets`, which is for harnesses"))
    return wrong


def typed(kinds: Mapping[str, Kind], instances: Iterable[Instance]) -> list[System]:
    """Each system a file of type `adapter` describes with a program to reach it, whether the manifest names it or not."""
    return [s for i in instances if i.fields.get("abilities") and (k := kinds.get(i.kind)) and k.is_a(KIND) and (s := read(i)[0]).abilities]


def named(manifest: Manifest, system: System) -> bool:
    """Whether the manifest names it, in a Collections row that holds its whole path. Only such an adapter runs, so a file
    that is new in a folder runs nothing before a person names it."""
    return any(c.glob == system.path for c in manifest.collections)


def hashes(root: Path, system: System) -> dict[str, str]:
    """A hash for each file the system's answers come from, by its path beside the typed file: that file, its programs and
    its saved answers. A file that git ignores is none of them, since a clone would not hold it."""
    try:
        names = [root / n for n in git.words(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", str(system.folder))]
    except git.GitError:
        names = list(system.folder.rglob("*"))
    files = {f.relative_to(system.file.parent).as_posix(): f for f in (system.file, *sorted(names)) if f.is_file() and "__pycache__" not in f.parts}
    held = {rel: f.read_bytes() for rel, f in files.items()}
    if (stamp := provenance.peek(system.file)) and stamp.tier is provenance.Tier.DETACHED:  # taken over since, which changes its stamp and nothing that runs
        held[system.file.name] = provenance.stamp(system.file.read_text(encoding="utf-8"), replace(stamp, tier=provenance.Tier.MATERIALIZED), system.file).encode()
    return {rel: hashlib.sha256(data).hexdigest()[:12] for rel, data in provenance.plain(held).items()}


def _edited(root: Path, system: System) -> str:
    """A file of the system that differs from the last commit, so that a commit answers for the one it changes. Else its typed file."""
    try:
        return next(iter(git.words(root, "diff", "--name-only", "--relative", "-z", "HEAD", "--", str(system.file), str(system.folder))), system.path)
    except git.GitError:
        return system.path


def untried(root: Path, manifest: Manifest, systems: Iterable[System], runs: Mapping[str, Mapping[str, object]], failing: Collection[str] = ()) -> tuple[list[Violation], list[Behind]]:
    """`adapter-untried` for each system that never ran here, and each whose last passing run, in `runs` by path, is behind
    its present text. One whose file is in `failing` has other faults to mend first. One that Substrate wrote ran there, so
    it is let be until an edit."""
    out, late = [], []
    for s in systems:
        if s.path in failing:
            continue
        if named(manifest, s) and provenance.as_written(s.file):  # one that Substrate ships, which it tried before
            continue
        if not named(manifest, s):
            out.append(Violation(s.path, "adapter-untried", "the manifest has no row of its own for it, so it never runs", f"add the row `| {s.path} | {KIND} |` at the top of `## Collections`"))
            continue
        again = f"run `python3 .substrate/substrate try {s.name}`, and commit what it writes with the adapter"
        then, now = (runs.get(s.path) or {}).get("files"), hashes(root, s)
        if then is None and provenance.ours(s.file):
            late.append(Behind(s.path, TRIED, tuple((Path(s.path).parent / rel).as_posix() for rel in now), ("it was changed here since Substrate tried it",), again, "adapter-untried", _edited(root, s)))
        elif then is None:
            out.append(Violation(s.path, "adapter-untried", "nobody has tried it", again))
        elif then != now:
            moved = [rel for rel in {**now, **then} if then.get(rel) != now.get(rel)]
            paths = tuple((Path(s.path).parent / rel).as_posix() for rel in moved)
            more = (f"{len(moved) - 1} more file{'s' * (len(moved) > 2)} changed too",) * (len(moved) > 1)
            late.append(Behind(s.path, TRIED, paths, more, again, "adapter-untried", paths[0]))  # a commit answers for the file it changes
    return out, late
