"""`python3 -m scripts.substrate.proposals propose|show|confirm ROOT [--draft ID]`

The map skill's three steps (skills/map/SKILL.md): map a host's markdown files into proposed
kinds, let the owner correct the draft, and write the kinds only once the owner says yes.

    propose   map the host (map_probe.py) and write the draft, `.substrate/proposals.json`
    show      read the draft back, work out what it binds, and print it as a table
    confirm   write the draft's kinds, if ID is the draft show last printed

The draft holds only what the owner decides: one row per glob, with a kind name, a one-line
description and, optionally, the required keys and sections, and what the owner corrected in a
field or in the moves of a status, in the shape of define's answers. Rows bind as the manifest's
Collections do: a file belongs to the first row whose glob matches it. Two rows with one name
are one kind with two globs. `show` derives everything else from the host's files: each row's
files, the fields and sections a new kind would declare, the states, moves and links it reads from
the files and git history, and which links a change is passed along (infer.py), and every violation `check` would report once the kinds exist. It writes that view to `.substrate/proposals.md`, so the
confirmation step can be read in full.

Each step runs in a host that setup.py has set up, and names setup in any other, so it never
writes an install nobody was shown. `propose` leaves out the files Substrate wrote and those a
collection binds already. `propose` and `show` write only those two files. `confirm` is the only
step that writes a kind. It adds the draft's ignore globs to the manifest,
binds a row named after a kind the host already has (Substrate's `skill`, say) to that kind, and
writes each new kind with define's generator (define.py) from answers it keeps at
`.substrate/kinds/<name>/answers.json`. A re-run changes nothing.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime
import functools
import hashlib
import json
import re
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import bind, define, heard, index, infer, map_probe, parse, provenance, validate
from .files import Files, ignored
from .model import ANY_KIND, BUILTIN, DEPENDS_ON, Collection, Field, FieldType, Instance, Kind, Manifest, Source, Violation

SUBSTRATE = Path(__file__).resolve().parents[2]
LIBRARY = SUBSTRATE / "library" / "kinds"
DRAFT = ".substrate/proposals.json"
VIEW = ".substrate/proposals.md"
MANIFEST = ".substrate/manifest.md"
DISCRIMINATOR = "type"  # a starter manifest's discriminator
CORE_SHARE = map_probe.CORE_SHARE  # required keys need frontmatter in this share of the files
EXAMPLES = 3
SHOWN = 2  # examples per row in the printed table
LONGEST = 160  # characters of a section that its example shows
MOST = 6  # states, starts or moves named on one line of the printed table; the view has them all


class DraftError(Exception):
    """The draft or the host cannot be used. Nothing was written."""


@dataclass(frozen=True)
class Row:
    """One line of the draft, as the owner edits it."""

    name: str
    glob: str
    description: str
    anchor: str = "owner"  # how map_probe found the glob, or `owner` for a row the owner added
    required: tuple[str, ...] | None = None  # the owner's required keys; None derives them
    sections: tuple[str, ...] | None = None  # the owner's required sections; None derives them
    fields: tuple[dict, ...] = ()  # the fields the owner corrected, each as define's answers hold one
    lifecycle: dict | None = None  # the owner's, as define's answers hold it, empty for no moves; None derives it

    def data(self) -> dict:
        out = {"name": self.name, "glob": self.glob, "description": self.description, "anchor": self.anchor}
        if self.required is not None:
            out["required"] = list(self.required)
        if self.sections is not None:
            out["sections"] = list(self.sections)
        if self.fields:
            out["fields"] = list(self.fields)
        if self.lifecycle is not None:
            out["lifecycle"] = self.lifecycle
        return out


@dataclass(frozen=True)
class Draft:
    rows: tuple[Row, ...]
    ignore: tuple[str, ...]  # globs no kind binds, added to the manifest's ignore on confirm

    @property
    def id(self) -> str:
        """Names exactly this draft: what the owner sees in show and says yes to in confirm."""
        canon = json.dumps({"ignore": list(self.ignore), "kinds": [r.data() for r in self.rows]}, sort_keys=True)
        return hashlib.sha256(canon.encode()).hexdigest()[:8]

    def text(self) -> str:
        """The file: one row per line, so an edit or a diff touches one line."""
        rows = ",\n".join("    " + json.dumps(r.data(), ensure_ascii=False) for r in self.rows)
        head = {
            "about": "Proposed kinds from substrate map. Edit kinds and ignore, then run show. "
                     "A file belongs to the first row whose glob matches it. Nothing is written until confirm.",
            "draft": self.id,
            "ignore": list(self.ignore),
        }
        inner = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in head.items())
        return "{\n" + inner + ',\n  "kinds": [\n' + rows + "\n  ]\n}\n"


def _strings(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise DraftError(f"{where} must be a list of text")
    return tuple(value)


def _objects(value: object, where: str, keys: tuple[str, ...]) -> tuple[dict, ...]:
    """A list of objects that each hold `keys` as text. define judges the rest."""
    if not isinstance(value, list) or not all(isinstance(x, dict) and all(isinstance(x.get(k), str) for k in keys) for x in value):
        raise DraftError(f"{where} must be a list of objects with " + " and ".join(f"`{k}`" for k in keys))
    return tuple(value)


def _fields(value: object, where: str) -> tuple[dict, ...]:
    for f in _objects(value, where, ("name",)):
        if "values" in f:
            _strings(f["values"], f"{where} `{f['name']}` values")
    return tuple(value)


def _lifecycle(value: object, where: str) -> dict:
    if not isinstance(value, dict):
        raise DraftError(f"{where} must be an object, empty for no moves")
    if value:
        _strings(value.get("start"), f"{where}.start")
        _objects(value.get("moves", []), f"{where}.moves", ("from", "to"))
    return value


def parse_draft(data: object) -> Draft:
    """Parse the draft file's JSON at the boundary. Raises DraftError naming the bad key."""
    if not isinstance(data, dict) or not isinstance(data.get("kinds"), list):
        raise DraftError("the draft needs a `kinds` list")
    unknown = sorted(set(data) - {"about", "draft", "ignore", "kinds"})
    if unknown:
        raise DraftError(f"the draft has an unknown key `{unknown[0]}`")
    rows = []
    for i, row in enumerate(data["kinds"], 1):
        where = f"kinds row {i}"
        if not isinstance(row, dict):
            raise DraftError(f"{where} must be an object")
        extra = sorted(set(row) - {"name", "glob", "description", "anchor", "required", "sections", "fields", "lifecycle"})
        if extra:
            raise DraftError(f"{where} has an unknown key `{extra[0]}`; the keys are name, glob, description, anchor, required, sections, fields, lifecycle")
        for key in ("name", "glob", "description"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise DraftError(f"{where} needs `{key}`, as text")
        rows.append(Row(
            row["name"].strip(), row["glob"].strip(), " ".join(row["description"].split()), str(row.get("anchor", "owner")),
            _strings(row["required"], f"{where}.required") if "required" in row else None,
            _strings(row["sections"], f"{where}.sections") if "sections" in row else None,
            _fields(row["fields"], f"{where}.fields") if "fields" in row else (),
            _lifecycle(row["lifecycle"], f"{where}.lifecycle") if "lifecycle" in row else None,
        ))
    return Draft(tuple(rows), _strings(data.get("ignore", []), "ignore") if data.get("ignore") else ())


def read_draft(root: Path) -> Draft:
    path = root / DRAFT
    if not path.is_file():
        raise DraftError(f"no draft at {DRAFT}; run propose first")
    try:
        return parse_draft(json.loads(path.read_text(encoding="utf-8")))
    except ValueError as e:
        raise DraftError(f"{DRAFT} is not JSON: {e}") from None


# --- propose ---------------------------------------------------------------------------------

def _valid(name: str) -> str:
    """map_probe's suggestion as a name define accepts: kebab case, starting with a letter."""
    name = map_probe.slug(name) or "file"
    if not name[0].isalpha():
        name = "file-" + name
    return name + "-file" if name in BUILTIN else name


def _suffix(glob: str) -> str:
    """A word that tells a proposal from another of the same name: its basename, else its folder."""
    words = [s for s in glob.split("/") if s and "*" not in s]
    last = glob.rsplit("/", 1)[-1]
    word = map_probe.stem(last) if "*" not in last else (words[-1] if words else "file")
    return _valid(map_probe.singular(word))


def _names(proposals: tuple[map_probe.Proposal, ...]) -> list[str]:
    """One name per proposal. map_probe's names repeat across proposals, and a repeated name in
    the draft would merge them. An unprefixed proposal keeps the name before a prefixed one, and
    a larger one before a smaller; each other gets its basename or folder as a suffix."""
    base = [_valid(p.kind_name) for p in proposals]
    keeper: dict[str, int] = {}
    for i in sorted(range(len(proposals)), key=lambda i: ("prefix" in proposals[i].signals, -len(proposals[i].members), i)):
        keeper.setdefault(base[i], i)
    taken, out = set(keeper), []
    for i, p in enumerate(proposals):
        name = base[i]
        if keeper[name] != i:
            word = _suffix(p.glob)
            name = f"{name}-{word}" if word != name else f"{name}-md"
            n, candidate = 2, name
            while candidate in taken:
                candidate, n = f"{name}-{n}", n + 1
            name = candidate
        taken.add(name)
        out.append(name)
    return out


def _ignore_globs(ignored: dict[str, str]) -> tuple[str, ...]:
    """The globs that drop what map_probe ignored: each folder pattern that matched, and each schema file."""
    out = []
    for path, reason in ignored.items():
        if reason == "declared schema":
            out.append(path)
            continue
        for segment in path.split("/")[:-1]:
            pattern = next((p for p in map_probe.IGNORE.get(reason, ()) if map_probe.fnmatch.fnmatchcase(segment, p)), None)
            if pattern:
                out.append(f"**/{pattern}/**")
                break
    return tuple(dict.fromkeys(out))


def draft_from_map(root: Path) -> Draft:
    bound = [bind.glob_regex(c.glob) for c in load_host(root).manifest.collections]
    result = map_probe.map_repo(str(root), lambda p: provenance.wrote(root, p) or any(rx.fullmatch(p) for rx in bound))
    names = _names(result.proposals)
    rows = tuple(Row(n, p.glob, f"The files that match `{p.glob}`.", p.signals["anchor"]) for n, p in zip(names, result.proposals))
    return Draft(rows, _ignore_globs(result.ignored))


# --- show: what the draft binds, and what check would say -----------------------------------

@dataclass(frozen=True)
class Evidence:
    """What one field's values showed, for the owner to judge its guess by."""

    now: collections.Counter[str]  # value -> how many files hold it
    past: infer.Seen | None = None  # for the status field
    near: str = ""  # what the owner may want to know of a field left as text
    relied: tuple[str, str] | None = None  # where the host says that a file depends on what it names here, and how


@dataclass(frozen=True)
class Planned:
    """One kind as confirm would write it."""

    name: str
    rows: tuple[int, ...]  # indexes into the draft's rows, in order
    globs: tuple[str, ...]
    existing: str | None  # "Substrate's" or "this host's" when the kind exists; None when define writes it
    kind: Kind | None  # None when its answers cannot make a kind
    answers: dict | None  # define's answers, for a new kind
    seen: dict[str, Evidence] = dataclasses.field(default_factory=dict)  # what the guess of a new kind's field stands on


@dataclass(frozen=True)
class Survey:
    draft: Draft
    files: int  # markdown files under the root, outside the host's own ignore list
    members: tuple[tuple[str, ...], ...]  # per row
    planned: tuple[Planned, ...]
    ignored: tuple[str, ...]  # files the draft's ignore drops
    taken: tuple[str, ...]  # files a collection the host already has binds
    unmapped: tuple[str, ...]  # files no row binds
    violations: tuple[Violation, ...]  # what check would report once the kinds exist
    problems: tuple[str, ...]  # what stops confirm

    def kind_of(self, row: int) -> Planned:
        return next(p for p in self.planned if row in p.rows)

    def failing(self, p: Planned) -> dict[str, list[Violation]]:
        files = {m for r in p.rows for m in self.members[r]}
        out: dict[str, list[Violation]] = collections.defaultdict(list)
        for v in self.violations:
            if v.file in files:
                out[v.file].append(v)
        return out


@dataclass(frozen=True)
class Host:
    manifest: Manifest  # the host's manifest, or an empty one
    kinds: dict[str, Kind]  # the kinds it registers, flattened
    definitions: list  # their definition files, read as instances


def load_host(root: Path) -> Host:
    """The host's manifest and kinds, or Substrate's library kinds when the host has neither."""
    path = root / MANIFEST
    if path.is_file():
        manifest, found = bind.load_manifest(path, root)
        if manifest is None:
            raise DraftError("the manifest does not load: " + "; ".join(f"{v.file}: {v.message}" for v in found))
    else:
        files = {p.stem: p.resolve() for p in sorted(LIBRARY.glob("*.md")) if p.stem != "kind"}
        manifest = Manifest(path, DISCRIMINATOR, (), (), files)
    kinds, definitions, broken = bind.load_kinds(manifest, root)
    if broken:
        raise DraftError("a kind does not load: " + "; ".join(f"{v.file}: {v.message}" for v in broken))
    return Host(manifest, kinds, definitions)


def _document(path: Path) -> parse.Document | None:
    try:
        return parse.read_document(path)
    except parse.ParseError:
        return None


def _held(kind: Kind, path: str, doc: parse.Document | Instance) -> dict[str, object]:
    """What a file of a kind in the draft gives for each of its fields, from its frontmatter, its text or its own path."""
    texts = parse.extract(tuple(f for f in kind.fields if f.source is not Source.TABLE), doc)
    return texts | {f.name: given for f in kind.fields if f.source is Source.PATH and (given := f.given(path))}


def _type_of(value: object) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "number"
    if isinstance(value, datetime.date):
        return "date"
    if isinstance(value, dict) or isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
        return "mapping"
    if isinstance(value, list):
        return "list"
    return "string"


def _status(rows: list[Row], docs: dict[str, parse.Document | Instance | None]) -> str | None:
    """A new kind's status field: the one the owner's lifecycle names, else the one its name gives away."""
    own = next((r.lifecycle for r in rows if r.lifecycle), None)
    return own.get("field", infer.STATUS[0]) if own else infer.status_field(k for d in docs.values() if d for k, v in (d.frontmatter or {}).items() if isinstance(v, str))


def derive(name: str, rows: list[Row], docs: dict[str, parse.Document | Instance | None], discriminator: str, past: dict[str, infer.Trace], ctx: validate.Context, relied: Callable[[str], tuple[str, str] | None]) -> tuple[dict, dict[str, Evidence]]:
    """define's answers for a new kind, from the files it binds and the owner's overrides, and what each
    field's values showed.

    A field per frontmatter key, typed by the value most files hold, or as a set of states or a link
    when its values are one (infer.py). `past` holds the history of its status field, and `ctx` every
    file a link may name. A key is required when every file with frontmatter has it, and at least
    CORE_SHARE of the files have frontmatter, as map_probe's required-key core is. A section is
    required when every readable file has it. A status has a lifecycle when it is required and git
    history shows a move. A key that holds a number in some files and text in others is text. A link follows
    what it names when `relied` finds where the host says that its files depend on that.
    """
    readable = [d for d in docs.values() if d is not None]
    with_fm = {p: d.frontmatter for p, d in docs.items() if d is not None and d.frontmatter}
    counts: collections.Counter[str] = collections.Counter()  # files that hold the key
    filled: collections.Counter[str] = collections.Counter()  # files that give it a value
    types: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    texts: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)  # each text a key holds, with its file
    parts: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)  # the same, with `7, ADR-12` as two
    named = {str(fm[discriminator]) for fm in with_fm.values() if discriminator in fm}
    own_key = len(named) > 1 and not named & {*BUILTIN, *ctx.kinds}  # several values that name no kind: the files' own field, not a typo
    for path, fm in with_fm.items():
        for key, value in fm.items():
            if key == discriminator and not own_key:
                continue
            counts[key] += 1
            empty = value in (None, "", [])
            filled[key] += not empty
            types[key][_type_of(value)] += not empty  # an empty value still names a type, for a key never filled
            texts[key] += [(path, v) for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and v]
            parts[key] += [(path, v) for v in validate.link_items(value) if v]
    core = {k for k, n in filled.items() if n == len(with_fm)} if with_fm and len(with_fm) >= CORE_SHARE * len(docs) else set()
    own = next((r for r in rows if r.required is not None), None)
    given = {f["name"]: f for r in reversed(rows) for f in r.fields}
    required = (set(own.required) if own else core) - {k for k, f in given.items() if f.get("required") is False} | {k for k, f in given.items() if f.get("required")}
    life = next((r.lifecycle for r in rows if r.lifecycle is not None), None)
    status, held = _status(rows, docs), life
    fields, evidence = [], {}
    for key in sorted(set(counts) | required | set(given), key=lambda k: (k not in required, -counts[k], k)):
        type_ = max(types[key], key=lambda t: (types[key][t], t == "string")) if types[key] else "string"
        if type_ == "number" and types[key]["string"]:
            type_ = "string"
        seen = infer.seen(dict(texts[key]), past) if key == status and type_ == "string" else None
        if seen is None and type_ in ("string", "list") and any(validate.asked(v) for _, v in parts[key]):
            texts[key] = parts[key]  # `7` in one file and `7, 12` in the next: each number may name a file
        now, fix = collections.Counter(v for _, v in texts[key]), given.get(key, {})
        f, near, nearly = ({}, "", None) if "type" in fix else infer.guess(texts[key], type_, seen, ctx)
        if life and seen and "type" not in fix:
            f = {"type": "enum", "values": infer.states(now, seen)}
        f |= fix
        if life and key == status:  # a state its moves name is one of its values
            f["values"] = list(dict.fromkeys([*f.get("values", []), *life["start"], *(s for m in life.get("moves", []) for s in (m["from"], m["to"]))]))
        if seen and life is None and key in required and f["type"] == "enum":
            held = infer.lifecycle(key, f.get("values", []), seen)
        why = relied(key) if f.get("target") or nearly else None
        if why and f.get("target") and key != DEPENDS_ON:
            f.setdefault("follows", True)
        evidence[key] = Evidence(now, seen, near, why)
        fields.append({"name": key, **f, "required": key in required, "about": f.get("about", f"In {counts[key]} of {len(docs)} files.")})
    sections = None
    own = next((r for r in rows if r.sections is not None), None)
    if own:
        sections = list(own.sections)
    elif len(readable) >= map_probe.MIN_MEMBERS:
        shared = set.intersection(*(set(d.sections) for d in readable))
        sections = [s for s in readable[0].sections if s in shared and _kept(s)]
    answers = {"name": name, "description": rows[0].description, "files": [r.glob for r in rows], "index": False, "fields": fields}  # a folder that had no index.md gets none, and one it had is a file like the others (D214)
    if sections:
        answers["sections"] = [{"heading": s, "required": True, **_example(s, docs)} for s in dict.fromkeys(sections)]
    if held:
        answers["lifecycle"] = held
    return answers, evidence


