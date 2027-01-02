"""Check instances against their kinds. A kind lists the rule ids it enforces; RULES maps each id to its rule: what it holds, why, and its check."""
from __future__ import annotations

import datetime
import os
import re
import urllib.parse
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from . import harness, parse, steps, systems
from .adapter import Answer, Item, Said
from .model import ANY_KIND, BUILTIN, RESERVED, Field, FieldType, Format, Instance, Kind, Link, Note, Role, Rooted, Rule, Source, Violation, reference

if TYPE_CHECKING:
    from .heard import Outside  # heard reads this module


def key(ident: str) -> str:
    """How a link matches an id: case folded, each run of whitespace a hyphen ("Opening a PR" -> opening-a-pr)."""
    return re.sub(r"\s+", "-", ident.strip()).casefold()


WIKILINK = re.compile(r"\[\[([^\]|#]*)(?:[#|][^\]]*)?\]\]")
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\((?:<([^>]+)>|([^)#]+?))\s*(?:#[^)]*)?\)")
# A file's address on GitHub, `https://github.com/<owner>/<repo>/blob/<ref>/<path>`, which a PR body
# posted to the forge needs, since GitHub resolves no relative link there (D152). The path after the
# ref is the path from the root. The ref is one segment, such as `main`. An address in another repository leads to no file
# here, which heard.Heard.meant says, since it knows what this one is called.
GITHUB_FILE = re.compile(r"https://github\.com/([^/]+/[^/]+)/(?:blob|tree|raw)/[^/]+/(.+)")


def wikilink(ident: str) -> str | None:
    """The path a `[[folder/name]]`, `[[name|alias]]` or `[[name#heading]]` link names, or None (D134)."""
    m = WIKILINK.fullmatch(ident.strip())
    return m[1].strip().removesuffix(".md") if m and m[1].strip() else None


def link_path(ident: str, source: str | None = None) -> str | None:
    """The path from the root that a link names: a wikilink's path, or a markdown link's, which is
    relative to the file `source` that holds it, as the document plugin writes a `link` field, or
    the path in a GitHub file URL. None for an id, another URL, or a markdown link that leaves the root."""
    path = wikilink(ident)
    if path is not None:
        return path
    m = MARKDOWN_LINK.fullmatch(ident.strip())
    target = urllib.parse.unquote((m[1] or m[2]).strip()) if m else ""
    if (url := GITHUB_FILE.fullmatch(target)) is not None:
        return url[2].strip("/").removesuffix(".md")
    if not target or "://" in target:
        return None
    joined = os.path.normpath(os.path.join(os.path.dirname(source or ""), target))
    return None if joined.startswith("..") else joined.replace(os.sep, "/").removesuffix(".md")


def path_key(path: str) -> str:
    """How a wikilink matches a file: its path from the root without `.md`, case folded."""
    return path.removesuffix(".md").casefold()


ASKED = r"(?:([A-Z]{2,})[-_. ]?)?0*([0-9]+)"  # a number as a link gives it, alone or after the word its people use: `7`, `ADR-0007`
BARE = ASKED.replace("([", "(?:[")
NUMBERS = re.compile(rf"{BARE}(?:\s*,\s*{BARE})*")
NUMBER = re.compile(r"(?:([A-Za-z]+)[-_. ]?)?0*([0-9]+)(?![0-9A-Za-z])")


@dataclass(frozen=True)
class Number:
    """A number without its leading zeros, and the word before it in lower case, empty when there is none."""

    word: str
    digits: str

    @classmethod
    def read(cls, m: re.Match[str] | None) -> Number | None:
        return m and cls((m[1] or "").casefold(), m[2])

    def names(self, file: Number) -> bool:
        """Whether a link that gives this number names the file that carries that one. Two words must be the same."""
        return self.digits == file.digits and (not self.word or file.word in ("", self.word))


def number(ident: str) -> Number | None:
    """The number a file's id starts with, alone or after one word: 7 for `paper-7`, 12 for
    `0012-tides`. None for any other id (D215)."""
    return Number.read(NUMBER.match(ident))


def asked(link: str) -> Number | None:
    """The number a link gives in place of a name: `7`, or `PAPER-7` with the word in capitals. None for any other link."""
    return Number.read(re.fullmatch(ASKED, link.strip()))


def link_items(value: object, many: bool = True) -> list[str]:
    """Each link a field's value holds, as text: the one, each of a list, or with `many` each number
    of `7, ADR-12`, as a person writes several in one line (D215)."""
    if isinstance(value, list):
        return [x for v in value for x in link_items(v, False)]
    if isinstance(value, int) and not isinstance(value, bool):
        return [str(value)]
    if not isinstance(value, str):
        return []
    return re.split(r"\s*,\s*", value.strip()) if many and NUMBERS.fullmatch(value.strip()) else [value]


@dataclass(frozen=True)
class Context:
    kinds: dict[str, Kind]
    index: dict[str, dict[str, Instance]]  # kind name -> key(instance id) -> instance
    discriminator: str
    before: Mapping[str, Answer[Item]] = field(default_factory=dict)  # path -> the file before the change
    since: str = "HEAD"  # the commit that is, as the user named it
    targets: frozenset[str] = frozenset()  # the paths of the adapters the manifest renders for
    paths: dict[str, Instance] = field(default_factory=dict)  # path_key(instance path) -> instance, for wikilinks
    numbers: dict[str, list[tuple[Number, Instance]]] = field(default_factory=dict)  # the digits of number(instance id) -> the instances that carry them
    elsewhere: Callable[[str, str], Outside | None] | None = None  # for a type and a link to one: the thing in another system (heard.Heard.meant)
    one: bool = False  # the change is one commit, or is about to be
    look: steps.Look = steps.unheard  # what was last heard of a link (heard.Heard.look)

    @classmethod
    def of(cls, kinds: dict[str, Kind], instances: Iterable[Instance], discriminator: str, before: Mapping[str, Answer[Item]] | None = None, since: str = "HEAD", targets: Iterable[str] = (), elsewhere: Callable[[str, str], Outside | None] | None = None, one: bool = False, look: steps.Look = steps.unheard) -> Context:
        index: dict[str, dict[str, Instance]] = {}
        paths: dict[str, Instance] = {}
        numbers: dict[str, list[tuple[Number, Instance]]] = {}
        for inst in instances:
            index.setdefault(inst.kind, {}).setdefault(key(inst.id), inst)
            paths.setdefault(path_key(inst.path), inst)
            if (n := number(inst.id)) is not None:
                numbers.setdefault(n.digits, []).append((n, inst))
        return cls(kinds, index, discriminator, before or {}, since, frozenset(targets), paths, numbers, elsewhere, one, look)

    def was(self, path: str) -> Answer[Item]:
        """What a file said before the change. Not known when git holds no commit, or nobody asked."""
        return self.before.get(path) or Answer(Said.NOT_KNOWN, why="nobody asked")

    def at(self, path: str) -> Instance | None:
        """The file a wikilink's path names, or its folder's index."""
        return self.paths.get(path_key(path)) or self.paths.get(path_key(f"{path}/index"))

    def resolve(self, target: str, ident: str, source: str | None = None) -> Instance | None:
        """The instance named `ident` whose kind is `target` or extends it. `source` is the path of
        the file that holds the link, which a markdown link is relative to. A number names the one
        file of the kind that carries it: `7` is `paper-7`, and `ADR-7` is `0007-tides` (D234). Two that
        carry it, or a link that says no kind, name none (D215).

        An instance of a kind that failed to load matches any target: its kind's own violation
        already fails the run, and a cascade of unresolved links would only hide it. A link that a file's
        own path gives (Rooted) names the file there and no other of its name.
        """
        if it := self.elsewhere(target, ident) if self.elsewhere and "://" in ident else None:
            inst = None if it.away else self.paths.get(path_key(it.path))
            return inst if inst and self.kinds[inst.kind].is_a(target) else None
        path = ident if isinstance(ident, Rooted) else link_path(ident, source)
        if path is not None:  # the file at that path, or its folder's index, then by name as any link (D134)
            inst = self.at(path)
            if inst is not None:
                kind = self.kinds.get(inst.kind)
                return inst if kind is None or kind.is_a(target) else None
            if isinstance(ident, Rooted):
                return None
            ident = path.rsplit("/", 1)[-1]
        k = key(ident)
        for kind_name, by_key in self.index.items():
            kind = self.kinds.get(kind_name)
            if k in by_key and (kind is None or kind.is_a(target)):
                return by_key[k]
        n = asked(ident)
        if target != ANY_KIND and n is not None:
            found = [i for own, i in self.numbers.get(n.digits, ()) if n.names(own) and ((kind := self.kinds.get(i.kind)) is None or kind.is_a(target))]
            return found[0] if len(found) == 1 else None
        return None


def _is_date(v: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        datetime.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def _strs(v: object, f: Field | None = None) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


TYPE_CHECKS: dict[FieldType, Callable[[object, Field], bool]] = {
    FieldType.STRING: lambda v, f: isinstance(v, (str, int)) and not isinstance(v, bool),  # `requires: 1193` is text to whoever wrote it
    FieldType.ENUM: lambda v, f: isinstance(v, str) and v in f.values,
    FieldType.DATE: lambda v, f: type(v) is datetime.date or (isinstance(v, str) and _is_date(v)),
    FieldType.NUMBER: lambda v, f: isinstance(v, int) and not isinstance(v, bool),
    FieldType.BOOL: lambda v, f: isinstance(v, bool),
    FieldType.LINK: lambda v, f: isinstance(v, (str, int)) and not isinstance(v, bool),
    FieldType.LINKS: lambda v, f: isinstance(v, list) and len(link_items(v)) == len(v) or isinstance(v, int) and not isinstance(v, bool) or isinstance(v, str) and NUMBERS.fullmatch(v.strip()) is not None,
    FieldType.LIST: lambda v, f: isinstance(v, list) and all(isinstance(x, (str, int, datetime.date)) and not isinstance(x, bool) for x in v),
    FieldType.MAPPING: lambda v, f: isinstance(v, dict) or isinstance(v, list) and all(isinstance(x, dict) for x in v),
    FieldType.RECORD: lambda v, f: isinstance(v, list) and all(isinstance(x, dict) for x in v),
}


# How a tsv cell, which is always text, reads as each type a column may hold.
CELL_CHECKS: dict[FieldType, Callable[[str, Field], bool]] = {
    FieldType.STRING: lambda v, f: True,
    FieldType.ENUM: lambda v, f: v in f.values,
    FieldType.DATE: lambda v, f: _is_date(v),
    FieldType.NUMBER: lambda v, f: re.fullmatch(r"-?(?:0|[1-9][0-9]*)", v) is not None,
    FieldType.BOOL: lambda v, f: v in ("true", "false"),
}


def _cells(inst: Instance, kind: Kind) -> Iterator[tuple[int, Field, str]]:
    """Each cell of a tsv file, with its line and its column's field."""
    for row in inst.rows:
        for f in kind.fields:
            yield row.line, f, row.cells.get(f.name, "")


def _empty(v: object) -> bool:
    return v is None or v == "" or v == []


def _effective(inst: Instance, name: str, kind: Kind, ctx: Context, seen: frozenset[str] = frozenset()) -> object:
    """A field's value, read through an overlay's `extends` link when the overlay lacks it."""
    value = inst.fields.get(name)
    if not _empty(value) or kind.role is not Role.OVERLAY or inst.path in seen:
        return value
    base_id, extends = inst.fields.get("extends"), kind.field("extends")
    base = ctx.resolve(extends.target, base_id) if extends and isinstance(base_id, str) else None
    base_kind = base and ctx.kinds.get(base.kind)
    if base is None or base_kind is None:
        return value
    return _effective(base, name, base_kind, ctx, seen | {inst.path})


def _where(f: Field) -> str:
    if f.source is Source.FRONTMATTER:
        return f"frontmatter key `{f.name}`"
    if f.source is Source.BODY:
        return f"a body line matching `{f.pattern}`"
    if f.source is Source.PATH:
        return f"a path that `{f.pattern}` reads"
    return f"a table under `## {f.pattern}`"


def field_required(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    if kind.format is Format.TSV:
        for line, f, cell in _cells(inst, kind):
            if f.required and not cell:
                yield Violation(inst.path, "field-required", f"line {line}: {kind.name} requires `{f.name}`", f"fill the `{f.name}` cell")
        return
    for f in kind.fields:
        if f.required and _empty(_effective(inst, f.name, kind, ctx)):
            bare = f.source is Source.TABLE and inst.fields.get(f.name) == []  # the table is there, with no row
            yield Violation(inst.path, "field-required", f"{kind.name} requires `{f.name}`", f"add a row to the table under `## {f.pattern}`" if bare else f"add {_where(f)}")


# Each reserved field's type, as a link is read before lint resolves it: a link is text, and
# `links` takes one link or a list.
RESERVED_CHECKS: dict[str, tuple[Callable[[object], bool], str]] = {
    "bool": (lambda v: isinstance(v, bool), "a bool"),
    "link": (lambda v: isinstance(v, str), "a link"),
    "links": (lambda v: isinstance(v, str) or _strs(v), "a link or a list of links"),
    "string": (lambda v: isinstance(v, str), "text in quotes"),
}


def _shown(got: object) -> str:
    return f"the date {got}" if isinstance(got, datetime.date) else f"{got!r:.60}"


def field_type(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    if kind.format is Format.TSV:
        yield from _cell_type(inst, kind)
        return
    for f in kind.fields:
        fits = _strs if f.type is FieldType.LIST and kind.name in BUILTIN else TYPE_CHECKS[f.type]  # a kind's or a manifest's list is read as text
        if f.name in inst.fields and not fits(inst.fields[f.name], f):
            want = f"one of {', '.join(f.values)}" if f.values else f"a {f.type.value}"
            got = inst.fields[f.name]
            yield Violation(inst.path, "field-type", f"`{f.name}` is {_shown(got)}, not {want}", f"make `{f.name}` {want}" + (", in quotes" if isinstance(got, datetime.date) else ""))
    for name, type_ in RESERVED.items():
        ok, want = RESERVED_CHECKS[type_]
        if name in inst.frontmatter and kind.field(name) is None and not ok(inst.frontmatter[name]):
            yield Violation(inst.path, "field-type", f"`{name}` is {_shown(inst.frontmatter[name])}, not {want}", f"make `{name}` {want}, or remove it")


def _cell_type(inst: Instance, kind: Kind) -> Iterator[Violation]:
    """Each filled cell holds its column's type, and matches its column's `pattern` when one is given."""
    for line, f, cell in _cells(inst, kind):
        if not cell:
            continue
        if not CELL_CHECKS[f.type](cell, f):
            want = f"one of {', '.join(f.values)}" if f.values else f"a {f.type.value}"
            yield Violation(inst.path, "field-type", f"line {line}: `{f.name}` is {cell!r:.60}, not {want}", f"make the `{f.name}` cell {want}")
        elif f.pattern and re.fullmatch(f.pattern, cell) is None:
            yield Violation(inst.path, "field-type", f"line {line}: `{f.name}` is {cell!r:.60}, which does not match `{f.pattern}`", f"write the `{f.name}` cell to match `{f.pattern}`")


def field_unknown(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    known = {f.name for f in kind.fields if f.source is Source.FRONTMATTER} | {ctx.discriminator} | set(RESERVED)
    for key in inst.frontmatter:
        if key not in known:
            yield Violation(inst.path, "field-unknown", f"{kind.name} declares no field `{key}`", f"remove `{key}` or declare it in the {kind.name} kind")


def section_required(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A required section is under its heading, or, for a facet, in its file beside the instance."""
    for s in kind.sections:
        if not s.required or s.heading in inst.sections:
            continue
        if not s.file:
            yield Violation(inst.path, "section-required", f"{kind.name} requires the section `{s.heading}`", f"add `## {s.heading}`")
        elif not (inst.file.parent / s.file).is_file():
            yield Violation(inst.path, "section-required", f"{kind.name} requires the section `{s.heading}`, here or in `{s.file}`", f"add `## {s.heading}`, or write `{s.file}` beside the file")


def section_order(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """The sections the kind lists come in the order it lists them. A heading it does not list is
    sections-closed's to judge, so it is skipped here. One violation per file: the first heading
    that follows one the kind lists after it."""
    rank = {s.heading: n for n, s in enumerate(kind.sections)}
    latest: str | None = None
    for heading in (h for h in inst.sections if h in rank):
        if latest is not None and rank[heading] < rank[latest]:
            yield Violation(inst.path, "section-order", f"`## {heading}` comes after `## {latest}`, and {kind.name} lists it before", f"move `## {heading}` above `## {latest}`")
            return
        if latest is None or rank[heading] > rank[latest]:
            latest = heading


def sections_closed(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """Every H2 is a section the kind lists, spelled as it lists it.

    A heading is matched exactly, as section-required matches one. A heading that differs from a
    listed one only in case, such as "Blast Radius" for "Blast radius", is not that section: the
    hint names the listed spelling, since the kind settles one spelling and a reader goes by it.
    """
    listed = [s.heading for s in kind.sections]
    by_case = {h.casefold(): h for h in listed}
    for heading in inst.sections:
        if heading in listed:
            continue
        same = by_case.get(heading.casefold())
        if same is not None:
            yield Violation(inst.path, "sections-closed", f"{kind.name} lists no section `{heading}`; it lists `{same}`", f"rename the heading `## {same}`")
        else:
            where = f"move its text under one of {', '.join(listed)}, or remove the heading" if listed else "remove the heading"
            yield Violation(inst.path, "sections-closed", f"{kind.name} lists no section `{heading}`", where)


def lines_max(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """The body runs no more lines than the kind's `lines-max`, fenced code included."""
    if kind.lines_max is not None and inst.lines > kind.lines_max:
        yield Violation(inst.path, "lines-max", f"the body runs {inst.lines} lines, past {kind.name}'s {kind.lines_max}", f"cut the body to {kind.lines_max} lines, or move the long part to a file or a comment it links to")


def _labels(prose: str, word: str) -> bool:
    """Whether a line of the plan opens with this word as its label, as an open question `Q1` does. A
    PR may wait for one of those too."""
    return re.search(rf"^[ \t]*(?:[-*+|#]+[ \t]*|\d+\.[ \t]+)?(?:\[[ xX]\][ \t]*)?\**{re.escape(word)}\b(?!-)", prose, re.M) is not None


def depends_on(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """Each `## PR <id>` section has an id of its own and says what it waits for, each PR it waits for
    has a section, and no PR waits for itself, directly or through others. One violation for each
    fault, and one for the first loop."""
    starts = list(steps.STEP.finditer(inst.prose))
    ends = [h.start() for h in re.finditer(r"^## ", inst.prose, re.M)] + [len(inst.prose)]
    known = {m[1] for m in starts}
    waits: dict[str, list[str]] = {}
    for m in starts:
        lines = [line for line in steps.WAITS.findall(inst.prose[m.end():next(e for e in ends if e > m.start())]) if line.strip()]
        if m[1] in waits:
            yield Violation(inst.path, "depends-on", f"two sections are `## PR {m[1]}`", "give each PR an id of its own")
        if not lines:
            yield Violation(inst.path, "depends-on", f"PR {m[1]} does not say what it waits for", "add `- [ ] Depends on: <the PR ids it waits for, a link to what it waits for elsewhere, or trunk>`")
        waits.setdefault(m[1], []).extend(i for line in lines for i in steps.waits(line, known))
    for step, ids in waits.items():
        for i in ids:
            if i not in waits and not _labels(inst.prose, i):
                yield Violation(inst.path, "depends-on", f"PR {step} waits for `{i}`, and the plan has no `## PR {i}` section", f"name one of {', '.join(waits)}, or trunk")
    done: set[str] = set()
    for step in waits:
        path, stack = [], [(step, False)]
        while stack:
            at, left = stack.pop()
            if left:
                path.pop()
                done.add(at)
            elif at in path:
                loop = path[path.index(at):] + [at]
                yield Violation(inst.path, "depends-on", f"PRs wait for each other: {' waits for '.join(loop)}", "drop one of these from its `Depends on:` line, since none of them can start")
                return
            elif at not in done:
                path.append(at)
                stack += [(at, True), *((i, False) for i in waits[at] if i in waits)]


PROVEN = re.compile(r"\]\([^)\s]+\)")
DROPPED = re.compile(r"dropped: \".*\w.*\"")


def parts(prose: str) -> dict[str, dict[str, str]]:
    return {r["#"]: r for r in parse.Document(None, prose, (), 1).table("Parts") or [] if r.get("#")}


def goal_delivered(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """No part goes missing, each needs only what can be there, and none needs itself. A goal marked
    delivered links the proof of every part its owner did not drop."""
    def bad(message: str, hint: str) -> Violation:
        return Violation(inst.path, "goal-delivered", message, hint)

    now, was = parts(inst.prose), ctx.was(inst.path).text
    for n, r in (parts(was) if was else {}).items():
        if n not in now:
            yield bad(f"part {n}, \"{r.get('part')}\", is gone since {ctx.since}", "put its row back. When the owner dropped it, write `dropped: \"<their words>\"` in its `Proof`")
    needs = {n: re.findall(r"(?:^|,)\s*#?(\d+)(?=\s*(?:,|$))", re.sub(r"answer:.*", "", r.get("needs", ""))) for n, r in now.items()}
    for n, first in needs.items():
        for m in first:
            if m not in now:
                yield bad(f"part {n} needs {m}, and no part has that number", "name a part of the table")
    left = dict(needs)
    while free := [n for n, first in left.items() if not any(m in left for m in first)]:
        for n in free:
            del left[n]
    if left:
        yield bad(f"parts need each other: {', '.join(left)}", "drop one of these needs, since none of them can start")
    if inst.fields.get("status") == "delivered":
        for n, r in now.items():
            if not PROVEN.search(r.get("proof", "")) and not DROPPED.search(r.get("proof", "")):
                yield bad(f"part {n}, \"{r.get('part')}\", has no proof that it reached {r.get('lands at') or 'anywhere'}", "link it where it landed in `Proof`, or set the goal back to `open`")


def served(inst: Instance, ctx: Context) -> Instance | None:
    """The goal a file serves."""
    link = inst.fields.get("goal")
    return ctx.resolve("goal", link, inst.path) if isinstance(link, str) else None


def unproven(inst: Instance, ctx: Context) -> tuple[str, dict[str, bool]]:
    """The goal a file serves, and each part of it with no proof yet, with whether the file names it."""
    goal = served(inst, ctx)
    if goal is None:
        return "", {}
    said = set(re.findall(r"#(\d+)\b", inst.prose))
    return goal.path, {n: n in said for n, r in parts(goal.prose).items() if not PROVEN.search(r.get("proof", "")) and not DROPPED.search(r.get("proof", ""))}


def goal_covered(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A draft plan names each part of its goal that is still open, so that none is left out unsaid, and says that it
    delivers only parts that are there."""
    life = kind.lifecycle
    if life is None or inst.fields.get(life.field) not in life.starts:
        return
    if "goal" not in inst.fields and (said := re.search(r"^Goal: *([^<\s].*)$", inst.prose, re.M)):
        yield Violation(inst.path, "goal-covered", f"the `Goal:` line holds no link, so no goal gets the plan's proof: {said[1]}", "write it as a link, such as `Goal: [dark theme](../goals/dark-theme.md)`")
    goal, left = unproven(inst, ctx)
    there = parts(served(inst, ctx).prose) if goal else {}
    for s in steps.read(inst.prose) if goal else ():
        if strange := [f"#{n}" for n in s.delivers if n not in there]:
            yield Violation(inst.path, "goal-covered", f"PR {s.id} delivers {', '.join(strange)}, and {goal} has no such part", "name the part by its number in the goal's table")
    silent = [n for n, said in left.items() if not said]
    if silent:
        yield Violation(inst.path, "goal-covered", f"the plan says nothing of {', '.join('#' + n for n in silent)} of {goal}", "name each by its number: the PR that moves it, or what must be known before a PR can")


# What each table of a work model needs, and a row's evidence: a path, then a quote from that file.
WORK = {"actors": ("actor", "does"), "documents": ("document", "lives", "states", "type"), "steps": ("#", "actor", "reads", "does", "result", "moves", "starts"), "rules": ("when", "then", "held by")}
QUOTED = re.compile(r'([^"]+?):?\s*"(.*\S.*)"')


def listed(cell: str) -> list[str]:
    """The entries of a cell that holds a list."""
    return [entry.strip() for entry in cell.split(",") if entry.strip()]


def documents(cell: str) -> list[tuple[str, str]]:
    """Each document a step's cell names, with the state it gives, or an empty one: `invoice: draft, price list`."""
    return [(name.strip(), state.strip()) for name, _, state in (entry.partition(":") for entry in listed(cell))]


def _source_folder(home: Path, named: str) -> Path | None:
    """The folder `named` from `home`, or None when it names none."""
    try:
        folder = (home / named).resolve()
        return folder if folder.is_dir() else None
    except (OSError, RuntimeError, ValueError):  # as in _source_text
        return None


def _source_text(source: Path, path: str, model: Path) -> str | None:
    """The file's words, one space apart, or None when `path` names no file in the source other than the model."""
    try:
        file = (source / path).resolve()
        if file.is_file() and file.is_relative_to(source) and file != model.resolve():
            return " ".join(file.read_text(encoding="utf-8", errors="replace").split())
    except (OSError, RuntimeError, ValueError):  # a name too long, a symlink loop before Python 3.13, a NUL byte
        pass
    return None


def work_traced(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """Each row quotes its source word for word, and a step names only what the file defines."""
    def bad(message: str, hint: str) -> Violation:
        return Violation(inst.path, "work-traced", message, hint)

    tables = {name: inst.fields.get(name) or [] for name in WORK}
    lacking = [bad(f"`## {name.capitalize()}` lacks the column `{column}`", "add it, in the order the work-model kind shows") for name, rows in tables.items() for column in (*WORK[name], "evidence") if rows and column not in rows[0]]
    if lacking:
        yield from lacking
        return
    given, texts = str(inst.fields.get("source", ".")), {}
    source = _source_folder(inst.file.parent, given)
    if source is None:
        yield bad(f"`source` names `{given}`, which is no folder", "name the folder the evidence paths start from, relative to the model's own folder")
        return
    for name, rows in tables.items():
        for n, row in enumerate(rows, 1):
            where, m = f"step {row['#']}" if name == "steps" else f"{name} row {n}", QUOTED.fullmatch(row["evidence"])
            if m is None:
                yield bad(f"{where} has no evidence", 'write a path, then a quote from that file, such as `README.md "opens each invoice"`')
                continue
            if m[1] not in texts:
                texts[m[1]] = _source_text(source, m[1], inst.file)
            if texts[m[1]] is None:
                yield bad(f"{where} quotes `{m[1]}`, which is no file in the source", "name the file by its path from the source's folder")
            elif " ".join(m[2].split()) not in texts[m[1]]:
                yield bad(f"{where} quotes \"{m[2]}\", which is not in `{m[1]}`", "copy the words exactly, or drop the row when nothing states it")
    actors = {row["actor"] for row in tables["actors"]}
    states = {row["document"]: listed(row["states"]) for row in tables["documents"]}
    numbers = [row["#"] for row in tables["steps"]]
    for number in sorted({n for n in numbers if numbers.count(n) > 1}):
        yield bad(f"{numbers.count(number)} steps are numbered {number}", "give each a number of its own")
    for row in tables["steps"]:
        named = dict.fromkeys(documents(row["reads"]) + documents(row["moves"]))
        undefined = [f"the actor `{row['actor']}`"] if row["actor"] not in actors else []
        undefined += [f"the document `{d}`" for d in dict.fromkeys(d for d, _ in named) if d not in states]
        undefined += [f"the state `{state}` of `{d}`" for d, state in named if state and d in states and state not in states[d]]
        undefined += [f"step {n}" for n in listed(row["starts"]) if n not in numbers]
        for what in undefined:
            yield bad(f"step {row['#']} names {what}, which the file does not define", "add its row, or name one that is there")


def link_values(inst: Instance, kind: Kind) -> Iterator[tuple[Field, str]]:
    for f in kind.links:
        yield from ((f, v) for v in link_items(inst.fields.get(f.name), f.type is FieldType.LINKS))


def link_unresolved(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A link to a thing in another system fails only for what that system said, and not for what nobody has asked about."""
    for f, v in link_values(inst, kind):
        if ctx.resolve(f.target, v, inst.path) is None and (f.source is not Source.PATH or f.required):  # its path alone claims no file
            it = ctx.elsewhere(f.target, v) if ctx.elsewhere else None
            other = ctx.at(path) if (path := link_path(v, inst.path)) is not None else ctx.paths.get(path_key(it.path)) if it else None
            if it and (it.away or it.told.gone or not it.told.at):
                if it.told.gone and "://" not in v:  # `link-gone` tells of a link that is written out
                    yield Violation(inst.path, "link-unresolved", f"`{f.name}` names `{v}`, which is {it.says()}", f"name a {f.target} that is there in `{f.name}`, or run `python3 .substrate/substrate hear` if it is there now")
            elif other is not None:
                yield Violation(inst.path, "link-unresolved", f"`{f.name}` names `{v}`, which is a {other.kind}, not a {f.target}", f"link a {f.target} in `{f.name}`, or widen the field's target")
            elif f.target == ANY_KIND:
                yield Violation(inst.path, "link-unresolved", f"`{f.name}` names `{v}`, which is no file a kind binds", f"name an existing file in `{f.name}`")
            else:
                yield Violation(inst.path, "link-unresolved", f"`{f.name}` names `{v}`, which is no {f.target}", f"name an existing {f.target} in `{f.name}`")


# A relative path in the body. The look-behind skips the tail of an absolute path, a URL, or a path
# rooted at a variable or the home folder, such as `$ROOT/scripts/x` or `~/references/y`.
PATH = re.compile(r"(?<![\w.\-/$})~:@])[\w.\-]+(?:/[\w.\-]*)+")


def bundle_path_unresolved(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """Each path the prose names through an owned folder must resolve inside the bundle.

    Fenced code is not read: in the reference workflow library 0.15.51 and the document plugin, its one such path was
    an example, while all 26 prose paths were real references. A bare folder such as `scripts/`
    names no file, so it is no claim either. Both in the document plugin describe a folder.
    """
    owned = set(kind.bundle)
    root = os.path.normpath(inst.file.parent)
    for token in sorted({m.group().rstrip(".") for m in PATH.finditer(inst.prose)}):
        *folders, name = token.split("/")
        if not name or not owned & set(folders):
            continue
        target = os.path.normpath(os.path.join(root, token))
        if not target.startswith(root + os.sep):
            yield Violation(inst.path, "bundle-path-unresolved", f"`{token}` points outside the bundle", "copy the file into the bundle and name it relative to the bundle")
        elif not os.path.exists(target):
            yield Violation(inst.path, "bundle-path-unresolved", f"`{token}` is not in the bundle", f"add `{token}` beside {inst.file.name}, or fix the path")


def _state_before(text: str, kind: Kind) -> str | None:
    """The lifecycle state the file held before, or None when it held none the lifecycle knows."""
    try:
        value = parse.extract((kind.field(kind.lifecycle.field),), parse.parse_document(text)).get(kind.lifecycle.field)
    except parse.ParseError:
        return None
    return value if isinstance(value, str) and value in kind.field(kind.lifecycle.field).values else None


def status_transition(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A file's status changes along the lifecycle's moves, one in each commit.

    Two points further apart, such as the ends of a branch, may have a chain of moves between them, so
    with `--base` the rule refuses only what no chain explains. So does a commit that takes in a branch.
    A new file, or one that held no known state before, has nothing to compare.
    """
    life, text = kind.lifecycle, ctx.was(inst.path).text
    if life is None or text is None:
        return
    now, before = inst.fields.get(life.field), _state_before(text, kind)
    if before is None or now == before or now not in kind.field(life.field).values or now in (life.next(before) if ctx.one else life.reachable(before)):
        return
    onward, chain = life.next(before), life.path(before, now)
    hint = (f"set `{life.field}` to `{chain[0]}` first, and commit that" if chain
            else f"set `{life.field}` back to `{before}`" + (f", or move it to {' or '.join(f'`{s}`' for s in onward)}" if onward else f"; `{before}` is final"))
    why = f"a commit makes one move of the {kind.name} lifecycle" if chain else f"no move in the {kind.name} lifecycle leads there"
    yield Violation(inst.path, "status-transition", f"`{life.field}` changed from `{before}` to `{now}` since {ctx.since}, and {why}", hint)


APPROVAL = ("approved-by", "approved-on")


def approval_signed(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A file that leaves its lifecycle's start names who approved it, and when. One that had left the
    start before the change keeps passing, and without a version before there is nothing to compare."""
    life, was = kind.lifecycle, ctx.was(inst.path)
    if life is None or was.said is Said.NOT_KNOWN:
        return
    now, text = inst.fields.get(life.field), was.text
    before = _state_before(text, kind) if text is not None else None
    if now not in kind.field(life.field).values or now in life.starts or before is not None and before not in life.starts:
        return
    unset = [f"`{name}`" for name in APPROVAL if kind.field(name) and _empty(inst.fields.get(name))]
    if unset:
        yield Violation(inst.path, "approval-signed", f"`{life.field}` is `{now}`, and {' and '.join(unset)} {'is' if len(unset) == 1 else 'are'} not set", f"set {' and '.join(unset)} from the owner's go, or set `{life.field}` back to {' or '.join(f'`{s}`' for s in life.starts)}")


EVIDENCE = re.compile(r"^## Evidence[ \t]*\n(.*?)(?=^## |\Z)", re.M | re.S)


def evidence_linked(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A file that has left its lifecycle's start links at least one piece of evidence."""
    life = kind.lifecycle
    if life is None:
        return
    now = inst.fields.get(life.field)
    if now not in kind.field(life.field).values or now in life.starts:
        return
    section = EVIDENCE.search(inst.prose)
    if section is None or not PROVEN.search(section[1]):
        yield Violation(inst.path, "evidence-linked", f"`{life.field}` is `{now}`, and `## Evidence` links nothing", f"link what was seen under `## Evidence`, or set `{life.field}` back to {' or '.join(f'`{s}`' for s in life.starts)}")


def steps_kept(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """A plan keeps each step it had when its owner approved it, and ends only when each has landed or is
    dropped. What nobody here can tell, such as a pull request that no `hear` asked about, is refused by `plan done` and
    not here, since `check` asks nobody. A plan that had ended before the change keeps passing, and so does one new to the repository."""
    life, was = kind.lifecycle, ctx.was(inst.path)
    if life is None or was.said is Said.NOT_KNOWN:
        return
    now, text = inst.fields.get(life.field), was.text
    before, found = _state_before(text, kind) if text is not None else None, steps.read(inst.prose)
    if before is not None and before not in life.starts:
        have = {s.id for s in found}
        for s in steps.read(parse.parse_document(text).prose):
            if s.id not in have:
                yield Violation(inst.path, "steps-kept", f"PR {s.id}, \"{s.subject}\", is gone since {ctx.since}", "put its section back. When the owner dropped it, add `Dropped: \"<their words>\"` under its boxes")
    if now in kind.field(life.field).values and not life.next(now) and before not in (None, now):
        for s in found:
            if not s.settled:
                why = f"still has {', '.join(s.unchecked)} unchecked" if s.unchecked else "is still held" if "Held by" in s.marks else "has no box"
                yield Violation(inst.path, "steps-kept", f"`{life.field}` is `{now}`, and PR {s.id} {why}", f"finish PR {s.id}, or set `{life.field}` back")
            elif "Dropped" not in s.marks and (gone := steps.missing(s, inst.file.parent, ctx.look))[0]:
                yield Violation(inst.path, "steps-kept", f"`{life.field}` is `{now}`, and {gone[1]}", f"set `{life.field}` back, then end the plan with `{steps.ME} done {inst.path}`, which says what to do first")


def capability_unhandled(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """An adapter must render every step: have each capability a step needs, or give its skip line.

    A step needs a capability when its head names it (harness.CAPABILITIES). The playbooks are
    those the check reads beside the adapter: the host's, when the manifest names it a target.
    An adapter for a system that runs no agents has no capabilities, and no step needs it.
    """
    if "capabilities" not in inst.fields:
        return
    adapter = harness.Harness.of(inst.id, inst.fields)
    for name, by_key in ctx.index.items():
        playbook = ctx.kinds.get(name)
        for pb in by_key.values() if playbook and playbook.is_a("playbook") else ():
            for gap in adapter.gaps(pb.prose):
                yield Violation(
                    inst.path,
                    "capability-unhandled",
                    f"in `{pb.path}`, the step \"{gap.step.title}\" needs `{gap.capability}`, and {inst.id} {gap.problem}",
                    f"give `{gap.capability}` a row under `## Capabilities`: `yes`, or `no` with the skip line's reason",
                )


def _library_root(ctx: Context) -> Path | None:
    """The folder the check reads, from any instance's file and its path inside it."""
    for name, by_key in ctx.index.items():
        for i in by_key.values() if name not in (harness.KIND, "kind") else ():
            file = str(Path(i.file))
            if not i.path.startswith(("/", "..")) and file.endswith("/" + i.path):
                return Path(file[: -len(i.path)])
    return None


def name_unmatched(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """Each Names row of a target adapter must map text the render reads.

    The render maps a row's text outside fenced code, frontmatter included, in every instance or
    in the one file the row names, which may be a file that is no instance, such as the README, a
    guide page or a script. A row whose text no such file holds maps nothing: it was
    copied wrong, or the library changed under it, and the name it was written for reaches the
    harness unmapped. A row whose tier no render is written for maps nothing either. An adapter
    the manifest does not target renders nothing here, so its rows are not checked.
    """
    if inst.path not in ctx.targets:
        return
    files = {i.path: harness.mapped_text(i.file.read_text(encoding="utf-8")) for name, by_key in ctx.index.items() if name not in (harness.KIND, "kind") for i in by_key.values() if not i.system}
    root = _library_root(ctx)
    for row in harness.Harness.of(inst.id, inst.fields).names:
        if row.file and row.file not in files and root is not None and (root / row.file).is_file():
            text = (root / row.file).read_text(encoding="utf-8")
            files[row.file] = harness.mapped_text(text) if row.file.endswith(".md") else text
        shown = row.library if len(row.library) <= 60 else row.library[:57] + "..."
        if row.tier and row.tier not in harness.TIERS:
            yield Violation(inst.path, "name-unmatched", f"the Names row for \"{shown}\" names the tier `{row.tier}`, which no render is written for", f"set its `tier` to one of {', '.join(harness.TIERS)}, or leave it empty for both")
        elif not any(row.library in text for path, text in files.items() if not row.file or path == row.file):
            where = f"`{row.file}`" if row.file else "any file it renders"
            yield Violation(inst.path, "name-unmatched", f"the Names row for \"{shown}\" matches no text in {where}", "copy the row's text from the library as it reads now, or delete the row")


def adapter_abilities(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """An adapter says how a harness or another system is reached, in a form that can work (systems.py)."""
    for what, mend in systems.problems(inst, inst.path in ctx.targets):
        yield Violation(inst.path, "adapter-abilities", what, mend)


def adapter_name_taken(inst: Instance, kind: Kind, ctx: Context) -> Iterator[Violation]:
    """No two adapters answer to one name, and none takes the name of one that is built in."""
    name = key(inst.id)
    others = (by_key.get(name) for k, by_key in ctx.index.items() if k in ctx.kinds and ctx.kinds[k].is_a(systems.KIND))
    first = next((i for i in others if i and i.path != inst.path), None)
    if name in systems.TAKEN or first:
        owner = f"the adapter in {first.path}" if name not in systems.TAKEN else "an adapter that is built in"
        yield Violation(inst.path, "adapter-name-taken", f"`{inst.id}` is the name of {owner}", "give it another name, and rename its file and its folder to match")


def frontmatter_yaml(inst: Instance, kind: Kind, ctx: Context) -> Iterable[Violation]:
    """A value the checker read as text that YAML reads otherwise (D123, D124). For a kind whose
    files Claude Code reads as YAML, such as a skill, the value would load as something else, or not at all."""
    for line, reason in inst.loose:
        yield Violation(inst.path, "frontmatter-yaml", f"line {line}: {reason}", "quote the value, so YAML reads it as the text it is")


# The rules a type can list. Each says what it holds and why it is there.
RULES: dict[str, Rule] = {
    "field-required": Rule("A file fills in each field its type requires.", "Whoever reads the file next, a person or a program, would miss something it counts on.", field_required),
    "field-type": Rule("Each value is the sort its field asks for, such as a date or a word from a list.", "A value of another sort is read as something else, as when a hint in square brackets loads as a list.", field_type),
    "field-unknown": Rule("A file sets only fields its type names.", "Any other field is a typo or one the type should gain, and until then nothing reads it.", field_unknown),
    "section-required": Rule("A file has each section its type requires.", "Real resume notes left out what was checked, the traps and the next steps, and nothing noticed.", section_required),
    "section-order": Rule("The sections a type names come in the type's order.", "A reader finds the same thing in the same place in every file.", section_order),
    "sections-closed": Rule("A file has no section its type does not name.", "A reader goes by the headings, and 13 of 31 real pull requests had one outside the list.", sections_closed),
    "lines-max": Rule("A file's text stays within its type's number of lines.", "A pull request's text is meant to be read in a minute, and a real one ran to 66 lines.", lines_max),
    "depends-on": Rule("Each pull request of a plan waits only for others in the plan, and never in a circle.", "One that waits for itself, or for something that is not there, can never start.", depends_on),
    "goal-delivered": Rule("A goal keeps every part it had, and is delivered only when each part has proof or its owner dropped it.", "A part the owner asked for could drop out with nobody seeing it.", goal_delivered),
    "goal-covered": Rule("A draft plan names every part of its goal that is still open.", "A plan may leave a part for later, but the owner has to be told.", goal_covered),
    "work-traced": Rule("Each row of a work model quotes its source word for word and names only what the model lists.", "Anyone can then look a row up, so a guess does not pass for a fact.", work_traced),
    "link-unresolved": Rule("Each link field names a file that is there and is of the right type.", "When a file is renamed, moved or deleted, every file that names it would still pass.", link_unresolved),
    "bundle-path-unresolved": Rule("Each file a skill names in its own folders is there.", "A skill copied without its files sends the agent to nothing, as three real templates did.", bundle_path_unresolved),
    "status-transition": Rule("A file's state changes only along the moves its type allows.", "A state says that what comes before it happened, so a skipped one says something false.", status_transition),
    "approval-signed": Rule("A file that leaves its first state names who approved it and when.", "Work must not start on a plan nobody agreed to.", approval_signed),
    "evidence-linked": Rule("A claim that is called settled links what settled it.", "A claim is settled only when someone else can look at what was seen.", evidence_linked),
    "steps-kept": Rule("An approved plan keeps every step, and ends only when each has landed or is dropped.", "What the owner agreed to could vanish, or be called done too early.", steps_kept),
    "capability-unhandled": Rule("An adapter has what each step needs, or says that the step is skipped.", "An agent would reach a step that its harness cannot run.", capability_unhandled),
    "name-unmatched": Rule("Each name an adapter translates is in the library's text.", "A row that matches nothing leaves the library's own name in a text for a harness that does not know it.", name_unmatched),
    "adapter-abilities": Rule("An adapter says what its harness has, or which program does each thing its system can be asked.", "A file that says neither looks like an adapter and reaches nothing.", adapter_abilities),
    "adapter-name-taken": Rule("No two adapters have one name, and none has a built-in one's.", "A command that asks `files` would get another system's answer.", adapter_name_taken),
    "frontmatter-yaml": Rule("A value reads the same to `check` and to YAML.", "The harness reads these files as YAML, so the value would load as something else, or not at all.", frontmatter_yaml),
}

# The rules the loader and the binder report on their own, whatever a type lists.
STRUCTURAL = {
    "frontmatter-invalid": Rule("The lines at the top of a file can be read, with nothing to guess.", "A reader that guesses takes wrong values in silence, as one did in 7 files of the workflow library."),
    "table-invalid": Rule("Each table has one header, and as many cells in each row.", "A missing or extra cell moves every value after it under the wrong name."),
    "kind-unknown": Rule("A file that names its type names one the manifest has.", "With no such type, nothing would check the file."),
    "kind-mismatch": Rule("A file that names its type agrees with the one its folder gives it.", "It would be checked as the wrong type with no word about it, as 45 files in one real repository were."),
    "kind-invalid": Rule("A type's own file loads, and a rule checks each thing it asks for.", "A type that asks for something no rule checks would pass every file."),
    "manifest-invalid": Rule("The manifest loads, and its rows fit the types they name.", "Without it no file has a type, so nothing is checked."),
    "collection-unmatched": Rule("Each row of the manifest that gives files a type finds some.", "After a typo in its path, the files it meant go unchecked, and all seems well."),
}


def validate(instances: Iterable[Instance], ctx: Context) -> list[Violation]:
    out: list[Violation] = []
    for inst in instances:
        kind = ctx.kinds.get(inst.kind)
        for rule_id in kind.rules if kind else ():
            out.extend(RULES[rule_id].check(inst, kind, ctx))
    return out


def links(instances: Iterable[Instance], ctx: Context) -> list[Link]:
    """Every link that resolves, from instance to instance."""
    out = []
    for inst in instances:
        kind = ctx.kinds.get(inst.kind)
        for f, v in link_values(inst, kind) if kind else ():
            target = ctx.resolve(f.target, v, inst.path)
            if target is not None:
                out.append(Link(inst.path, f.name, target.path))
    return out


# The workflow library as a host holds it (materialize.LIBRARY_HOME, rendered for LIBRARY_TARGET).
LIBRARY_COPY = ".substrate/library/workflow.claude-code"


# Substrate's own repository holds no copy: its library is the render the plugin ships, which
# materialize copies to LIBRARY_COPY.
SHIPPED = "library/workflow.claude-code"
HOST_SKILLS = ".claude/skills"


def libraries(root: Path, pending: Collection[str] = ()) -> tuple[str, ...]:
    """The library folders a host holds, from its root: its copy, or in Substrate's own repository the
    render. `pending` holds host paths a run is about to write."""
    return tuple(p for p in (LIBRARY_COPY, SHIPPED) if (root / p).is_dir() or any(f.startswith(p + "/") for f in pending))


def find(root: Path, path: str, pending: Collection[str] = ()) -> str | None:
    """Where a path a kind names is, from the host's root: in the host, else in its library.
    A name with no `/`, such as `peer-review`, is a skill's: `.claude/skills/<name>/SKILL.md` in the
    host, else `skills/<name>/SKILL.md` in the library, as the document plugin names a skill (CFG-10)."""
    if not path:
        return None
    if "/" in path:
        places = [path, *(f"{lib}/{path}" for lib in libraries(root, pending))]
    else:
        places = [f"{HOST_SKILLS}/{path}/SKILL.md", *(f"{lib}/skills/{path}/SKILL.md" for lib in libraries(root, pending))]
    base = root.resolve()
    for rel in places:
        target = (base / rel).resolve()
        if target.is_relative_to(base) and (target.exists() or target.relative_to(base).as_posix() in pending):
            return target.relative_to(base).as_posix()
    return None


OPERATOR = "skills/workflow/worker.md"  # the operator's rules, in the workflow library


def hand_on(root: Path, rules: str) -> str:
    """The first line of an agent's prompt, which gives it the operator's rules. `rules` is their path, from find()."""
    return f"Read {root.resolve() / rules} before anything else."


def references(root: Path, definitions: Iterable[Instance]) -> tuple[list[Violation], list[Note]]:
    """`link-unresolved` on what a kind definition names by path or by skill name: each Hooks
    `skill` cell's and each Scoped `runs` cell's first token (D99, find). A host with no library copy gets a note instead, as a
    link to a kind the host lacks does (D5)."""
    held = libraries(root)
    library = held[0] if held else ""
    out: list[Violation] = []
    notes: list[Note] = []
    for inst in definitions:
        named = [(f"the hook on `{r.get('from', '')} -> {r.get('to', '')}`", r.get("skill", "")) for r in inst.fields.get("hooks") or ()]
        named += [(f"the Scoped row `{r.get('operation', '')}`", r.get("runs", "")) for r in inst.fields.get("scoped") or ()]
        for where, cell in named:
            path = reference(cell)
            if not path or find(root, path):
                continue
            if library and "/" not in path:
                out.append(Violation(inst.path, "link-unresolved", f"{where} names `{path}`, which is no skill in `{HOST_SKILLS}/` or in `{library}/skills/`", "name a skill the host or its library holds, or the file by its path, such as `skills/principle-prove-it-works/SKILL.md`"))
            elif library:
                out.append(Violation(inst.path, "link-unresolved", f"{where} names `{path}`, which is no file in the host or in `{library}/`", f"name the file by its path from the host's root or from `{library}/`, such as `skills/principle-prove-it-works/SKILL.md`"))
            else:
                notes.append(Note(inst.path, f"{where} names `{path}`, which is not in the host, and the host has no library copy to find it in"))
    return out, notes
