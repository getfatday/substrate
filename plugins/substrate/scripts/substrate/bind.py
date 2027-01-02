"""Load the manifest and kind definitions, then bind each markdown and TSV file to a kind.

A file binds to the kind of the first collection glob that matches its path and whose kind reads
its format: a markdown kind reads `.md` files, a tsv kind `.tsv` files. Failing that, a markdown
file binds to the kind its discriminator frontmatter key names. Failing that, it is unbound and
nothing checks it.
"""
from __future__ import annotations

import posixpath
import re
from collections.abc import Container, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

from . import harness, parse, provenance, validate
from .adapter import NoAnswer, Said
from .files import LINK, Files, ignored
from .git import Git
from .model import (
    ANY_KIND,
    BUILTIN,
    CAPS,
    NESTED,
    KIND,
    MANIFEST,
    SCHEMA_VERSION,
    TEXT_KINDS,
    WORKFLOW_KINDS,
    CONDITION,
    EVENTS,
    Binding,
    Bound,
    Caps,
    Child,
    Collection,
    Field,
    FieldType,
    Format,
    Hook,
    HookKind,
    Instance,
    Kind,
    Lifecycle,
    Logic,
    LogicError,
    Manifest,
    Mode,
    Note,
    OpHook,
    OpPosition,
    Operation,
    Phase,
    Record,
    Role,
    Override,
    Scoped,
    Section,
    Source,
    Subscription,
    Violation,
)

HOME = ".substrate/"  # Substrate's own folder in a host, as materialize.py writes it
SUFFIXES = tuple(f.suffix for f in Format)  # of the files a kind can read
CLAUDE = ".claude/"  # Claude's folder in a host, where define writes each kind's skill and materialize the library's
PARSE_RULES = {parse.FrontmatterError: "frontmatter-invalid", parse.TableError: "table-invalid", parse.HeaderError: "table-invalid"}
PARSE_HINTS = {
    parse.FrontmatterError: "fix the frontmatter at that line (the subset is documented in scripts/substrate/parse.py), or add the path to the manifest's ignore list",
    parse.TableError: "give every row of the table the header's cell count",
    parse.HeaderError: "write the kind's columns as the header row, in that order",
}
# Columns each definition table takes: (required, optional).
COLUMNS = {
    "Fields": (("name", "type"), ("required", "source", "pattern", "target", "values", "default", "follows")),
    "Sections": (("heading",), ("required", "file", "kind")),
    "One-off skills": (("skill", "why"), ()),
    "Lifecycle": (("from", "to"), ()),
    "Hooks": (("from", "to", "hook"), ("does", "skill", "message")),
    "Children": (("name", "kind", "path"), ()),
    "Phases": (("phase", "asks"), ()),
    "Scoped": (("operation", "runs", "why"), ()),
    "Overrides": (("inherited", "why"), ()),
    "Collections": (("glob", "kind"), ("path", "typed")),
    "Kinds": (("name", "path"), ()),
    "Subscriptions": (("event", "handler", "condition"), ()),
    "Enrichment": (("setting", "value"), ()),
}
SHORT = ("condition",)  # D36: a subscription row may leave off its condition cell, which reads as `always`
LOGIC = "logic.md"  # a kind's logic file, in the folder named like the kind, beside its definition
# A logic file's headings: one item each.
LOGIC_HEADING = re.compile(r"(Operation|Before|After): *([a-z][a-z0-9]*(?:-[a-z0-9]+)*)")
FLAGS = {"yes": True, "no": False, "": False}
ELSEWHERE = re.compile(r"([\w-]+):([^:/*?.]+)")  # a row's `jira:issue`, where a glob would stand. No file a kind can read has such a path
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")  # a skill's name, as Claude Code lists it
# What a kind can declare that a rule must check: (rule, the names it applies to, the claim,
# the way to drop it). A kind that declares one without listing the rule would pass every
# instance unchecked, so it fails to load instead.
CHECKED_BY = (
    ("field-required", lambda k: [f.name for f in k.fields if f.required], "field `{}` is required", "make `{}` optional"),
    ("section-required", lambda k: [s.heading for s in k.sections if s.required], "section `{}` is required", "make `{}` optional"),
    ("status-transition", lambda k: [k.lifecycle.field] if k.lifecycle else [], "`{}` has a lifecycle", "remove the `## Lifecycle` table"),
    ("lines-max", lambda k: [k.lines_max] if k.lines_max is not None else [], "`lines-max` is {}", "remove the `lines-max` line"),
)


def glob_regex(glob: str) -> re.Pattern[str]:
    """Compile a path glob: `**` spans folders, `*` and `?` stay inside one folder."""
    if not glob or glob.startswith("/"):
        raise ValueError(f"glob `{glob}` must be a non-empty path relative to the root")
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i) and (i == 0 or glob[i - 1] == "/"):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i) and i + 2 == len(glob) and (i == 0 or glob[i - 1] == "/"):
            out.append(".*")
            i += 2
        elif glob.startswith("**", i):
            raise ValueError(f"glob `{glob}`: `**` must be a whole path segment")
        else:
            out.append({"*": "[^/]*", "?": "[^/]"}.get(glob[i], re.escape(glob[i])))
            i += 1
    return re.compile("".join(out))


def placed_by(glob: str, path: str) -> bool:
    """Whether every file a placement path names, whatever its fields hold, is one the glob binds:
    the path with each `{field}` as one folder-free word matches it."""
    sample = re.sub(r"\{[^{}/]+\}", "x", path)
    return not re.search(r"[{}]", sample) and glob_regex(glob).fullmatch(sample) is not None


def beside(manifest: Path, name: str) -> Path:
    """The file or folder `name` beside a manifest: `manifest.md` gives `name`, `x.manifest.md` gives `x.name`."""
    return manifest.with_name(manifest.name.removesuffix("manifest.md") + name)