def _example(heading: str, docs: dict[str, parse.Document | Instance | None]) -> dict[str, str]:
    """How one of the files opens this section, as its `about`: the one of middle length, since the first file is often
    the odd one. Nothing when none opens it with a sentence."""
    said = []
    for path, d in docs.items():
        text = index.lead(under[1]) if d and (under := re.search(rf"^ {{0,3}}## +{re.escape(heading)}(?: +#+)? *\n(.*?)(?=^ {{0,3}}#{{1,2}} |\Z)", d.prose, re.M | re.S)) else ""
        text = " ".join(text.split())
        if re.match(r"\w|[`*\"'\[(]", text) and not parse.FORBIDDEN.search(text) and "|" not in text and "```" not in text:
            said.append((path, text))
    if not said:
        return {}
    path, text = sorted(said, key=lambda s: (len(s[1]), s[0]))[len(said) // 2]
    return {"about": f"Such as in {path}: {textwrap.shorten(text, LONGEST, placeholder=' ...')}"}


def _kept(heading: str) -> bool:
    """Whether define can write this heading: it refuses one that holds `|`."""
    return "|" not in heading


def _problem_rows(draft: Draft) -> list[str]:
    out = []
    seen: dict[str, str] = {}
    for i, r in enumerate(draft.rows, 1):
        for s in r.sections or ():
            if not _kept(s):
                out.append(f"row {i}: section `{s}` cannot be required: define refuses a heading that holds `|`")
        if not bind.NAME.fullmatch(r.name):
            out.append(f"row {i}: `{r.name}` is not a kind name; use kebab case that starts with a letter, such as runbook")
        elif r.name in BUILTIN:
            out.append(f"row {i}: `{r.name}` is built in; pick another name")
        try:
            bind.glob_regex(r.glob)
        except ValueError as e:
            out.append(f"row {i}: {e}")
        if "|" in r.description or "\n" in r.description:
            out.append(f"row {i}: the description must be one line without `|`")
        if r.glob in seen:
            out.append(f"row {i}: `{r.glob}` is also row {seen[r.glob]}")
        seen.setdefault(r.glob, str(i))
    for i, g in enumerate(draft.ignore, 1):
        try:
            bind.glob_regex(g)
        except ValueError as e:
            out.append(f"ignore {i}: {e}")
    return out


def survey(root: Path, draft: Draft) -> Survey:
    """Everything the draft would bind and every violation check would report, writing nothing."""
    root = root.resolve()
    host = load_host(root)
    problems = _problem_rows(draft)
    if problems:
        return Survey(draft, 0, tuple(() for _ in draft.rows), (), (), (), (), (), tuple(problems))
    m = host.manifest
    draft_rx = [bind.glob_regex(g) for g in draft.ignore]
    host_rx = [bind.glob_regex(g) for g in m.ignore]
    confirmed = {(r.glob, r.name) for r in draft.rows}
    kept = tuple(c for c in m.collections if (c.glob, c.kind) not in confirmed)  # a confirmed row is the row itself
    existing = [(bind.glob_regex(c.glob), c) for c in kept]
    row_rx = [bind.glob_regex(r.glob) for r in draft.rows]
    skip = {m.path, index.path(m), *m.kinds.values()}

    files: dict[str, Path] = {}
    dropped, taken, unmapped = [], [], []
    members: list[list[str]] = [[] for _ in draft.rows]
    for item in Files(root, host_rx).list(".md").found:
        path, file = item.id, root / item.id
        if file in skip or path.startswith(bind.HOME) or provenance.wrote(root, path):  # Substrate's own files are no kind of the host's
            continue
        files[path] = file
        if ignored(path, draft_rx):
            dropped.append(path)
        elif any(rx.fullmatch(path) for rx, _ in existing):
            taken.append(path)
        else:
            row = next((i for i, rx in enumerate(row_rx) if rx.fullmatch(path)), None)
            (unmapped if row is None else members[row]).append(path)

    kinds, registry = dict(host.kinds), dict(m.kinds)
    by_name: dict[str, list[int]] = {}
    for i, r in enumerate(draft.rows):
        by_name.setdefault(r.name, []).append(i)
    fresh = [name for name in by_name if name not in host.kinds]
    for name in fresh:  # enough of a kind to read its files as instances, so that a link to one resolves
        kinds[name], registry[name] = Kind(name, "", (Field("name", FieldType.STRING),)), root / ".substrate" / "kinds" / f"{name}.md"
    # check as it will run once confirm has written the manifest
    sim = Manifest(m.path, m.discriminator, kept + tuple(Collection(r.glob, r.name) for r in draft.rows),
                   m.ignore + draft.ignore, registry, m.budget)
    instances, scanned, empty = bind.scan(root, sim, kinds, skip)
    ctx = validate.Context.of({**BUILTIN, **kinds}, host.definitions + instances, sim.discriminator)
    read = {i.path: i for i in instances}
    docs = {name: {p: read.get(p) or _document(files[p]) for i in by_name[name] for p in members[i]} for name in fresh}
    follow = {name: _status([draft.rows[i] for i in by_name[name]], docs[name]) for name in fresh}
    past = infer.traces(root, {p: key for name, key in follow.items() if key for p in docs[name]})

    pages = functools.cache(lambda: [(p, d.prose) for p, file in files.items() if (d := read.get(p) or _document(file))])
    relied = functools.cache(lambda key: infer.relied(key, pages()))

    planned = []
    for name, rows in by_name.items():
        globs = tuple(draft.rows[i].glob for i in rows)
        if name in host.kinds:
            origin = "Substrate's" if (LIBRARY / f"{name}.md").is_file() else "this host's"
            planned.append(Planned(name, tuple(rows), globs, origin, host.kinds[name], None))
            continue
        answers, evidence = derive(name, [draft.rows[i] for i in rows], docs[name], m.discriminator, past, ctx, relied)
        try:
            kind = define.parse_answers(answers, m).kind
        except define.DefineError as e:
            problems.append(f"row {rows[0] + 1}: {e}")
            kind = None
        else:
            kinds[name] = kind
            elsewhere = [f for f in kind.fields if f.source in (Source.BODY, Source.PATH)]  # a field the owner added, which no frontmatter shows
            gives = [_held(kind, p, d) for p, d in docs[name].items() if d is not None] if elsewhere else []
            for f in elsewhere:
                said = (v for g in gives for v in validate.link_items(g.get(f.name)) if f.source is Source.BODY or (root / v).is_file())
                evidence[f.name] = dataclasses.replace(evidence[f.name], now=collections.Counter(said))
        planned.append(Planned(name, tuple(rows), globs, None, kind, answers, evidence))
    for i, row in enumerate(members):
        if not row:
            problems.append(f"row {i + 1}: `{draft.rows[i].glob}` binds no file: none matches, or an earlier row takes every match")

    violations: list[Violation] = []
    if not problems:
        instances = [dataclasses.replace(i, fields=_held(kinds[i.kind], i.path, i)) if i.kind in fresh else i for i in instances]
        unmatched, _ = bind.unmatched(root, sim, empty, instances, None)
        told = heard.of(root, m, kinds)
        ctx = validate.Context.of({**BUILTIN, **kinds}, host.definitions + instances + told.instances(), sim.discriminator, elsewhere=told.meant)
        own = {i.path for i in instances if i.kind in fresh and kinds[i.kind].field(sim.discriminator)}  # the scan read them before their kind held that field
        violations = [v for v in scanned if v.rule_id != "kind-mismatch" or v.file not in own] + unmatched + validate.validate(instances, ctx)
        violations += index.violations(root, sim, kinds, instances)
    return Survey(draft, len(files), tuple(tuple(r) for r in members), tuple(planned), tuple(dropped), tuple(taken),
                  tuple(unmapped), tuple(sorted(set(violations))), tuple(problems))


# --- rendering ---------------------------------------------------------------------------------

def examples(paths: tuple[str, ...], n: int = EXAMPLES) -> list[str]:
    """Up to n files, one per top folder first, then spread through the rest, so a row that mixes kinds shows it."""
    first: dict[str, str] = {}
    for p in paths:
        first.setdefault(p.split("/")[0], p)
    picked = list(first.values())[:n]
    rest = [p for p in paths if p not in picked]
    need = min(n - len(picked), len(rest))
    picked += [rest[round(k * (len(rest) - 1) / max(need - 1, 1))] for k in range(need)]
    return sorted(picked)


def _required(p: Planned) -> str:
    if p.kind is None:
        return "?"
    keys = [f.name for f in p.kind.fields if f.required]
    sections = [s.heading for s in p.kind.sections if s.required]
    return ", ".join(keys + [f"## {s}" for s in sections]) or "none"


def _causes(failing: dict[str, list[Violation]]) -> str:
    """The rules a kind's files would fail, most files first: `field-unknown 12, frontmatter-invalid 3`."""
    rules = collections.Counter(r for vs in failing.values() for r in {v.rule_id for v in vs})
    return ", ".join(f"{r} {n}" for r, n in rules.most_common())


def _some(counts: list[tuple[str, int]], most: int | None) -> str:
    return ", ".join(f"{what} {n}" for what, n in counts[:most]) + (f" and {len(counts) - most} more" if most and len(counts) > most else "")


def _moves(p: Planned, key: str, seen: infer.Seen, most: int | None) -> str:
    """What the line of a status field says of its moves, each with how often git history shows it."""
    life = p.answers.get("lifecycle")
    moves = [(m["from"], m["to"]) for m in life.get("moves", [])] if life else [m for m, n in seen.moves.most_common() if n > 1]
    once = [" -> ".join(m) for m, n in sorted(seen.moves.items()) if n == 1 and m not in moves]
    left = f" {len(once)} move{'s' * (len(once) > 1)} seen once {'are' if len(once) > 1 else 'is'} left out" + (f": {', '.join(once)}" if most is None else "") + "." if once else ""
    if life:
        return (f" New files start at {_some([(s, seen.starts[s]) for s in life['start']], most)}."
                + (f" Moves: {_some([(' -> '.join(m), seen.moves[m]) for m in moves], most)}." if moves else "") + left)
    if not seen.moves:
        return " No move seen, so none is refused."
    if key in {f["name"] for f in p.answers["fields"] if f["required"]}:
        return " No moves are held." + left
    return (f" Moves, held only once `{key}` is in `required`: {_some([(' -> '.join(m), seen.moves[m]) for m in moves], most)}." if moves else " No moves are held.") + left


def _passed(f: dict, relied: tuple[str, str] | None) -> str:
    """What the line of a link says of a change to a file it names."""
    if f["name"] == DEPENDS_ON:
        return ""
    if not f.get("follows"):
        return "" if "follows" in f else ' Nothing says that a file depends on what it names here. If it does, add `"follows": true`.'
    return " A change to one is passed along to each file that names it" + (f", since {relied[0]} says: {relied[1]}. Strike that with `\"follows\": false`." if relied else ".")


def _found(p: Planned, most: int | None) -> list[str]:
    """A line for each field of a new kind that holds states or links, or is text whose values repeat or mostly name files, with what was seen: at most `most` of each."""
    out = []
    for f in p.answers["fields"] if p.answers else ():
        key, seen = f["name"], p.seen[f["name"]]
        if f["type"] == "enum":
            states = _some([(v, seen.now[v]) for v in f.get("values", [])], most)
            out.append(f"`{key}`: {states}." + (_moves(p, key, seen.past, most) if seen.past else ""))
        elif f.get("target"):
            out.append(f"`{key}`: {f['type']} to {'any type' if f['target'] == ANY_KIND else f['target']}, {seen.now.total()} seen.{_passed(f, seen.relied)}")
        elif seen.near:
            out.append(f"`{key}`: text. {seen.near}." + (f" As a link it would pass a change along, since {seen.relied[0]} says: {seen.relied[1]}." if seen.relied else ""))
    return out


def table(s: Survey, most: int | None = MOST) -> str:
    """What show prints: the draft as a table, then what stops confirm or what would fail."""
    d = s.draft
    if s.problems and not s.planned:
        return "\n".join([f"Draft {d.id} cannot be read until these are fixed in {DRAFT}:", ""] + [f"- {p}" for p in s.problems]) + "\n"
    bound = sum(len(m) for m in s.members)
    head = (f"Draft {d.id}: {s.files} markdown files. {len(s.planned)} kinds bind {bound} in {len(d.rows)} rows. "
            f"{len(s.ignored)} ignored, {len(s.unmapped)} in no kind" + (f", {len(s.taken)} bound by the manifest already." if s.taken else "."))
    out = [head, "", "| # | kind | glob | found by | files | examples | required | would fail |", "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(d.rows):
        p = s.kind_of(i)
        first = p.rows[0] == i
        kind = f"{r.name} ({p.existing} kind)" if p.existing else r.name
        req = _required(p) if first else f"as row {p.rows[0] + 1}"
        fails = (str(len(s.failing(p))) if first else "") if not s.problems else "?"
        ex = ", ".join(f"`{e}`" for e in examples(s.members[i], SHOWN))
        out.append(f"| {i + 1} | {kind} | `{r.glob}` | {r.anchor} | {len(s.members[i])} | {ex} | {req} | {fails} |")
    if d.ignore:
        out += ["", "Ignored: " + ", ".join(f"`{g}`" for g in d.ignore) + f" ({len(s.ignored)} files)."]
    found = [f"- {p.name} {line}" for p in s.planned for line in _found(p, most)]
    if found:
        out += ["", "States, moves and links, guessed from the files and git history, each with how often it was seen:", ""] + found
    if s.problems:
        out += ["", f"Fix these in {DRAFT} before confirm:", ""] + [f"- {p}" for p in s.problems]
        return "\n".join(out) + "\n"
    out += ["", "Would fail check once written:", ""]
    lines = [f"- {p.name}: {len(f)} of {sum(len(s.members[r]) for r in p.rows)} files ({_causes(f)})" for p in s.planned if (f := s.failing(p))]
    kinds_files = {m for ms in s.members for m in ms}
    loose = {v.file for v in s.violations if v.file not in kinds_files}
    if loose:
        lines.append(f"- {len(loose)} files outside any kind ({_causes({f: [v for v in s.violations if v.file == f] for f in loose})})")
    out += lines or ["- nothing"]
    out += ["", f"Every file and violation: {VIEW}. Confirm this draft with `confirm --draft {d.id}`."]
    return "\n".join(out) + "\n"


def _shown(f: dict) -> str:
    """A field's type as the view's table shows it, with its states or the type it links to."""
    return f["type"] + (f": {', '.join(f['values'])}" if f.get("values") else f" to {f['target']}" if f.get("target") else "")


def view(s: Survey) -> str:
    """`.substrate/proposals.md`: the whole draft, every file it binds and every violation."""
    d = s.draft
    out = [f"# Proposed kinds, draft {d.id}", "",
           f"Written by `substrate map show` from `{DRAFT}`. It is regenerated on every show, so edit the draft, not this file. "
           "Nothing is written to the manifest or the kinds until confirm.", "", table(s, None).rstrip("\n")]
    for p in s.planned:
        out += ["", f"## {p.name}", ""]
        out.append(f"Uses {p.existing} kind `{p.name}`." if p.existing else f"New kind, written by define from `.substrate/kinds/{p.name}/answers.json`.")
        if p.answers:
            fields = p.answers["fields"]
            out += ["", "| field | type | required | in |", "|---|---|---|---|"]
            out += [f"| {f['name']} | {_shown(f)} | {'yes' if f['required'] else 'no'} | {f['about']} |" for f in fields] or []
            if p.answers.get("sections"):
                out += ["", "Required sections: " + ", ".join(f"`{x['heading']}`" for x in p.answers["sections"]) + "."]
            guessed = [f if "path" in f or "pattern" in f else {k: f[k] for k in ("name", "type", "values", "target", "follows") if k in f} for f in fields if "values" in f or "target" in f]
            if guessed:
                out += ["", "To correct a state, a link or a move, copy these keys into the kind's row in the draft and edit them:", "", "```json",
                        '"fields": ' + json.dumps(guessed, ensure_ascii=False) + ("," if "lifecycle" in p.answers else ""),
                        *(['"lifecycle": ' + json.dumps(p.answers["lifecycle"], ensure_ascii=False)] if "lifecycle" in p.answers else []), "```"]
        failing = s.failing(p)
        for r in p.rows:
            out += ["", f"Row {r + 1}, `{d.rows[r].glob}`, {len(s.members[r])} files:", ""]
            out += [f"- `{m}`" + ("".join(f" — {v.rule_id}: {v.message}" for v in failing.get(m, []))) for m in s.members[r]]
    for title, paths in (("In no kind", s.unmapped), ("Ignored", s.ignored), ("Bound by the manifest already", s.taken)):
        if paths:
            out += ["", f"## {title}", ""] + [f"- `{p}`" for p in paths]
    loose = sorted({v.file for v in s.violations} - {m for ms in s.members for m in ms})
    if loose:
        out += ["", "## Violations outside any kind", ""]
        out += [f"- `{v.file}` — {v.rule_id}: {v.message}" for v in s.violations if v.file in loose]
    return "\n".join(out) + "\n"


# --- the three steps ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.map")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _installed(root: Path) -> None:
    if not (root / MANIFEST).is_file():
        raise DraftError("Substrate is not set up here. Set it up first, with the setup skill (/substrate:setup)")


def show(root: Path) -> tuple[Survey, str]:
    _installed(root)
    s = survey(root, read_draft(root))
    _write(root / DRAFT, s.draft.text())  # the same decisions, with the id and layout refreshed
    _write(root / VIEW, view(s))
    return s, table(s)


def propose(root: Path) -> tuple[Survey, str]:
    _installed(root)
    if (root / DRAFT).exists():
        raise DraftError(f"{DRAFT} exists: run show to read it, or remove it to map again from scratch")
    _write(root / DRAFT, draft_from_map(root).text())
    return show(root)


def _add_row(text: str, glob: str, kind: str) -> str:
    """The manifest with `| glob | kind |` after the last row of its Collections table."""
    doc = parse.parse_document(text)
    prose, lines = doc.prose.split("\n"), text.split("\n")
    start = next(n for n, line in enumerate(prose) if (h := parse.H2.fullmatch(line)) and h.group(1) == "Collections")
    end = next(n for n in range(start + 1, len(prose)) if prose[n].lstrip().startswith("|")) + 2
    while end < len(prose) and prose[end].lstrip().startswith("|"):
        end += 1
    at = doc.body_line - 1 + end
    return "\n".join(lines[:at] + [f"| {glob} | {kind} |"] + lines[at:])


def _add_ignore(text: str, globs: tuple[str, ...]) -> str:
    """The manifest with `globs` in its frontmatter `ignore` list. Refuses a list it cannot rewrite in place."""
    raw, _, _ = parse.split_frontmatter(text)
    have = list(parse.parse_frontmatter(raw).get("ignore", []))
    want = have + [g for g in globs if g not in have]
    if want == have:
        return text
    lines = raw.split("\n")
    flow = "ignore: " + json.dumps(want)
    at = next((n for n, line in enumerate(lines) if line.startswith("ignore:")), None)
    if at is None:
        lines.append(flow)
    elif lines[at].rstrip().endswith("]"):
        lines[at] = flow
    else:
        raise DraftError("the manifest's ignore list is not on one line; add " + ", ".join(want[len(have):]) + " to it by hand")
    new_raw = "\n".join(lines)
    if parse.parse_frontmatter(new_raw).get("ignore") != want:
        raise DraftError("the manifest's ignore list did not read back as written; add the globs by hand")
    return text.replace(raw, new_raw, 1)


def confirm(root: Path, draft_id: str) -> int:
    """Write the draft's kinds. Prints each step and returns the exit code."""
    root = root.resolve()
    _installed(root)
    draft = read_draft(root)
    if draft_id != draft.id:
        print(f"confirm: the draft is {draft.id}, not {draft_id}: it changed after the owner saw it. Nothing was written. "
              "Run show, show the owner the new table, and confirm the id it prints once they say yes.")
        return 1
    s = survey(root, draft)
    if s.problems:
        print("confirm: nothing was written. Fix these first:\n" + "\n".join(f"- {p}" for p in s.problems))
        return 1
    manifest = root / MANIFEST
    text = manifest.read_text(encoding="utf-8")
    new = _add_ignore(text, draft.ignore)
    if new != text:
        _write(manifest, new)
        print(f"  write {MANIFEST}: ignores " + ", ".join(f"`{g}`" for g in draft.ignore))
    try:
        current = define.load(root, manifest)  # once: each row below updates it as it writes
    except define.DefineError as e:
        print(f"confirm: {e}. No kind was written; run check to see why.")
        return 2
    for i, row in enumerate(draft.rows):  # in row order, so the manifest binds as the draft did
        p = s.kind_of(i)
        answers = root / ".substrate" / "kinds" / p.name / "answers.json"
        bound = (row.glob, p.name) in {(c.glob, c.kind) for c in current.collections}
        if p.answers is not None:
            # define adds the globs the manifest lacks at the end, so a kind's rows go in one at a time,
            # each after the rows above it. The answers file ends with every glob, for define to re-run.
            upto = {**p.answers, "files": p.answers["files"][:p.rows.index(i) + 1]}
        elif not bound and answers.is_file():  # a kind an earlier confirm wrote: its answers take the glob
            try:
                upto = json.loads(answers.read_text(encoding="utf-8"))
                if row.glob not in upto["files"]:
                    upto["files"] = upto["files"] + [row.glob]
            except (ValueError, KeyError, TypeError) as e:
                print(f"confirm: {answers.relative_to(root).as_posix()} cannot take `{row.glob}`: {e!r}. "
                      f"The kinds above it were written; add the glob to its files, then run define and confirm again.")
                return 2
        else:
            upto = None
        if upto is not None:
            _write(answers, json.dumps(upto, indent=2, ensure_ascii=False) + "\n")
            try:
                steps, current = define.write(root, upto, current, in_order=True)  # one index and check, below
            except define.DefineError as e:
                print(f"confirm: {p.name}: {e}. The kinds above it were written; fix row {i + 1}, then show and confirm again.")
                return 2
            conflicts = [x for x in steps if x.action is define.Action.CONFLICT]
            for x in conflicts:
                print(f"  conflict {x.path}: {x.note}")
            if conflicts:
                print(f"confirm: {p.name} not written: a file above is not define's to replace.")
                return 1
            print(f"  define {p.name} for `{row.glob}`, from {answers.relative_to(root).as_posix()}")
        elif not bound:
            _write(manifest, _add_row(manifest.read_text(encoding="utf-8"), row.glob, p.name))
            current = dataclasses.replace(current, collections=current.collections + (Collection(row.glob, p.name),))
            print(f"  bind `{row.glob}` to {f'{p.existing} kind ' if p.existing else ''}{p.name}")
    step, report = define.reindex(root, manifest)
    if step.action is define.Action.WRITE:
        print(f"  write {step.path}")
    got = {(v.file, v.rule_id) for v in report.violations}
    want = {(v.file, v.rule_id) for v in s.violations}
    print(f"confirm: draft {draft.id}: {len(s.planned)} kinds. check: {len(report.violations)} violations in {len({v.file for v in report.violations})} files"
          + (", as the draft showed." if got == want else f"; the draft showed {len(s.violations)}."))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="map", description="Propose kinds for a host's markdown files, then write them once the owner confirms.")
    parser.add_argument("command", choices=("propose", "show", "confirm"))
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--draft", help="confirm: the draft id show printed, which the owner said yes to")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        print(f"map: {args.root} is not a folder", file=sys.stderr)
        return 2
    try:
        if args.command == "confirm":
            if not args.draft:
                print("map: confirm needs --draft, the id show printed", file=sys.stderr)
                return 2
            return confirm(root, args.draft)
        s, text = (propose if args.command == "propose" else show)(root)
    except (DraftError, define.DefineError) as e:
        print(f"map: {e}. Nothing was written.", file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