def display(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def instance(path: Path, root: Path, kind: Kind, doc: parse.Document) -> Instance:
    """Raises parse.TableError when a table the kind reads is malformed."""
    prose, at = _unstamped(doc.prose, path), display(path, root)
    return Instance(
        path=at,
        file=path,
        kind=kind.name,
        fields=parse.extract(kind.fields, doc) | {f.name: given for f in kind.fields if f.source is Source.PATH and (given := f.given(at))},
        frontmatter=doc.frontmatter or {},
        sections=doc.sections,
        prose=prose,
        lines=doc.lines - (prose != doc.prose),  # the stamp is one line, and says nothing the body holds
        loose=doc.loose,
    )


def tsv_instance(path: Path, root: Path, kind: Kind, tsv: parse.Tsv) -> Instance:
    """A tsv kind's file, one record per row. Raises parse.TableError when its header is not the
    kind's columns, each named once, in order."""
    columns = tuple(f.name for f in kind.fields)
    if tsv.header != columns:
        raise parse.HeaderError(1, f"the header is `{', '.join(tsv.header)}`; {kind.name} reads the columns `{', '.join(columns)}`, in that order")
    rows = tuple(Record(line, dict(zip(columns, cells))) for line, cells in tsv.rows)
    return Instance(path=display(path, root), file=path, kind=kind.name, fields={}, frontmatter={}, sections=(), prose="", rows=rows)


def reads(kind: Kind | None, path: str) -> bool:
    """Whether a collection of `kind` can bind `path`: the file is in the kind's format. A kind that
    did not load is read as markdown."""
    return path.endswith((kind.format if kind else Format.MARKDOWN).suffix)


def _unstamped(prose: str, path: Path) -> str:
    """The prose without Substrate's provenance line, which says where the file came from, not what it holds."""
    try:
        return provenance.split(prose, path)[0]
    except provenance.StampError:
        return prose


def _parse_violation(path: str, e: parse.ParseError) -> Violation:
    return Violation(path, PARSE_RULES[type(e)], str(e), PARSE_HINTS[type(e)])


def read(path: Path, root: Path, kind: Kind, text: str | None = None) -> tuple[Instance | None, list[Violation]]:
    try:
        if kind.format is Format.TSV:
            return tsv_instance(path, root, kind, parse.read_tsv(path) if text is None else parse.parse_tsv(text)), []
        return instance(path, root, kind, parse.read_document(path) if text is None else parse.parse_document(text)), []
    except parse.ParseError as e:
        return None, [_parse_violation(display(path, root), e)]


def _columns(rows: list[dict[str, str]], table: str) -> str | None:
    required, optional = COLUMNS[table]
    have = set(rows[0]) if rows else set(required)
    missing = [c for c in required if c not in have]
    unknown = sorted(have - set(required) - set(optional))
    if missing:
        return f"table `{table}` lacks the column `{missing[0]}`"
    if unknown:
        return f"table `{table}` has an unknown column `{unknown[0]}`"
    return None


def load_manifest(path: Path, root: Path, text: str | None = None, pending: Container[str] = ()) -> tuple[Manifest | None, list[Violation]]:
    """The manifest, or None with the violations that stop the run. `text`, when given, is read in
    place of the file's, as a run that has yet to write it does, and `pending` holds the host paths
    such a run is about to write, which count as files a Kinds row may point at."""
    inst, out = read(path, root, MANIFEST, text)
    if inst is None:
        return None, out
    out = validate.validate([inst], validate.Context.of(dict(BUILTIN), [], ""))
    if out:
        return None, out

    def bad(message: str, hint: str = "fix the manifest") -> tuple[None, list[Violation]]:
        return None, [Violation(inst.path, "manifest-invalid", message, hint)]

    f = inst.fields
    if f["schema-version"] != SCHEMA_VERSION:
        older = isinstance(f["schema-version"], int) and f["schema-version"] < SCHEMA_VERSION
        hint = f"run Substrate's upgrade on this repository: it migrates the host's files to schema {SCHEMA_VERSION}" if older else "check it with the Substrate that wrote it, or upgrade Substrate"
        return bad(f"schema-version is {f['schema-version']}; this Substrate reads {SCHEMA_VERSION}", hint)
    for table in ("Collections", "Kinds"):
        problem = _columns(f[table.lower()], table)
        if problem:
            return bad(problem)
    host = f.get("name", "")
    if host and not NAME.fullmatch(host):
        return bad(f"`name` is `{host}`; the host's router skill takes it, so it must be kebab case, such as vault")
    one_offs = None
    if "one-off skills" in f:
        problem = _columns(f["one-off skills"], "One-off skills")
        if problem:
            return bad(problem)
        one_offs = {row["skill"]: row["why"] for row in f["one-off skills"]}
        bare = next((s for s, why in one_offs.items() if not why), None)
        if bare:
            return bad(f"one-off skill `{bare}` gives no reason")
    kinds: dict[str, Path] = {}
    for row in f["kinds"]:
        name, file = row["name"], (path.parent / row["path"]).resolve()
        if name in BUILTIN or name in kinds or name == ANY_KIND:
            return bad(f"kind `{name}` is built in or registered twice" if name != ANY_KIND else f"kind `{ANY_KIND}` names a link to a file of any kind, so no kind takes it")
        if not file.is_file() and display(file, root) not in pending:
            return bad(f"kind `{name}` points at `{row['path']}`, which does not exist beside the manifest")
        kinds[name] = file
    for row in f["collections"]:
        if row.get("typed", "") not in FLAGS:
            return bad(f"collection `{row['glob']}`: `typed` is `{row['typed']}`, and it takes yes, no or nothing")
    bound = tuple(Bound(*m.groups(), row["kind"]) for row in f["collections"] if (m := ELSEWHERE.fullmatch(row["glob"])))
    twice = next((b for n, b in enumerate(bound) if str(b) in map(str, bound[:n])), None)
    if twice:
        return bad(f"`{twice}` has two rows, and a thing in another system is of one type")
    placing = next((row for row in f["collections"] if ELSEWHERE.fullmatch(row["glob"]) and (row.get("path") or row.get("typed"))), None)
    if placing:
        return bad(f"collection `{placing['glob']}` is in another system, where nothing is written, so it takes no `path` and no `typed`")
    collections = tuple(Collection(row["glob"], row["kind"], row.get("path", ""), FLAGS[row.get("typed", "")]) for row in f["collections"] if not ELSEWHERE.fullmatch(row["glob"]))
    for glob in [c.glob for c in collections] + list(f.get("ignore", [])):
        try:
            glob_regex(glob)
        except ValueError as e:
            return bad(str(e))
    for c in collections:
        if c.path and not placed_by(c.glob, c.path):
            return bad(f"collection `{c.glob}`: its path `{c.path}` places files its glob does not bind")
    for where, kind in [*((c.glob, c.kind) for c in collections), *((b, b.kind) for b in bound)]:
        if kind not in kinds and kind != KIND.name:
            return bad(f"collection `{where}` names `{kind}`, which the Kinds table does not register")
    targets = tuple((path.parent / t).resolve() for t in f.get("targets", []))
    if targets and harness.KIND not in kinds:
        return bad(f"`targets` names adapters, but the Kinds table does not register `{harness.KIND}`")
    missing = [t for t, file in zip(f.get("targets", []), targets) if not file.is_file()]
    if missing:
        return bad(f"target `{missing[0]}` does not exist beside the manifest")
    also = tuple((path.parent / a).resolve() for a in f.get("also", []))
    for given, file in zip(f.get("also", []), also):
        if not (file.name.endswith(NESTED) and file.is_file() and file.with_name(file.name.removesuffix(NESTED)).is_dir()):
            return bad(f"`also` names `{given}`, which is no `x{NESTED}` beside a folder `x`")
    try:
        caps = Caps(**{attr: f[key] for key, attr in CAPS.items() if key in f})
    except ValueError as e:
        return bad(str(e))
    return Manifest(path, f["discriminator"], collections, tuple(f.get("ignore", [])), kinds, f.get("budget"), targets, host, caps, one_offs, bound, also), []


def load_targets(manifest: Manifest, root: Path, kinds: dict[str, Kind], instances: list[Instance]) -> tuple[list[Instance], list[Violation]]:
    """Each target adapter the scan did not already bind, read as an instance of the adapter kind."""
    kind = kinds.get(harness.KIND)
    bound = {i.file for i in instances}
    out: list[Instance] = []
    found: list[Violation] = []
    for file in manifest.targets if kind else ():
        if file not in bound:
            inst, vs = read(file, root, kind)
            out += [inst] if inst else []
            found += vs
    return out, found


def _field_from(row: dict[str, str], format: Format = Format.MARKDOWN) -> Field:
    """Raises ValueError with a message for the kind author. A tsv kind's field is a column."""
    name = row["name"]
    try:
        type_ = FieldType(row["type"])
    except ValueError:
        raise ValueError(f"field `{name}`: unknown type `{row['type']}`; use one of {', '.join(t.value for t in FieldType)}") from None
    if format is Format.TSV and row.get("source", "") not in ("", Source.COLUMN.value):
        raise ValueError(f"field `{name}`: a tsv kind's fields are its columns; leave `source` empty or write column")
    try:
        source = Source(row.get("source") or (Source.COLUMN.value if format is Format.TSV else Source.FRONTMATTER.value))
    except ValueError:
        raise ValueError(f"field `{name}`: unknown source `{row['source']}`; use one of {', '.join(s.value for s in Source)}") from None
    for flag in ("required", "follows"):
        if row.get(flag, "") not in FLAGS:
            raise ValueError(f"field `{name}`: {flag} is `{row[flag]}`; write yes or no")
    target = row.get("target", "")  # may name a kind not defined yet (D5): a value then resolves to nothing
    values = tuple(v.strip() for v in row.get("values", "").split(",") if v.strip())
    default = parse.parse_frontmatter(f"d: {row['default']}")["d"] if row.get("default") else None
    field = Field(name, type_, FLAGS[row.get("required", "")], source, row.get("pattern", ""), target, values, default, FLAGS[row.get("follows", "")])
    if default is not None and not validate.TYPE_CHECKS[type_](default, field):
        raise ValueError(f"field `{name}`: default {default!r} is not a {type_.value}")
    return field


class WrongSchema(ValueError):
    """A kind names a schema its host is not at."""


def _flag(row: dict[str, str], what: str) -> bool:
    if row.get("required", "") not in FLAGS:
        raise ValueError(f"{what}: required is `{row['required']}`; write yes or no")
    return FLAGS[row.get("required", "")]


def _hook_from(row: dict[str, str]) -> Hook:
    try:
        kind = HookKind(row["hook"])
    except ValueError:
        raise ValueError(f"hook on `{row['from']} -> {row['to']}`: hook `{row['hook']}` is not one of {', '.join(h.value for h in HookKind)}") from None
    return Hook(row["from"], row["to"], kind, row.get("does", ""), row.get("skill", ""), row.get("message", ""))


def _kind_from(name: str, inst: Instance, kinds: set[str], logic: Logic = Logic()) -> Kind:
    """Raises ValueError with a message for the kind author, and LogicError for its logic file's."""
    f = inst.fields
    if f["name"] != name:
        raise ValueError(f"the file names the kind `{f['name']}`, the manifest registers it as `{name}`")
    if f.get("schema-version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise WrongSchema(f"the kind is written in schema {f['schema-version']}; this host is at {SCHEMA_VERSION}")
    unknown = [r for r in f["rules"] if r not in validate.RULES]
    if unknown:
        raise ValueError(f"rule `{unknown[0]}` is not in the validator's registry")
    bundle = tuple(p.rstrip("/") for p in f.get("bundle", []))
    if any(not re.fullmatch(r"[\w.-]+", p) for p in bundle):
        raise ValueError("each bundle entry is one folder name, such as scripts/")
    for table in ("Fields", "Sections", "Lifecycle", "Hooks", "Children", "Phases", "Scoped", "Overrides"):
        problem = _columns(f.get(table.lower(), []), table)
        if problem:
            raise ValueError(problem)
    format = Format(f["format"])
    try:
        fields = tuple(_field_from(row, format) for row in f.get("fields", []))
    except parse.FrontmatterError as e:
        raise ValueError(f"a default is outside the frontmatter subset: {e}") from None
    sections = tuple(Section(row["heading"], _flag(row, f"section `{row['heading']}`"), row.get("file", ""), row.get("kind", "")) for row in f.get("sections", []))
    for s in sections:
        if s.kind and s.kind not in kinds:
            raise ValueError(f"section `{s.heading}`: the facet's kind `{s.kind}` is not a registered kind")
    children = tuple(Child(row["name"], row["kind"], row["path"]) for row in f.get("children", []))  # a child's kind may be defined later (D5)
    for group, names in (("field", [x.name for x in fields]), ("section", [s.heading for s in sections])):
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"{group} `{dupes[0]}` is declared twice")
    moves = tuple((row["from"] or None, row["to"]) for row in f.get("lifecycle", []))
    if "status-field" in f and not moves:
        raise ValueError("`status-field` names the lifecycle's field, but there is no `## Lifecycle` table")
    lines_max = f.get("lines-max")
    if lines_max is not None and lines_max < 1:
        raise ValueError(f"`lines-max` is {lines_max}; give a whole number of lines, 1 or more")
    triggers = tuple(f.get("triggers", []))
    bad = next((t for t in triggers if not t.strip() or "," in t), None)
    if bad is not None:
        raise ValueError(f"trigger `{bad}` must be a word or phrase without a comma")
    keys = [validate.key(t) for t in triggers]
    twice = next((t for t, k in zip(triggers, keys) if keys.count(k) > 1), None)
    if twice is not None:
        raise ValueError(f"trigger `{twice}` is listed twice")
    return Kind(
        name=name,
        description=f["description"],
        why=f.get("why", ""),
        display=f.get("display", ""),
        fields=fields,
        sections=sections,
        bundle=bundle,
        rules=tuple(f["rules"]),
        extends=f.get("extends"),
        role=Role(f["role"]) if "role" in f else None,
        visible=f["visible"],
        lifecycle=Lifecycle(f.get("status-field", "status"), moves) if moves else None,
        triggers=triggers,
        schema_version=f.get("schema-version"),
        mode=Mode.read(f["mode"]),
        phases=tuple(Phase(row["phase"], row["asks"]) for row in f.get("phases", [])),
        hooks=tuple(_hook_from(row) for row in f.get("hooks", [])),
        scoped=tuple(Scoped(row["operation"], row["runs"], row["why"]) for row in f.get("scoped", [])),
        overrides=tuple(Override(row["inherited"], row["why"]) for row in f.get("overrides", [])),
        children=children,
        logic=logic,
        format=format,
        lines_max=lines_max,
    )


def logic_file(definition: Path) -> Path:
    """Where a kind's logic file sits: `<name>/logic.md` beside its definition `<name>.md`."""
    return definition.with_suffix("") / LOGIC


def read_logic(path: Path) -> Logic:
    """A kind's logic file, read at the boundary. Each `##` heading declares one item:
    `Operation: <name>`, `Before: <operation>` or `After: <operation>` with its instructions under it,
    or the `Subscriptions` or `Enrichment` table. Any other heading is kept in `ignored`, for a
    warning: it declares nothing. Raises LogicError, or parse.ParseError."""
    doc = parse.read_document(path)
    lines = doc.prose.split("\n")
    raw = path.read_text(encoding="utf-8").removeprefix("\ufeff").split("\n")
    offset = doc.body_line - 1  # the frontmatter's lines above the body
    starts = [n for n, line in enumerate(lines) if parse.H2.fullmatch(line)]
    operations: list[Operation] = []
    hooks: list[OpHook] = []
    subscriptions: tuple[Subscription, ...] = ()
    enrichment: dict[str, str] | None = None  # None: no `## Enrichment` heading
    ignored: list[str] = []  # headings that declare nothing: warned of, not refused
    for i, n in enumerate(starts):
        heading = parse.H2.fullmatch(lines[n]).group(1)
        end = starts[i + 1] if i + 1 < len(starts) else len(lines)
        text = "\n".join(raw[offset + n + 1 : offset + end]).strip("\n")
        item = LOGIC_HEADING.fullmatch(heading)
        if item and item[1] == "Operation":
            operations.append(Operation(item[2], text))
        elif item:
            hooks.append(OpHook(OpPosition(item[1].lower()), item[2], text))
        elif heading == "Subscriptions":
            header = next((h for h in range(n + 1, end - 1) if lines[h].lstrip().startswith("|") and parse.DELIMITER.fullmatch(lines[h + 1].strip())), n)
            subscriptions = _subscriptions(doc.table(heading, SHORT) or [], doc.body_line + header + 2)
        elif heading == "Enrichment":
            rows = doc.table(heading) or []
            problem = _columns(rows, heading) if rows else None
            if problem:
                raise LogicError(problem)
            enrichment = {} if enrichment is None else enrichment
            for row in rows:
                if row["setting"] in enrichment:
                    raise LogicError(f"enrichment setting `{row['setting']}` is listed twice")
                enrichment[row["setting"]] = row["value"]
        else:
            ignored.append(heading)
    logic = Logic(tuple(operations), tuple(hooks), subscriptions, enrichment, tuple(ignored))
    if logic.empty:
        raise LogicError("it declares no operation, hook, subscription or enrichment setting; remove the file or add one")
    return logic


def _subscriptions(rows: list[dict[str, str]], first: int) -> tuple[Subscription, ...]:
    """The table's rows, the first at file line `first`. An empty or missing condition is `always`."""
    problem = _columns(rows, "Subscriptions") if rows else None
    if problem:
        raise LogicError(problem)
    out = []
    for n, row in enumerate(rows, 1):
        where = f"line {first + n - 1}: subscription row {n}"
        if row["event"] not in EVENTS:
            raise LogicError(f"{where}: unknown event `{row['event']}`; the events are {', '.join(EVENTS)}")
        condition = row["condition"] or "always"
        if not CONDITION.fullmatch(condition):
            raise LogicError(f"{where}: the condition `{condition}` is not one of those allowed: always, `<field> == <value>`, `<field> != <value>` or `<field> in {{<value>, ...}}`")
        if not NAME.fullmatch(row["handler"]):
            raise LogicError(f"{where}: the handler `{row['handler']}` must be an operation's name in kebab case")
        out.append(Subscription(row["event"], row["handler"], condition))
    return tuple(out)


def _placement(kind: Kind, kinds: dict[str, Kind]) -> str | None:
    """The first placeholder of a child's path that names no field of the child's kind."""
    for c in kind.children:
        child = kinds.get(c.kind)
        missing = next((k for k in c.key if child is not None and child.field(k) is None), None)
        if missing is not None:
            return f"child `{c.name}`: `{{{missing}}}` is not a field of {c.kind}"
    return None




def _relaxations(parent: Kind, child: Kind) -> list[tuple[str, str]]:
    """Each way the child's own schema loosens its parent's (D122), as (what it changes, how): what
    an `## Overrides` row names, `field <name>`, `section <heading>`, `lifecycle` or `lines-max`.
    An extension may add fields, sections, enum values, rules and moves into or out of a new
    state. Unless it declares the change, it keeps every check of its base: a required field or
    section stays required, a field keeps its type, source, pattern and target, an enum keeps
    every value, the base's moves stay and none joins two of its states, and `lines-max` may only
    fall. Rules and hooks are joined in _merge, so neither can be dropped."""
    out = []
    for f in child.fields:
        base = parent.field(f.name)
        if base is None:
            continue
        key = f"field {f.name}"
        if base.required and not f.required:
            out.append((key, f"field `{f.name}` is required in `{parent.name}`, and this kind makes it optional"))
        for attr in ("type", "source", "pattern", "target"):
            was = getattr(base, attr)
            if was != getattr(f, attr):
                out.append((key, f"field `{f.name}` changes its {attr} from `{getattr(was, 'value', was)}`"))
        dropped = [v for v in base.values if v not in f.values]
        if dropped:
            out.append((key, f"field `{f.name}` drops the value{'s' if len(dropped) > 1 else ''} {', '.join(f'`{v}`' for v in dropped)}"))
    for sec in child.sections:
        base = next((x for x in parent.sections if x.heading == sec.heading), None)
        if base is not None and base.required and not sec.required:
            out.append((f"section {sec.heading}", f"section `{sec.heading}` is required in `{parent.name}`, and this kind makes it optional"))
    if parent.lifecycle and child.lifecycle:
        if child.lifecycle.field != parent.lifecycle.field:
            out.append(("lifecycle", f"the lifecycle moves `{child.lifecycle.field}`, not `{parent.lifecycle.field}`"))
        states = {s for move in parent.lifecycle.moves for s in move if s is not None}
        for frm, to in parent.lifecycle.moves:
            if (frm, to) not in child.lifecycle.moves:
                out.append(("lifecycle", f"the lifecycle drops the move {frm or 'start'} -> {to}"))
        for frm, to in child.lifecycle.moves:
            if (frm, to) not in parent.lifecycle.moves and to in states and (frm is None or frm in states):
                out.append(("lifecycle", f"the lifecycle adds the move {frm or 'start'} -> {to}, between two of `{parent.name}`'s states"))
    if parent.lines_max is not None and child.lines_max is not None and child.lines_max > parent.lines_max:
        out.append(("lines-max", f"`lines-max` rises from {parent.lines_max} to {child.lines_max}"))
    return out


def _inheritable(parent: Kind) -> set[str]:
    """Everything of `parent` an `## Overrides` row may name."""
    return {f"field {f.name}" for f in parent.fields} | {f"section {s.heading}" for s in parent.sections} | ({"lifecycle"} if parent.lifecycle else set()) | ({"lines-max"} if parent.lines_max is not None else set())


def _merge(parent: Kind, child: Kind) -> Kind:
    """The child's schema laid over its parent's: same-named fields and sections are replaced.
    Raises ValueError when the child loosens its parent where no `## Overrides` row says so, or a
    row names nothing the parent holds (D129)."""
    stray = [o.inherited for o in child.overrides if o.inherited not in _inheritable(parent)]
    if stray:
        raise ValueError(f"its Overrides table names {', '.join(f'`{x}`' for x in stray)}, which `{parent.name}` does not hold. A row names `field <name>`, `section <heading>`, `lifecycle` or `lines-max` of the kind it extends")
    declared = {o.inherited for o in child.overrides}
    loosened = [how for what, how in _relaxations(parent, child) if what not in declared]
    if loosened:
        raise ValueError(f"it extends `{parent.name}` and loosens it: {'; '.join(loosened)}. An extension may add to the kind it extends, never relax it, unless an `## Overrides` row names what it changes and why")
    def over(base: tuple, own: tuple, key: str) -> tuple:
        mine = {getattr(x, key) for x in own}
        return tuple(x for x in base if getattr(x, key) not in mine) + own

    return replace(
        child,
        fields=over(parent.fields, child.fields, "name"),
        sections=over(parent.sections, child.sections, "heading"),
        bundle=tuple(dict.fromkeys(parent.bundle + child.bundle)),
        rules=tuple(dict.fromkeys(parent.rules + child.rules)),
        role=child.role or parent.role,
        ancestors=(parent.name,) + parent.ancestors,
        lifecycle=child.lifecycle or parent.lifecycle,
        hooks=child.hooks + parent.hooks,
        scoped=over(parent.scoped, child.scoped, "operation"),
        children=over(parent.children, child.children, "name"),
        lines_max=parent.lines_max if child.lines_max is None else child.lines_max,
        logic=_inherited(parent.logic, child.logic),
    )


def _inherited(parent: Logic, child: Logic) -> Logic:
    """The child's logic over its parent's (D129): an operation of the same name is the child's,
    its own hooks run before the ones it inherits, subscriptions join, and its enrichment
    settings replace the parent's one by one."""
    own = {o.name for o in child.operations}
    enrichment = None if parent.enrichment is None and child.enrichment is None else {**(parent.enrichment or {}), **(child.enrichment or {})}
    return Logic(
        operations=tuple(o for o in parent.operations if o.name not in own) + child.operations,
        hooks=child.hooks + parent.hooks,
        subscriptions=tuple(dict.fromkeys(child.subscriptions + parent.subscriptions)),
        enrichment=enrichment,
        ignored=child.ignored,
    )


def _unchecked(kind: Kind) -> tuple[str, str] | None:
    """(message, fix hint) for the first declaration no listed rule checks.

    Run on the merged kind, since a kind inherits its parent's rules and required fields.
    """
    for rule, declared, claim, undo in CHECKED_BY:
        names = declared(kind)
        if names and rule not in kind.rules:
            return f"{claim.format(names[0])}, but the kind does not list {rule}", f"add {rule} to rules, or {undo.format(names[0])}"
    if "lines-max" in kind.rules and kind.lines_max is None:
        return "the kind lists lines-max but sets no `lines-max`", "add a `lines-max` line with the most lines the body may run, or remove lines-max from rules"
    return None


def load_kinds(manifest: Manifest, root: Path, texts: Mapping[str, str] = MappingProxyType({})) -> tuple[dict[str, Kind], list[Instance], list[Violation]]:
    """Each kind the manifest registers, flattened through `extends`, and the definition files read.
    `texts` holds definitions by host path, read in place of the disk's, as a run that has yet to write them does."""
    out: list[Violation] = []
    docs: dict[str, Instance] = {}
    for name, path in manifest.kinds.items():
        inst, vs = read(path, root, KIND, texts.get(display(path, root)))
        out += vs
        if inst is not None:
            docs[name] = inst
    ctx = validate.Context.of(dict(BUILTIN), docs.values(), "")
    own: dict[str, Kind] = {}
    logic_at: dict[str, str] = {}
    for name, inst in docs.items():
        vs = validate.validate([inst], ctx)
        if not vs:
            logic_path = logic_file(manifest.kinds[name])
            logic_at[name] = display(logic_path, root)
            try:
                logic = read_logic(logic_path) if logic_path.is_file() else Logic()
                own[name] = _kind_from(name, inst, set(manifest.kinds) | {KIND.name}, logic)
            except parse.ParseError as e:
                vs = [_parse_violation(logic_at[name], e)]
            except LogicError as e:
                vs = [Violation(logic_at[name], "kind-invalid", str(e), "fix the kind's logic file")]
            except WrongSchema as e:
                vs = [Violation(inst.path, "kind-invalid", str(e), f"run Substrate's upgrade on this repository, which moves its kinds to schema {SCHEMA_VERSION}, or remove the kind's `schema-version` line")]
            except ValueError as e:
                vs = [Violation(inst.path, "kind-invalid", str(e), "fix the kind definition")]
        out += vs

    flat: dict[str, Kind | None] = {}

    def resolve(name: str, chain: tuple[str, ...]) -> Kind | None:
        """The kind with its ancestors merged in, or None when it or an ancestor is broken."""
        if name in flat:
            return flat[name]
        kind = own.get(name)
        if kind is not None and kind.extends in chain + (name,):
            out.append(Violation(docs[name].path, "kind-invalid", f"`extends` loops back to `{name}`", "break the extends cycle"))
            kind = None
        elif kind is not None and kind.extends:
            parent = resolve(kind.extends, chain + (name,))
            try:
                kind = parent and _merge(parent, kind)
            except LogicError as e:
                out.append(Violation(logic_at[name], "kind-invalid", str(e), "fix the kind's logic file"))
                kind = None
            except ValueError as e:  # the merged schema no longer fits the lifecycle
                out.append(Violation(docs[name].path, "kind-invalid", str(e), "fix the kind definition"))
                kind = None
        base = kind and kind.field("extends")
        problem = kind and _unchecked(kind)
        if problem:
            out.append(Violation(docs[name].path, "kind-invalid", *problem))
            kind = None
        elif kind is not None and kind.role is Role.OVERLAY and (base is None or base.type is not FieldType.LINK):
            out.append(Violation(docs[name].path, "kind-invalid", "an overlay kind needs an `extends` link field", "declare a field `extends` of type link"))
            kind = None
        flat[name] = kind
        return kind

    for name in own:
        resolve(name, ())
    loaded = {n: k for n, k in flat.items() if k}
    for name, kind in list(loaded.items()):
        problem = _placement(kind, loaded)
        if problem:
            out.append(Violation(docs[name].path, "kind-invalid", problem, "fix the kind definition"))
            del loaded[name]
    manifest_file = display(manifest.path, root)
    for c in manifest.collections:
        kind = loaded.get(c.kind)
        missing = next((k for k in c.key if kind is not None and kind.field(k) is None), None)
        if missing is not None:
            out.append(Violation(manifest_file, "manifest-invalid", f"collection `{c.glob}`: `{{{missing}}}` is not a field of {c.kind}", f"name a field of {c.kind} in the path, or declare `{missing}`"))
    return loaded, list(docs.values()), out


def operations(manifest: str, kinds: Iterable[tuple[str, str]]) -> frozenset[str]:
    """The folders that hold define's operations, each ending in `/`. No file in one is an instance.

    define writes a kind to `kinds/<name>.md` beside the manifest and the guidance an agent reads
    to work on one instance (create.md, edit.md, ...) to `kinds/<name>/` (define.py). A host glob
    such as `**/<name>/*.md` reaches that folder too. `manifest` is the manifest's path and `kinds`
    holds each kind's name and definition, all relative to the root.
    """
    home = posixpath.dirname(manifest)
    out = set()
    for name, definition in kinds:
        folder = posixpath.join(home, "kinds", name)
        if posixpath.normpath(definition) == folder + ".md":
            out.add(folder + "/")
    return frozenset(out)


def _may_name(file: Path, key: str) -> bool:
    """Whether frontmatter that did not parse could still hold `key`, and so bind the file to a kind.

    An over-estimate, so a file that would bind is never let through: `key` before a `:`
    anywhere in the block, quoted or not, with bytes that are not UTF-8 replaced, and anywhere
    in the file when the block never closes.
    """
    lines = file.read_bytes().decode("utf-8", "replace").removeprefix("\ufeff").split("\n")
    if lines[0] != "---":
        return False  # no frontmatter, as parse.split_frontmatter reads it
    end = next((j for j in range(1, len(lines)) if lines[j].rstrip(" ") == "---"), len(lines))
    return re.search(rf"(?<![\w-])['\"]?{re.escape(key)}['\"]?[ \t]*:", "\n".join(lines[1:end])) is not None


def _folder(path: str) -> str:
    return path[: path.rfind("/") + 1]


def binds(rx: re.Pattern[str], glob: str, path: str) -> bool:
    """Whether a collection binds `path`, keeping host globs out of the folders Substrate writes.

    A file in Substrate's own folder binds only through a glob that names that folder: the map's
    draft view, the rendered library and the kinds' operations are not the host's. A file in
    Claude's folder binds through a glob that names that folder or the file itself, such as
    `**/SKILL.md`: define writes each kind's skill there, and a glob such as `**/*.md` or
    `**/prd/*.md` is about the host's documents, not a skill named `prd`.
    """
    if rx.fullmatch(path) is None:
        return False
    if path.startswith(HOME):
        return glob.startswith(HOME)
    return not path.startswith(CLAUDE) or glob.startswith(CLAUDE) or glob.rsplit("/", 1)[-1] == path.rsplit("/", 1)[-1]


def placed(manifest: Manifest, path: str) -> bool:
    """Whether one of the manifest's collections binds `path`, or its ignore list drops it or a folder above it."""
    return any(binds(glob_regex(c.glob), c.glob, path) for c in manifest.collections) or ignored(path, [glob_regex(g) for g in manifest.ignore])


def bind(path: str, frontmatter: dict[str, object] | None, discriminator: str, collections: list[tuple[re.Pattern[str], Collection]]) -> Binding | None:
    value = None if path.startswith(HOME) else (frontmatter or {}).get(discriminator)
    for rx, c in collections:
        if binds(rx, c.glob, path) and (not c.typed or value == c.kind):
            return Binding(path, c.kind, c)
    return None if value is None else Binding(path, str(value), None)


def can_name(value: str, kinds: Container[str]) -> bool:
    """Whether a file's `type:` value can name a kind: it is written as a kind's name is, or spells
    one of `kinds` another way, as `Decision Record` does. Any other value, such as `Field Report`,
    is the file's own use of the key, and asks for no kind (D212)."""
    return NAME.fullmatch(value) is not None or validate.key(value) in kinds


def scan(root: Path, manifest: Manifest, kinds: dict[str, Kind], skip: set[Path], notes: list[Note] | None = None) -> tuple[list[Instance], list[Violation], list[Collection]]:
    """Bind and read every markdown and TSV file under the root. `skip` holds the definition files.

    Also returns the collections whose glob matches no file, for unmatched() to judge. A
    collection whose every match an earlier one binds is a violation here, whatever its kind.
    A broken symbolic link that a collection binds goes to `notes`, not to the violations: in the
    copy of the index that `check --staged` reads, a link to a file git does not hold is broken too.
    """
    collections = [(glob_regex(c.glob), c) for c in manifest.collections]
    matched: set[Collection] = set()
    instances: list[Instance] = []
    out: list[Violation] = []
    paths: list[str] = []
    all_kinds = {**BUILTIN, **kinds}
    ops = operations(display(manifest.path, root), [(n, display(p, root)) for n, p in manifest.kinds.items()])
    there = Files(root, [glob_regex(g) for g in manifest.ignore]).list(*SUFFIXES, LINK)
    if there.said is not Said.ALL and notes is not None:
        notes.append(Note(display(manifest.path, root), f"{there.why}. What it holds is not checked"))
    for item in there.found:
        path, file = item.id, root / item.id
        if file in skip or _folder(path) in ops:
            continue
        paths.append(path)
        fit = [(rx, c) for rx, c in collections if reads(kinds.get(c.kind), path)]
        if item.type == LINK:
            binding = bind(path, None, manifest.discriminator, fit)
            if binding is not None:
                matched.add(binding.collection)
                if notes is not None:
                    notes.append(Note(path, f"it is a symbolic link to `{item.extra['to']}`, which is not there, so it is not checked"))
            continue
        if not path.endswith(Format.MARKDOWN.suffix):
            binding = next((Binding(path, c.kind, c) for rx, c in fit if binds(rx, c.glob, path)), None)
            if binding is not None:
                matched.add(binding.collection)
                try:
                    instances.append(tsv_instance(file, root, kinds[binding.kind], parse.read_tsv(file)))
                except parse.TableError as e:
                    out.append(_parse_violation(path, e))
            continue
        try:
            doc = parse.read_document(file)
        except parse.FrontmatterError as e:
            # Only a file a kind could bind fails check: an untyped collection's glob matches it, or
            # its frontmatter may name the discriminator. Dropping a collection clears the rest. A
            # typed collection binds a file only by its discriminator, so it counts only through that.
            if any(binds(rx, c.glob, path) for rx, c in fit if not c.typed) or (not path.startswith(HOME) and _may_name(file, manifest.discriminator)):
                out.append(_parse_violation(path, e))
            doc = None
        binding = bind(path, doc and doc.frontmatter, manifest.discriminator, fit)
        if binding is None:
            continue
        if binding.collection:
            matched.add(binding.collection)
        if doc is None:
            continue
        kind = all_kinds.get(binding.kind)
        if binding.kind in manifest.kinds and kind is None:
            # Its kind failed to load and has its own violation. Index the file by id alone, so
            # links to it still resolve and that violation is the only one reported.
            kind = Kind(binding.kind, "", (Field("name", FieldType.STRING),))
        elif kind is not None and kind.format is not Format.MARKDOWN:
            out.append(Violation(path, "kind-unknown", f"`{manifest.discriminator}: {binding.kind}` names a {kind.format.value} kind, which reads `{kind.format.suffix}` files, not markdown", f"name a markdown kind in `{manifest.discriminator}`, or remove it"))
            continue
        elif kind is None and not can_name(binding.kind, all_kinds):
            continue
        elif kind is None or kind is MANIFEST:
            out.append(Violation(path, "kind-unknown", f"`{manifest.discriminator}: {binding.kind}` names no registered kind", f"register `{binding.kind}` in the manifest, fix `{manifest.discriminator}`, or add the path to ignore"))
            continue
        named = None if kind.field(manifest.discriminator) else (doc.frontmatter or {}).get(manifest.discriminator)  # a field of its own names no kind
        if binding.collection and isinstance(named, str) and can_name(named, all_kinds) and named != binding.kind and (named == ANY_KIND or not kind.is_a(named)):
            # The file says one kind and its folder binds it to another (D138): it is checked as the
            # folder's kind, so say the two disagree rather than check it quietly as the wrong one.
            out.append(Violation(path, "kind-mismatch", f"`{manifest.discriminator}: {named}` names {'a kind' if named in all_kinds else 'no registered kind'}, and `{binding.collection.glob}` binds the file to `{binding.kind}`", f"set `{manifest.discriminator}: {binding.kind}`, or move the file to where `{named}` lives"))
        try:
            instances.append(instance(file, root, kind, doc))
        except parse.TableError as e:
            out.append(_parse_violation(path, e))
    empty = []
    for rx, c in collections:
        if c in matched:
            continue
        if c.typed:  # a typed collection with no file of its kind binds nothing, whatever matches its glob
            empty.append(c)
            continue
        shadowed = next((p for p in paths if binds(rx, c.glob, p) and reads(kinds.get(c.kind), p)), None)
        if shadowed is None:
            empty.append(c)
        else:
            out.append(Violation(display(manifest.path, root), "collection-unmatched", f"collection `{c.glob}` binds no file: an earlier collection binds each match, such as `{shadowed}`", "move it above the collection that binds them, or remove it"))
    return instances, out, empty


def kinds_at(root: Path, manifest: Manifest, rev: str, kinds: Mapping[str, Kind] = MappingProxyType({})) -> dict[str, str]:
    """Each kind a collection bound a file to at git revision rev, as the manifest read then, with
    its first such file. A kind's format is read from `kinds`, as it is now, and is markdown for a
    kind not there. Raises NoAnswer when git cannot read rev from the root."""
    rel = display(manifest.path, root)
    then = Git(root, rev)
    there, text = then.list(*SUFFIXES).whole(), then.get(rel)[rel].text
    try:
        f = parse.extract(MANIFEST.fields, parse.parse_document(text or ""))
        collections = [(glob_regex(row["glob"]), row["glob"], row["kind"]) for row in f.get("collections", [])]
        ignore = [glob_regex(g) for g in f.get("ignore", [])]
        ops = operations(rel, [(row["name"], posixpath.join(posixpath.dirname(rel), row["path"])) for row in f.get("kinds", [])])
    except (parse.ParseError, ValueError, KeyError, TypeError):  # no manifest then, or one that did not load
        return {}
    out: dict[str, str] = {}
    for item in there:
        if _folder(item.id) not in ops and not ignored(item.id, ignore):
            kind = next((k for rx, glob, k in collections if binds(rx, glob, item.id) and reads(kinds.get(k), item.id)), None)
            if kind is not None:
                out.setdefault(kind, item.id)
    return out


def unmatched(root: Path, manifest: Manifest, empty: list[Collection], instances: list[Instance], rev: str | None, kinds: Mapping[str, Kind] = MappingProxyType({})) -> tuple[list[Violation], list[Note]]:
    """Judge each collection whose glob matches no file.

    It is a violation when its kind has files: now, bound another way, or at git revision `rev`
    (default HEAD), as the manifest read then. The glob then misses files it should bind, to a
    typo or a move. Otherwise the kind is new, as one is between define and its first file, and
    the collection is a note. Outside git only the files now count. Its note says so when the glob
    matches files its kind, in `kinds`, cannot read, such as `.tsv` files for a markdown kind (F1
    of docs/parity/p8-plan.md). Raises NoAnswer when git cannot read a `rev` given here.
    """
    have: dict[str, str] = {}
    for i in instances:
        have.setdefault(i.kind, i.path)
    base, had, since = rev or "HEAD", {}, ""
    if any(c.kind not in have for c in empty):
        try:
            had, since = kinds_at(root, manifest, base, kinds), f" or at {base}"
        except NoAnswer:
            if rev:
                raise
    file = display(manifest.path, root)
    violations, notes = [], []
    unread = _unread(root, manifest, [c for c in empty if c.kind in kinds], kinds)
    for c in empty:
        if c.typed:  # its kind's files may sit anywhere their `type:` names it, as the plugin's did
            notes.append(Note(file, f"collection `{c.glob}` binds no file: no file under it names {c.kind}" + (f", though {c.kind} has files elsewhere, such as `{have[c.kind]}`" if c.kind in have else "")))
        elif c.kind in have and _library_default(manifest, c):  # a playbook may write one wherever the host keeps them
            notes.append(Note(file, f"collection `{c.glob}`, {c.kind}'s default folder, binds no file: {c.kind}'s files sit elsewhere, such as `{have[c.kind]}`. To keep the default out, move its glob from Collections to `ignore`, or upgrade adds it again"))
        elif c.kind not in have and c.kind in TEXT_KINDS and _library_default(manifest, c):
            continue  # its files may all have been Substrate's own, which go with the library
        elif c.kind in have or c.kind in had:
            where = f"has files elsewhere, such as `{have[c.kind]}`" if c.kind in have else f"had files at {base}, such as `{had[c.kind]}`"
            if c in unread:
                said = f"collection `{c.glob}` matches no file {c.kind} can read, though {c.kind} {where}. It matches `{unread[c]}`, and {c.kind} reads {kinds[c.kind].format.value}"
            else:
                said = f"collection `{c.glob}` matches no file, though {c.kind} {where}"
            violations.append(Violation(file, "collection-unmatched", said, "fix the glob, or remove the collection"))
        elif c in unread:
            path, kind = unread[c], kinds[c.kind]
            notes.append(Note(file, f"collection `{c.glob}` matches only files {c.kind} cannot read, such as `{path}`. {c.kind} reads {kind.format.value}, so the check passes with nothing checked; bind the files to a kind whose `format` is {Format.of(path).value}"))
        elif not _library_default(manifest, c):
            notes.append(Note(file, f"collection `{c.glob}` binds no file yet. {c.kind} has none now{since}, so it is new, and the check passes until its first file exists"))
    return violations, notes


def _library_default(manifest: Manifest, c: Collection) -> bool:
    """Whether `c` binds a kind the host takes from the library, as each default folder
    materialize writes does (D151). Its first file may be far off, so a folder with none yet is no
    news, and its files may sit where the host keeps them, named by their `type:` line."""
    return c.kind in (*WORKFLOW_KINDS, *TEXT_KINDS) and manifest.kinds.get(c.kind) == (manifest.path.parent / "kinds" / f"{c.kind}.md").resolve()


def _unread(root: Path, manifest: Manifest, collections: list[Collection], kinds: Mapping[str, Kind]) -> dict[Collection, str]:
    """Each collection whose glob matches a file in a format its kind cannot read, with the first."""
    if not collections:
        return {}
    out: dict[Collection, str] = {}
    globs = [(glob_regex(c.glob), c) for c in collections]
    for item in Files(root, [glob_regex(g) for g in manifest.ignore]).list(*SUFFIXES).found:
        for rx, c in globs:
            if c not in out and binds(rx, c.glob, item.id) and not reads(kinds[c.kind], item.id):
                out[c] = item.id
    return out
