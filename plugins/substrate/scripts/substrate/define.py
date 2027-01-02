"""`python3 -m scripts.substrate.define ANSWERS... [--root HOST] [--manifest FILE]`

Write a kind into a host from the answers of the define interview (skills/define/SKILL.md).
ANSWERS is a JSON file, and several define their kinds in turn, so a later one can link to an
earlier one:

    {
      "name": "decision-record",                       kebab case, not yet a kind of the host
      "display": "Optional: how titles name the kind, such as Decision Record.",
      "description": "One line: what one file holds.",
      "why": "Optional sentence: why the kind exists, such as what went wrong without it.",
      "purpose": "Optional paragraph for the kind's page.",
      "format": "Optional: markdown, the default, or tsv for a log of one record per row.",
      "files": ["decisions/*.md"],                     the globs that bind a file to the kind; a glob may
                                                       be {"glob", "path"}, the path a new file takes
                                                       from its fields, such as runbooks/{category}/{name}.md.
                                                       Optional: with none, no collection binds a file,
                                                       and the operations run `check --as <name> <file>`.
                                                       A library kind's globs are a host's defaults, which
                                                       materialize writes (D151), and its operations still
                                                       run `check --as`
      "typed": "Optional: true when a glob binds only the files whose `type:` names the kind, as a
                                                       document-plugin folder did (D135)",
      "naming": "Optional: how to name a new file.",
      "triggers": ["Optional: words or phrases a request names one file by, such as requirements document"],
      "fields": [{"name", "type", "required"?, "values"?, "target"?, "follows"?, "pattern"?, "path"?, "about"?}, ...],
      "sections": [{"heading", "required"?, "about"?, "file"?, "kind"?}, ...],   file and kind: a facet
      "lifecycle": {"field"?: "status", "start": [...], "moves": [{"from", "to", "when"?}, ...]},
      "hooks": [{"from", "to", "hook", "does"?, "skill"?, "message"?}, ...],     on lifecycle moves
      "sets-off": "nothing",                           Optional: somebody said that nothing follows from a change to a file
      "index": "Optional: false when a program reads every file of the folder, or many branches add files to
                                                       it at once: the folder gets no index.md",
      "good": "Optional: what a good file lets its reader do, in one line",
      "lessons": [{"do", "scar", "try"?, "ask"?}, ...],   what went wrong once and the rule it earned. The
                                                       operations hold `do` alone; the rest stays here, to test it
      "scoped": [{"operation", "runs", "why"}, ...],   an operation that runs another playbook or principle
      "children": [{"name", "kind", "path"}, ...],
      "lines-max": 40,                                 the most body lines a file may run
      "rules": ["section-order", "sections-closed"],   the sections in their order, and no other H2
      "mode": "template | conversational | reverse",
      "phases": [{"phase", "asks"}, ...],                                      a conversational kind's
      "writer": "skills/workflow/playbooks/multi-phase-plan.md",  the playbook that writes a file, which create names first
      "template": "skills/workflow/templates/plan.md"   the file the create template is, from the root or the library
    }

A field's type is string, enum, date, number, bool, link, links, list or mapping, read from frontmatter.
A link may give a file's number alone, `7` for `paper-7`, or after a word in capitals, `ADR-7` for `0007-tides`, when one
file of its target has it, and links takes `7, ADR-12`.
A mapping field takes a list of mappings too.
On a link, `"follows": true` says that a change to the file it names is passed along to the file that holds it: `changed` and
a commit name that file as one to read again. A link named `depends-on` says so by its name, and a file that holds one is
written from what it names, so `check` also keeps saying that it is behind until someone settles it (behind.py).
A link that no file can hold, as in a translation, is read from the file's own path instead: `"path": "docs/{lang}/{page} ->
docs/en/{page}"` pairs `docs/de/use/keys.md` with `docs/en/use/keys.md`. Each `{name}` takes as little of the path as fits.
With `required`, `check` refuses a file whose path gives no file that is there.
A markdown kind's field with a `pattern` is read from the body instead: the regex runs over each line
outside code fences, and its first group is the value, such as a `Plan:` line's link (D152).
A tsv kind's fields are its columns instead, in order, each a string, enum, date, number or bool, and
`pattern` is a regex each cell must match whole. A tsv kind has no sections, children or lifecycle,
its globs bind `.tsv` files, and its folders get no `index.md`.
`values` lists an enum's values and `target` names the kind a link points at. A target, or a
child's kind, that the host does not define yet is written with a warning (decision D5). `lifecycle` is
optional; its field defaults to `status` and must be a required enum. The kind's triggers are its
name, then each of `triggers` once, compared as links are (validate.key).

Under the manifest's folder it writes the kind, `kinds/<name>.md`, and its operations, the
files an agent reads by path to create, edit or change the status of one instance:
`kinds/<name>/create.md`, `edit.md`, with a lifecycle `transition.md`, and with a facet `split.md`
and `merge.md`. Each carries a provenance stamp. It writes the kind's skill too,
`.claude/skills/<name>/SKILL.md` (kindskill.py), which is also the kind's command: its description
is the kind's triggers, so a plain request finds the operations with no command, and it costs the
host a few always-on tokens. It writes the same skill, in the same run, for each harness the
manifest targets, in the folder that harness reads skills from, such as `.cursor/skills/<name>/` or
`.agents/skills/<name>/`; `--targets cursor,codex` names the targets for one run in place of the
manifest's, and `--targets ''` writes Claude Code's alone. A target whose skill cannot render, such as
an adapter with no `skills` folder, stops the run with its message before it writes anything. It writes again the skill of each other kind whose text the new kind
changes, one that it links to or hosts, unless a person edited it. The kind is read back as
`check` will read it, its logic file beside it included, and a kind that would not load is refused. It registers the kind in the manifest and adds a
Collections row for each glob the manifest lacks, in the order `files` lists them, each last or above
a broader row that would take all its files (D213), then one that
binds the skill to the `skill` kind when no row binds it. A child's path gets a row too, from each
folder the host kind's globs bind, for a child whose kind the host defines: the kind's own children,
and the children other kinds declare of it. A created file carries no `type:` line, so without the
row a child would not be checked (D40). Each folder that the kind's globs or its child rows name,
such as `rfcs` for `rfcs/*.md`, gets an `index.md` with an empty `## Contents` section, which the
create operation fills, unless the folder holds one already; the manifest's `ignore` list keeps
that index, and one the folder held already with no `type:` line, from being checked as a file of
the kind (D41, D49). With `"index": false`, the kind's own folders get none. Once every kind is written, it regenerates the index and runs `check`
once, and prints what it reports. It ends with a question about each new kind for which neither the
answers nor another kind say what a change to a file of it sets off. A kind the host had is never asked about.

The same answers give the same files, so a re-run changes nothing. A file the run would
change that a person edited, or that Substrate did not write, is a conflict: the run writes
nothing and exits 1. It exits 2 when the answers or the host cannot be used. A `warn` line names
what it wrote that does nothing yet.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import enum
import functools
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import bind, changed, index, kindskill, parse, provenance, validate
from .children import child_glob, globs as child_globs
from .cli import Report, check
from .harness import RenderError
from .model import ANY_KIND, BUILTIN, BUILTIN_COMMANDS, DEPENDS_ON, LIBRARY_KINDS as SHIPPED_KINDS, Child, Collection, Field, FieldType, Format, Hook, HookKind, Kind, Lifecycle, Manifest, Mode, Phase, Scoped, Section, Source, TEXT_KINDS, WRITER, folder_index, placeholders
from .provenance import Provenance, StampError, Tier

SUBSTRATE = Path(__file__).resolve().parents[2]
SOURCE = "scripts/substrate/define.py"
CHECK = kindskill.CHECK
CHECKER = ".substrate/substrate/__main__.py"
SKILLS = Collection(f"{kindskill.HOME}/*/SKILL.md", "skill")  # binds each kind's skill, as materialize binds a host's skills
TYPES = tuple(t for t in FieldType if t is not FieldType.RECORD)
# What a placeholder in the create template says, per field type.
# Text and names are quoted: the frontmatter subset refuses a plain scalar holding `: ` (parse.py).
# A date is quoted too, so the placeholder reads as text until it is replaced.
PLACEHOLDER = {
    FieldType.STRING: '"<{about}>"',
    FieldType.ENUM: "<one of {values}>",
    FieldType.DATE: '"<YYYY-MM-DD>"',
    FieldType.NUMBER: "<a whole number>",
    FieldType.BOOL: "<true or false>",
    FieldType.LINK: '"<the file name of a {target}, without .md>"',
    FieldType.LINKS: '["<file names of {target} records, without .md>"]',
    FieldType.LIST: '["<items>"]',
    FieldType.MAPPING: "{{<key>: <value>}}",
}
SHAPE = {
    FieldType.STRING: "text",
    FieldType.DATE: "a date, YYYY-MM-DD",
    FieldType.NUMBER: "a whole number",
    FieldType.BOOL: "true or false",
    FieldType.LIST: "a list",
    FieldType.MAPPING: "keys and their values",
}


INDEX_NOTE = "the folder's index, which create fills"
# The rules a kind's answers choose, by name. Define adds every other rule from what the answers declare.
CHOSEN = ("section-order", "sections-closed", "depends-on", "goal-delivered", "goal-covered", "approval-signed", "steps-kept", "evidence-linked")


class DefineError(Exception):
    """The answers or the host cannot be used. Nothing was written."""


@dataclass(frozen=True)
class Lesson:
    """A rule that a real failure earned, and how to see whether it holds."""

    do: str  # what an agent reads
    scar: str  # what went wrong before the rule
    request: str = ""  # a request that brought the failure out
    ask: str = ""  # a question on the file whose yes means that the rule held


@dataclass(frozen=True)
class Answers:
    kind: Kind
    files: tuple[str, ...]  # the collection globs, in the order the manifest binds them
    paths: dict[str, str]  # glob -> the path a new file under it takes, `{field}` filled from its fields
    naming: str
    purpose: str
    field_notes: dict[str, str]  # field name -> what it holds
    section_notes: dict[str, str]  # heading -> what goes under it
    move_notes: dict[tuple[str | None, str], str]  # move -> when to make it
    warnings: tuple[str, ...] = ()  # what the kind names that the host does not define yet (D5)
    children: tuple[Collection, ...] = ()  # the rows a child path needs, set by write() from the host's kinds (D40)
    typed: bool = False  # its globs bind only the files that name it (D135)
    discriminator: str = "type"  # the manifest's: the key a typed file names its kind under
    writer: str = ""  # the playbook that writes a file of the kind, which create names first (M4); found() resolves it
    template: str = ""  # the file the create template is, from the host's root or its library; found() reads its text
    template_text: str = ""
    good: str = ""  # what a good file lets its reader do
    lessons: tuple[Lesson, ...] = ()
    index: bool = True  # its folders hold an index.md that create fills
    in_order: bool = False  # its rows go last, whatever row takes their files: the map's draft has shown which
    by_name: bool = False  # its operations check a file with `check --as`, wherever it sits: a library kind, whose globs are a host's defaults (D151)


def _take(data: object, where: str, keys: dict[str, type], required: tuple[str, ...] = ()) -> dict:
    """The object's keys, each of its type. Refuses a missing required key and any unknown one."""
    if not isinstance(data, dict):
        raise DefineError(f"{where} must be an object")
    unknown = sorted(set(data) - set(keys))
    if unknown:
        raise DefineError(f"{where} has an unknown key `{unknown[0]}`; the keys are {', '.join(keys)}")
    for k in required:
        if k not in data:
            raise DefineError(f"{where} needs `{k}`")
    for k, v in data.items():
        if not isinstance(v, keys[k]) or (keys[k] is str and not v.strip()) or (keys[k] is int and (isinstance(v, bool) or v < 1)):
            want = {str: "non-empty text", bool: "true or false", list: "a list", dict: "an object", int: "a whole number, 1 or more"}[keys[k]]
            raise DefineError(f"{where}.{k} must be {want}")
    return data


def _line(text: str, where: str) -> str:
    """One line of text a table cell or a frontmatter value can hold."""
    if "\n" in text or "|" in text or parse.FORBIDDEN.search(text):
        raise DefineError(f"{where} must be one line without `|`")
    return " ".join(text.split())


def _strs(items: list, where: str) -> tuple[str, ...]:
    if not items or not all(isinstance(x, str) and x.strip() for x in items):
        raise DefineError(f"{where} must be a non-empty list of text")
    out = tuple(_line(x, where) for x in items)
    if len(set(out)) != len(out):
        raise DefineError(f"{where} lists a value twice")
    return out


def _globs(value: object) -> tuple[tuple[str, ...], dict[str, str]]:
    """`files`: a non-empty list of globs, each listed once, and the placement path each one names."""
    if not isinstance(value, list) or not value:
        raise DefineError('files must be a list of globs, such as ["decisions/*.md"]')
    out, paths = [], {}
    for i, g in enumerate(value):
        path = ""
        if isinstance(g, dict):
            entry = _take(g, f"files[{i}]", {"glob": str, "path": str}, ("glob", "path"))
            g, path = entry["glob"], _line(entry["path"], f"files[{i}].path")
        if not isinstance(g, str) or not g.strip():
            raise DefineError(f"files[{i}] must be non-empty text, or an object with `glob` and `path`")
        g = _line(g, f"files[{i}]")
        try:
            bind.glob_regex(g)
        except ValueError as e:
            raise DefineError(f"files[{i}]: {e}") from None
        if g in out:
            raise DefineError(f"files lists `{g}` twice")
        if path and not bind.placed_by(g, path):
            raise DefineError(f"files[{i}]: the path `{path}` places files its glob `{g}` does not bind")
        out.append(g)
        if path:
            paths[g] = path
    return tuple(out), paths


def _either(globs: tuple[str, ...], last: str) -> str:
    """The globs as code, such as "`a`, `b` or `c`"."""
    code = [f"`{g}`" for g in globs]
    return code[0] if len(code) == 1 else f"{', '.join(code[:-1])} {last} {code[-1]}"


def _triggers(name: str, given: list) -> tuple[str, ...]:
    """The kind's triggers: its name, then each word or phrase the answers give, each once."""
    words = _strs(given, "triggers") if given else ()
    if any("," in w for w in words):
        raise DefineError("triggers cannot hold a comma: the skill's description lists them with commas")
    keys = [validate.key(w) for w in words]
    twice = next((w for w, k in zip(words, keys) if keys.count(k) > 1), None)
    if twice is not None:
        raise DefineError(f"triggers lists `{twice}` twice")
    return (name, *(w for w, k in zip(words, keys) if k != validate.key(name)))


@functools.cache
def substrate_skills() -> frozenset[str]:
    """Every skill name Substrate ships: its own skills, the templates a host takes, the library's
    rendered skills, and the skill of each kind it ships. A command reaches each before a host's."""
    folders = ("skills", "templates", "library/workflow.claude-code/skills")
    return frozenset({p.name for d in folders if (SUBSTRATE / d).is_dir() for p in (SUBSTRATE / d).iterdir() if (p / "SKILL.md").is_file()} | {kindskill.skill(k) for k in SHIPPED_KINDS})


def reserved(name: str) -> str | None:
    """Why a new kind of a host cannot take `name` (D122, D125), or None. A command resolves
    Claude Code's built-in first, then Substrate's, then the host's, so a clash would hide the
    host's kind, or let it stand in for Substrate's checks."""
    local = f"local-{name}"
    if name == ANY_KIND:
        return f"`{ANY_KIND}` names a link to a file of any kind, so no kind takes it. Name it `{local}`"
    if name in SHIPPED_KINDS:
        return (f"`{name}` is a kind Substrate ships, so a kind of this host cannot take its name. Name it `{local}`; "
                f"to keep `{name}`'s checks and steps and add to them, also answer `\"extends\": \"{name}\"`")
    if name in BUILTIN_COMMANDS:
        return f"`{name}` would name the kind's skill after Claude Code's built-in `/{name}`, which is reached first. Name it `{local}`"
    if kindskill.skill(name) in substrate_skills():
        return f"`{name}` would name the kind's skill after Substrate's skill `{kindskill.skill(name)}`, which is reached first. Name it `{local}`"
    return None


def parse_answers(data: object, manifest: Manifest, reserve: bool = True, hosted: frozenset[str] = frozenset()) -> Answers:
    """Parse the interview's answers at the boundary. Raises DefineError naming the bad key. With
    `reserve`, a new kind may not take a name `reserved` refuses; Substrate's own kinds pass False.
    `hosted` holds the globs other kinds' children bind to this kind (`hosted()`), which `files`
    need not list."""
    top = _take(data, "answers", {"name": str, "extends": str, "display": str, "description": str, "why": str, "purpose": str, "format": str, "writer": str, "template": str, "files": object, "lines-max": int, "rules": list, "naming": str, "triggers": list, "fields": list, "sections": list, "lifecycle": dict, "hooks": list, "scoped": list, "children": list, "mode": str, "phases": list, "typed": bool, "good": str, "lessons": list, "index": bool, "sets-off": str}, ("name", "description"))
    name = top["name"]
    if not bind.NAME.fullmatch(name):
        raise DefineError(f"name `{name}` must be kebab case, such as decision-record")
    if name in BUILTIN:
        raise DefineError(f"`{name}` is built in")
    if reserve and name not in manifest.kinds and (why := reserved(name)):
        raise DefineError(why)
    extends = top.get("extends")
    if extends is not None and extends not in manifest.kinds:
        raise DefineError(f"extends `{extends}`, which is not a kind of this host; it names a kind the manifest registers")
    if name in manifest.kinds:
        try:
            stamp = provenance.read(manifest.kinds[name])
        except StampError:
            stamp = None
        if stamp is None or stamp.source != SOURCE or manifest.kinds[name] != (manifest.path.parent / "kinds" / f"{name}.md").resolve():
            raise DefineError(f"the manifest already registers `{name}`, and define did not write it; pick another name, or edit {manifest.kinds[name].name} by hand")
    try:
        format = Format(top.get("format", Format.MARKDOWN.value))
    except ValueError:
        raise DefineError(f"format `{top['format']}` is not one of {', '.join(f.value for f in Format)}") from None
    files, paths = _globs(top["files"]) if "files" in top else ((), {})
    for i, g in enumerate(files):
        other = next((f for f in Format if f is not format and g.endswith(f.suffix)), None)
        if other is not None:
            raise DefineError(f"files[{i}]: `{g}` binds {other.suffix} files, and a {format.value} kind reads only {format.suffix} files")
    for c in manifest.collections:
        if c.kind == name and c.glob not in files and c.glob not in hosted:
            raise DefineError(f"the manifest binds `{name}` to `{c.glob}`; add it to `files`, or edit the manifest's Collections first")

    fields, field_notes, warnings = [], {}, []
    for i, row in enumerate(top.get("fields", [])):
        where = f"fields[{i}]"
        f = _take(row, where, {"name": str, "type": str, "required": bool, "values": list, "target": str, "follows": bool, "pattern": str, "path": str, "about": str}, ("name", "type"))
        key = parse.KEY.fullmatch(f"{f['name']}:")
        if key is None or f["name"] in parse.RESERVED:
            raise DefineError(f"{where}.name `{f['name']}` is not a frontmatter key this host can use")
        if f["name"] == manifest.discriminator and (top.get("typed") or not files):
            raise DefineError(f"{where}.name `{f['name']}` is the key a file names its kind under. A kind can hold it as a field of its own only when `files` says where its files are and `typed` is not true")
        try:
            type_ = FieldType(f["type"])
        except ValueError:
            type_ = None
        if type_ not in TYPES:
            raise DefineError(f"{where}.type `{f['type']}` is not one of {', '.join(t.value for t in TYPES)}")
        target = f.get("target", "")
        if target and target not in (name, ANY_KIND) and target not in manifest.kinds:
            warnings.append(f"{where}.target `{target}` is not a kind of this host yet; the link resolves to nothing until it is defined")
        values = _strs(f["values"], f"{where}.values") if "values" in f else ()
        if any("," in v for v in values):
            raise DefineError(f"{where}.values cannot hold a comma")
        if "path" in f and "pattern" in f:
            raise DefineError(f"{where}: `path` and `pattern` both say where the value comes from; keep one")
        if "path" in f and format is Format.TSV:
            raise DefineError(f"{where}: a tsv kind's fields are its columns, so none is read from a file's path")
        held = next((k for k in ("path", "pattern") if k in f), "")
        source = Source.COLUMN if format is Format.TSV else Source.PATH if held == "path" else Source.BODY if held else Source.FRONTMATTER
        try:
            fields.append(Field(f["name"], type_, f.get("required", False), source, _line(f[held], f"{where}.{held}") if held else "", target=target, values=values, follows=f.get("follows", False)))
        except ValueError as e:
            raise DefineError(f"{where}: {e}") from None
        if "about" in f:
            field_notes[f["name"]] = _line(f["about"], f"{where}.about")

    sections, section_notes = [], {}
    for i, row in enumerate(top.get("sections", [])):
        where = f"sections[{i}]"
        s = _take(row, where, {"heading": str, "required": bool, "about": str, "file": str, "kind": str}, ("heading",))
        heading = _line(s["heading"], f"{where}.heading")
        facet = s.get("kind", "")
        if facet and facet != name and facet not in manifest.kinds:
            raise DefineError(f"{where}.kind `{facet}` is not a kind of this host")
        try:
            sections.append(Section(heading, s.get("required", False), _line(s.get("file", ""), f"{where}.file"), facet))
        except ValueError as e:
            raise DefineError(f"{where}: {e}") from None
        if "about" in s:
            section_notes[heading] = _line(s["about"], f"{where}.about")
    for group, names in (("field", [f.name for f in fields]), ("section", [s.heading for s in sections])):
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise DefineError(f"{group} `{dupes[0]}` is listed twice")
    if paths and "naming" in top:
        raise DefineError("naming and a path in `files` both say how to name a new file; keep one")
    for i, g in enumerate(files):
        missing = next((k for k in placeholders(paths.get(g, "")) if k not in {f.name for f in fields}), None)
        if missing is not None:
            raise DefineError(f"files[{i}]: `{{{missing}}}` in the path is not a field of the kind")

    lifecycle, move_notes = None, {}
    if "lifecycle" in top:
        life = _take(top["lifecycle"], "lifecycle", {"field": str, "start": list, "moves": list}, ("start",))
        moves: list[tuple[str | None, str]] = [(None, s) for s in _strs(life["start"], "lifecycle.start")]
        for i, row in enumerate(life.get("moves", [])):
            m = _take(row, f"lifecycle.moves[{i}]", {"from": str, "to": str, "when": str}, ("from", "to"))
            moves.append((m["from"], m["to"]))
            if "when" in m:
                move_notes[(m["from"], m["to"])] = _line(m["when"], f"lifecycle.moves[{i}].when")
        lifecycle = Lifecycle(life.get("field", "status"), tuple(moves))

    chosen = _strs(top["rules"], "rules") if "rules" in top else ()
    bad = next((r for r in chosen if r not in CHOSEN), None)
    if bad is not None:
        raise DefineError(f"rules lists `{bad}`; the rules a kind chooses are {', '.join(CHOSEN)}, and define adds the others the answers need")
    if chosen and not sections:
        raise DefineError(f"rules lists `{chosen[0]}`, which holds a file to its sections; add `sections`")
    lines_max = top.get("lines-max")
    rules = [r for r, used in (
        ("field-required", any(f.required for f in fields)),
        ("field-type", True),
        ("field-unknown", True),
        ("section-required", any(s.required for s in sections)),
        ("section-order", "section-order" in chosen),
        ("sections-closed", "sections-closed" in chosen),
        ("lines-max", lines_max is not None),
        ("depends-on", "depends-on" in chosen),
        ("goal-delivered", "goal-delivered" in chosen),
        ("goal-covered", "goal-covered" in chosen),
        ("link-unresolved", any(f.target for f in fields)),
        ("status-transition", lifecycle is not None),
        ("approval-signed", "approval-signed" in chosen),
        ("evidence-linked", "evidence-linked" in chosen),
        ("steps-kept", "steps-kept" in chosen),
    ) if used]
    description = _line(top["description"], "description")
    triggers = _triggers(name, top.get("triggers", []))
    try:
        mode = Mode.read(top.get("mode", Mode.TEMPLATE.value))
    except ValueError:
        raise DefineError(f"mode `{top['mode']}` is not one of {', '.join(m.value for m in Mode)}") from None
    phases = []
    for i, row in enumerate(top.get("phases", [])):
        p = _take(row, f"phases[{i}]", {"phase": str, "asks": str}, ("phase", "asks"))
        phases.append(Phase(_line(p["phase"], f"phases[{i}].phase"), _line(p["asks"], f"phases[{i}].asks")))
    children = []
    for i, row in enumerate(top.get("children", [])):
        c = _take(row, f"children[{i}]", {"name": str, "kind": str, "path": str}, ("name", "kind", "path"))
        if c["kind"] != name and c["kind"] not in manifest.kinds:
            warnings.append(f"children[{i}].kind `{c['kind']}` is not a kind of this host yet; define it to place its files")
        try:
            children.append(Child(_line(c["name"], f"children[{i}].name"), c["kind"], _line(c["path"], f"children[{i}].path")))
        except ValueError as e:
            raise DefineError(f"children[{i}]: {e}") from None
    hooks = []
    for i, row in enumerate(top.get("hooks", [])):
        h = _take(row, f"hooks[{i}]", {"from": str, "to": str, "hook": str, "does": str, "skill": str, "message": str}, ("from", "to", "hook"))
        try:
            hook = HookKind(h["hook"])
        except ValueError:
            raise DefineError(f"hooks[{i}].hook `{h['hook']}` is not one of {', '.join(k.value for k in HookKind)}") from None
        try:
            hooks.append(Hook(h["from"], h["to"], hook, *(_line(h.get(k, ""), f"hooks[{i}].{k}") if k in h else "" for k in ("does", "skill", "message"))))
        except ValueError as e:
            raise DefineError(str(e)) from None
    if "sets-off" in top:
        if top["sets-off"] != "nothing":
            raise DefineError('sets-off takes "nothing" alone; what does follow goes in `hooks`, in a link of another kind that says `"follows": true` or is named `depends-on`, or in the logic file')
        if any(h.hook is not HookKind.GUARD for h in hooks):
            raise DefineError('sets-off is "nothing", and `hooks` says what a move sets off; keep one')
    scoped = []
    for i, row in enumerate(top.get("scoped", [])):
        r = _take(row, f"scoped[{i}]", {"operation": str, "runs": str, "why": str}, ("operation", "runs", "why"))
        try:
            scoped.append(Scoped(*(_line(r[k], f"scoped[{i}].{k}") for k in ("operation", "runs", "why"))))
        except ValueError as e:
            raise DefineError(f"scoped[{i}]: {e}") from None
    try:
        kind = Kind(name, description, tuple(fields), tuple(sections), rules=tuple(rules), lifecycle=lifecycle, triggers=triggers, mode=mode, phases=tuple(phases), hooks=tuple(hooks), scoped=tuple(scoped), children=tuple(children), display=_line(top.get("display", ""), "display") if "display" in top else "", format=format, lines_max=lines_max, extends=extends, why=_line(top["why"], "why") if "why" in top else "")
    except ValueError as e:
        raise DefineError(str(e)) from None
    lessons = []
    for i, row in enumerate(top.get("lessons", [])):
        where = f"lessons[{i}]"
        r = _take(row, where, {"do": str, "scar": str, "try": str, "ask": str}, ("do", "scar"))
        if ("try" in r) != ("ask" in r):
            raise DefineError(f"{where}: `try` and `ask` go together, the request that brings the failure out and the question that finds it")
        lessons.append(Lesson(*(_line(r[k], f"{where}.{k}") if k in r else "" for k in ("do", "scar", "try", "ask"))))
    purpose = " ".join(top.get("purpose", "").split())
    if not files and (kind.children or kind.facets):
        raise DefineError("a kind with no `files` has no children or facets: they are placed from the folder its files sit in")
    writer = _line(top["writer"], "writer") if "writer" in top else ""
    template = _line(top["template"], "template") if "template" in top else ""
    if template and kind.format is Format.TSV:
        raise DefineError("template is for a markdown kind; a tsv kind's template is its header row")
    return Answers(kind, files, paths, _line(top.get("naming", ""), "naming") if "naming" in top else "", purpose, field_notes, section_notes, move_notes, tuple(warnings), writer=writer, template=template, typed=top.get("typed", False), discriminator=manifest.discriminator, good=_line(top["good"], "good") if "good" in top else "", lessons=tuple(lessons), index=top.get("index", True))


def found(root: Path, a: Answers) -> Answers:
    """The answers with the writer as the host finds it, in the host or in its library (validate.find),
    or as written with a warning when neither holds it, and the template's text. Raises DefineError
    when the template is no file there, or holds a fence."""
    if a.template:
        path = validate.find(root, a.template)
        if path is None or not (root / path).is_file():
            raise DefineError(f"template `{a.template}` is no file in the host or its library")
        text = provenance.normal((root / path).read_text(encoding="utf-8")).rstrip("\n")
        if "```" in text:
            raise DefineError(f"template `{a.template}` holds a code fence, which the create operation's fence cannot hold")
        a = dataclasses.replace(a, template_text=text)
    if not a.writer:
        return a
    path = validate.find(root, a.writer)
    if path is None:
        return dataclasses.replace(a, warnings=a.warnings + (f"writer `{a.writer}` is no file in the host or its library; create names it as written",))
    return dataclasses.replace(a, writer=path)


def _check(a: Answers, file: str = "<file>") -> str:
    """The command that checks one file of the kind: `check`, or `check --as` for a kind no collection binds or a library kind."""
    return f"{CHECK} {file}" if a.files and not a.by_name else f"{CHECK} --as {a.kind.name} {file}"


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]], keep: int) -> list[str]:
    """A markdown table. Columns after the first `keep` are dropped when every row leaves them empty."""
    cols = [i for i in range(len(header)) if i < keep or any(r[i] for r in rows)]

    def line(cells: tuple[str, ...]) -> str:
        return "|" + "|".join(" " + parse.cell(cells[i]) + " " if cells[i] else " " for i in cols) + "|"

    return [line(header), "|" + "|".join("---" for _ in cols) + "|", *(line(r) for r in rows)]


def _lower(title: str) -> str:
    """A title as a sentence reads it: each word in lower case but an acronym, such as PR."""
    return " ".join(w if len(w) > 1 and w.isupper() else w.lower() for w in title.split(" "))


def _one(title: str) -> str:
    """The title with its article, as a heading says it: an agent, a plan, a user guide."""
    name = _lower(title)
    return f"{'an' if name[0] in 'aeioAEIO' else 'a'} {name}"


def _final(kind: Kind) -> list[str]:
    life = kind.lifecycle
    return [s for s in kind.field(life.field).values if not life.next(s)]


def _diagram(kind: Kind) -> list[str]:
    """A Mermaid state diagram: GitHub draws it, and an agent reads it as text."""
    life = kind.lifecycle
    ids = {s: re.sub(r"\W", "_", s) for s in kind.field(life.field).values}
    lines = ["```mermaid", "stateDiagram-v2"]
    lines += [f'    state "{s}" as {i}' for s, i in ids.items() if s != i]
    lines += [f"    {'[*]' if frm is None else ids[frm]} --> {ids[to]}" for frm, to in life.moves]
    lines += [f"    {ids[s]} --> [*]" for s in _final(kind)]
    return lines + ["```"]


def render_kind(a: Answers) -> str:
    k = a.kind
    labels = {f: label for f, _, label, _ in kindskill.OPERATIONS}
    ops = [(labels[f], f) for f in kindskill.operations(k)]
    fields = [(f.name, f.type.value, "yes" if f.required else "no", f.source.value if f.source in (Source.BODY, Source.PATH) else "", f.pattern, f.target, ", ".join(f.values), "yes" if f.follows else "") for f in k.fields]
    head = ["---", f"name: {k.name}"] + ([f"extends: {k.extends}"] if k.extends else []) + ([f"display: {_scalar(k.display)}"] if k.display else []) + [f"description: {json.dumps(k.description, ensure_ascii=False)}"] + ([f"why: {json.dumps(k.why, ensure_ascii=False)}"] if k.why else [])
    if k.lifecycle and k.lifecycle.field != "status":
        head.append(f"status-field: {k.lifecycle.field}")
    if k.mode is not Mode.TEMPLATE:
        head.append(f"mode: {k.mode.value}")
    if k.format is not Format.MARKDOWN:
        head.append(f"format: {k.format.value}")
    if k.lines_max is not None:
        head.append(f"lines-max: {k.lines_max}")
    head += [f"rules: [{', '.join(k.rules)}]", f"triggers: {json.dumps(list(k.triggers), ensure_ascii=False)}", "---"]
    body = [
        "",
        f"# {k.title}",
        "",
        a.purpose or k.description,
        "",
        (f"A host binds {_either(a.files, 'and')} to it by default (D151), and `{_check(a)}` checks one wherever it is. To work on one, read the operation beside this file:" if a.by_name else f"Files: {_either(a.files, 'and')}. To work on one, read the operation beside this file:" if a.files else f"No collection binds a file of this kind, so `check` alone reads none: `{_check(a)}` checks one, wherever it is. To work on one, read the operation beside this file:"),
        "",
        *(f"- {what}: `{k.name}/{file}`" for what, file in ops),
    ]
    if k.extends:  # its steps are its base's (D129), so it lists none of its own
        body[-1 - len(ops):] = [f"It extends `{k.extends}`: it keeps every check and every step of `{k.extends}`, and adds what this file says. To work on one, read `{k.extends}`'s operations, beside its kind file."]
    if k.fields:
        if k.format is Format.TSV:
            body += ["", "## Fields", "", "Each row is a column of the file, in order, and the file's first row names them exactly.", "", *_table(("name", "type", "required", "source", "pattern", "target", "values", "follows"), fields, 3)]
        else:
            body += ["", "## Fields", "", *_table(("name", "type", "required", "source", "pattern", "target", "values", "follows"), fields, 3)]
    if k.sections:
        body += ["", "## Sections", "", *_table(("heading", "required", "file", "kind"), [(s.heading, "yes" if s.required else "no", s.file, s.kind) for s in k.sections], 2)]
    if k.lifecycle:
        moves = [("" if frm is None else frm, to) for frm, to in k.lifecycle.moves]
        body += ["", "## Lifecycle", "", f"`{k.lifecycle.field}` moves only along these rows. A row with no `from` is where a new {_lower(k.title)} starts.", "", *_table(("from", "to"), moves, 2)]
    if k.hooks:
        rows = [(h.frm, h.to, h.hook.value, h.does, h.skill, h.message) for h in k.hooks]
        body += ["", "## Hooks", "", *_table(("from", "to", "hook", "does", "skill", "message"), rows, 3)]
    if k.scoped:
        body += ["", "## Scoped", "", *_table(("operation", "runs", "why"), [(s.operation, s.runs, s.why) for s in k.scoped], 3)]
    if k.children:
        body += ["", "## Children", "", *_table(("name", "kind", "path"), [(c.name, c.kind, c.path) for c in k.children], 3)]
    if k.phases:
        body += ["", "## Phases", "", *_table(("phase", "asks"), [(p.name, p.asks) for p in k.phases], 2)]
    return "\n".join(head + body) + "\n"


def _scalar(text: str) -> str:
    """`text` as a frontmatter value: plain when the parser reads it back as itself, else quoted."""
    try:
        if parse.parse_frontmatter(f"k: {text}") == {"k": text}:
            return text
    except parse.FrontmatterError:
        pass
    return json.dumps(text, ensure_ascii=False)


def _value(f: Field, a: Answers) -> str:
    life = a.kind.lifecycle
    if life and f.name == life.field:
        return _scalar(life.starts[0])
    note = a.field_notes.get(f.name, f.name)
    return PLACEHOLDER[f.type].format(about=note.rstrip("."), values=", ".join(f.values), target=f.target)


def _shape(f: Field) -> str:
    if f.type is FieldType.ENUM:
        return "one of " + ", ".join(f"`{v}`" for v in f.values)
    if f.target:
        what = "file of any kind" if f.target == ANY_KIND else f.target
        return f"a {what}" if f.type is FieldType.LINK else f"a list of {what} records"
    return SHAPE[f.type]


def _holds(f: Field, a: Answers) -> str:
    life = a.kind.lifecycle
    note = a.field_notes.get(f.name, "")
    if life and f.name == life.field:
        starts = " or ".join(f"`{s}`" for s in life.starts)
        note = (note + " " if note else "") + f"Starts at {starts}. Change it only through `transition.md`."
    return note


def _template(a: Answers) -> tuple[str, list[str]]:
    """The create template, fenced, and the step that says how to write from it."""
    k = a.kind
    if k.format is Format.TSV:
        step = "Write its first row from this template, the header, exactly as it stands. Then write one row per record, one tab between cells, and no tab or line break inside a cell."
        return step, ["```tsv", "\t".join(f.name for f in k.fields), "```"]
    step = "Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value." + "".join(" " + t for t in _limits(k))
    if a.template_text:
        return step, ["```markdown", *a.template_text.split("\n"), "```"]
    template = ["```markdown"]
    required = [f"{f.name}: {_value(f, a)}" for f in k.fields if f.required and f.source is Source.FRONTMATTER]
    if a.typed:  # a typed glob binds only a file that names its kind, so a new file names it first (D144)
        required.insert(0, f"{a.discriminator}: {k.name}")
    if required:
        template += ["---", *required, "---", ""]
    template += [f"# <{'title' if k.field('title') else k.title}>"]
    for s in k.sections:
        if s.required:
            template += ["", f"## {s.heading}", "", f"<{a.section_notes.get(s.heading, 'Write this section.').rstrip('.')}.>"]
    return step, template + ["```"]


def _limits(k: Kind) -> list[str]:
    """What the kind's chosen rules hold a whole file to, one sentence each."""
    out = []
    if "sections-closed" in k.rules:
        out.append("Add no `##` heading the Sections table does not list.")
    if "section-order" in k.rules:
        out.append("Keep the sections in the order the table lists them.")
    if "depends-on" in k.rules:
        out.append("Give each `## PR <id>` section a `Depends on:` line, with `trunk` when it waits for none. Name only PRs that have a `## PR <id>` section, and let no PR wait for itself through others. When one waits for something outside the plan, such as a pull request in another repository, put the link to it there.")
    if k.lines_max is not None:
        out.append(f"Keep the body to {k.lines_max} lines; move a long part to a file it links to.")
    return out


def _good(a: Answers) -> list[str]:
    """What makes a good file, and the rules that failures earned, for the operations that write its text."""
    if not (a.good or a.lessons):
        return []
    return ["## What makes a good one", "", *([a.good, ""] if a.good else []), *(f"- {lesson.do}" for lesson in a.lessons), *([""] if a.lessons else []), "## Steps", ""]


def _tried(kind: Kind) -> list[str]:
    """How a text for agents keeps its last test on record (parts.py)."""
    if not kind.is_text:
        return []
    return ["When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested \"<where the runs are>\" <file>`. After an edit that changes no meaning, run it with `--same \"<why>\"` instead. Record no test that did not run."]


def render_create(a: Answers) -> str:
    k = a.kind
    step, template = _template(a)
    if a.by_name:
        steps = [f"Name the file: {a.naming}. A host binds {_either(a.files, 'and')} to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.", step]
    elif a.files:
        placed = [a.paths[g] for g in a.files if g in a.paths]
        where = a.naming or (f"{_either(tuple(placed), 'or')}, each `{{field}}` replaced by that field's value" if placed else f"a path that matches {_either(a.files, 'or')}")
        names = f" and its `{a.discriminator}:` line names `{k.name}`" if a.typed else ""
        steps = [f"Name the file: {where}. A file is a {k.name} only when its path matches {_either(a.files, 'or')}{names}.", step]
    else:
        steps = [f"Name the file: {a.naming or 'where the playbook that writes it puts it'}. No collection binds it, so it may sit anywhere, outside the repository too.", step]
    if k.format is Format.MARKDOWN and a.files and a.index:
        steps.append("If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.")
    steps += [f"Run `{_check(a)}` and fix each line it prints.", *_tried(k)]
    lines = ([f"{WRITER.format(a.writer)} The steps below hold the file to its kind.", ""] if a.writer else []) + [f"# Create {_one(k.title)}", "", k.description, "", *_good(a)]
    for n, text in enumerate(steps, 1):
        lines.append(f"{n}. {text}")
        if n == 2:
            lines += ["", *("   " + line if line else "" for line in template), ""]
    if k.fields:
        tsv = k.format is Format.TSV
        rows = [(f.name, "yes" if f.required else "no", _shape(f) + (f", which the file's own path gives: `{f.pattern}`. Write no `{f.name}`" if f.source is Source.PATH else f", matching `{f.pattern}`" if f.pattern else ""), _holds(f, a)) for f in k.fields]
        lines += ["", "## Columns" if tsv else "## Fields", "", *_table(("column" if tsv else "field", "required", "value", "holds"), rows, 3)]
    if k.sections:
        rows = [(s.heading, "yes" if s.required else "no", a.section_notes.get(s.heading, "")) for s in k.sections]
        lines += ["", "## Sections", "", *_table(("section", "required", "holds"), rows, 2)]
    return "\n".join(lines) + "\n"


def render_edit(a: Answers) -> str:
    k = a.kind
    if k.format is Format.TSV:
        required = [f"`{f.name}`" for f in k.fields if f.required]
        steps = [
            f"Keep the first row as it stands: {', '.join(f'`{f.name}`' for f in k.fields)}, one tab between them. `check` refuses a header that differs.",
            "Add a record as a new row at the end, a cell for each column, one tab between cells, and no tab or line break inside a cell. Change an earlier row only when the kind's own rules allow it.",
            *([f"Fill every required column: {', '.join(required)}."] if required else []),
            f"Run `{_check(a)}` and fix each line it prints.",
        ]
        lines = [f"# Edit {_one(k.title)}", "", "The columns and their meaning are in `create.md` beside this file.", "", *_good(a)]
        return "\n".join(lines + [f"{n}. {s}" for n, s in enumerate(steps, 1)]) + "\n"
    keys = [f for f in k.fields if f.source is Source.FRONTMATTER]
    first = [f"`{a.discriminator}`"] if a.typed or f"{a.discriminator}: {k.name}" in a.template_text.split("\n") else []  # as the create template has it
    if "field-unknown" in k.rules:
        every = first + [f"`{f.name}`" for f in keys]
        steps = [f"Keep the frontmatter to these fields: {', '.join(every)}. `check` refuses any other key." if every else "Add no frontmatter. `check` refuses any key."]
    else:
        held = first + [f"`{f.name}`" for f in keys if f.required]
        steps = [f"Keep these fields in the frontmatter: {', '.join(held)}."] if held else []
    required = [s.heading for s in k.sections if s.required]
    if required:
        steps.append(f"Keep every required section: {', '.join(required)}. Rename or remove one only after you change the kind.")
    steps += _limits(k)
    if "steps-kept" in k.rules:
        steps.append("Keep every `## PR <id>` section once the plan is approved. Let `python3 .substrate/substrate plan` write the `Held by:`, `Left:` and `Landed:` lines, and write `Dropped: \"<the owner's words>\"` by hand when the owner takes a PR out.")
    for f in k.fields:
        if f.target and f.source is not Source.PATH:
            target = "file of any kind" if f.target == ANY_KIND else f.target
            if f.source is Source.BODY:
                if "\\[" not in f.pattern:  # a name in a sentence, not a Markdown link
                    steps.append(f"Where a line names a {target} in the form the Fields table of the kind gives for `{f.name}`, name one that exists. `check` reports one that does not.")
                    continue
                which = "the link" if f.type is FieldType.LINK else "each link"
                steps.append(f"`{f.name}` is {which} on a line that matches `{f.pattern}`, to a `{target}` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `{target}`.")
                continue
            what = f"a {target} by its file name" if f.type is FieldType.LINK else f"{target} records by their file names"
            steps.append(f"`{f.name}` names {what}, without `.md`. A name that matches no file is reported by `check`.")
    if k.lifecycle:
        steps.append(f"Leave `{k.lifecycle.field}` alone. To change it, follow `transition.md` beside this file.")
    steps += [f"Run `{_check(a)}` and fix each line it prints.", *_tried(k)]
    lines = [f"# Edit {_one(k.title)}", "", f"The fields, sections and their meaning are in `create.md` beside this file.", "", *_good(a)]
    return "\n".join(lines + [f"{n}. {s}" for n, s in enumerate(steps, 1)]) + "\n"


def render_transition(a: Answers) -> str:
    k = a.kind
    life = k.lifecycle
    starts = " or ".join(f"`{s}`" for s in life.starts)
    rows = [(frm, to, a.move_notes.get((frm, to), "")) for frm, to in life.moves if frm is not None]
    final = _final(k)
    lines = [
        f"# Change the {life.field} of {_one(k.title)}",
        "",
        f"`{life.field}` moves only along the arrows. A new {_lower(k.title)} starts at {starts}.",
        "",
        *_diagram(k),
        "",
        *_table(("from", "to", "when"), rows, 2),
    ]
    if final:
        names = " and ".join(f"`{s}`" for s in final)
        lines += ["", f"{names} {'is' if len(final) == 1 else 'are'} final: nothing moves out of {'it' if len(final) == 1 else 'them'}."]
    lines += [
        "",
        f"1. Read the file's `{life.field}`.",
        f"2. Find the row from it to the {life.field} you want. If there is none, change nothing, and tell the user which moves the current {life.field} allows.",
        f"3. Change only the `{life.field}:` line, and what the row's `when` asks for.",
        f"4. Run `{_check(a)}`. `status-transition` compares the file with the last commit, and allows one row of the table. Commit that move before you make the next one.",
    ]
    return "\n".join(lines) + "\n"


def _facets(k: Kind) -> list[str]:
    return [*_table(("section", "file", "kind"), [(s.heading, s.file, s.kind) for s in k.facets], 3)]


def render_split(a: Answers) -> str:
    """How to move a facet section to its own file beside the instance."""
    k = a.kind
    lines = [
        f"# Move a section of a {_lower(k.title)} to its own file",
        "",
        "Only these sections may move, each to its file beside the instance, which is a file of its kind:",
        "",
        *_facets(k),
        "",
        "1. Read the file and find the `## <section>` heading the user named. If the table above does not list it, change nothing, and say which sections may move.",
        "2. Take everything from that heading to the next `##` heading, or to the end.",
        "3. Write it to the section's file, as a file of the section's kind: follow that kind's `create.md`, and put the text under its own `## <section>` heading.",
        "4. In the hub, replace the section's text with one line under the heading: `See [<section>](<file>)`.",
        f"5. Run `{CHECK} <hub> <file>` and fix each line it prints. Say which section moved, and where.",
    ]
    return "\n".join(lines) + "\n"


def render_merge(a: Answers) -> str:
    """How to fold a facet's file back into the instance."""
    k = a.kind
    lines = [
        f"# Fold a section's file back into a {_lower(k.title)}",
        "",
        "A section that moved to its own file comes back under its heading:",
        "",
        *_facets(k),
        "",
        "1. Read the hub and find the `See [<section>](<file>)` line under the section's heading. If there is none, change nothing, and say the section is already in the hub.",
        "2. Read the section's file, and take its body without its frontmatter and its own heading.",
        "3. Put that text under the hub's `## <section>` heading, in place of the link line.",
        "4. Delete the section's file.",
        f"5. Run `{CHECK} <hub>` and fix each line it prints. Say which file folded back in.",
    ]
    return "\n".join(lines) + "\n"


class Action(enum.Enum):
    WRITE = "write"  # new, or regenerated from changed answers
    SAME = "same"  # already what this run writes
    KEEP = "keep"  # stamped detached: the host owns it
    CONFLICT = "conflict"  # a person edited it, or Substrate did not write it
    WARN = "warn"  # written as asked, but it names something the host lacks, or holds what does nothing


@dataclass(frozen=True)
class Step:
    path: str  # relative to the root
    action: Action
    data: bytes = b""
    note: str = ""


def _version() -> str:
    return json.loads((SUBSTRATE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]


def _generated(root: Path, path: Path, body: str, now: str, source: str = SOURCE) -> Step:
    """Write `body` stamped, unless the file on disk is not ours to replace."""
    rel = bind.display(path, root)
    body = provenance.normal(body)
    prov = Provenance("substrate", _version(), source, Tier.GENERATED, now, provenance.digest({path.name: body.encode()}))
    if not path.exists():
        return Step(rel, Action.WRITE, provenance.stamp(body, prov, path).encode())
    try:
        have, old = provenance.split(path.read_text(encoding="utf-8"), path)
    except (StampError, UnicodeDecodeError):
        old = None
    if old is None:
        return Step(rel, Action.CONFLICT, note="Substrate did not write it; move it aside, or remove the kind from the answers")
    if old.tier is Tier.DETACHED:
        return Step(rel, Action.KEEP, note="detached")
    if provenance.digest({path.name: have.encode()}) != old.source_hash:
        return Step(rel, Action.CONFLICT, note="edited by hand since define wrote it; stamp it detached to keep it, or move it aside")
    if have == body:
        return Step(rel, Action.SAME)
    return Step(rel, Action.WRITE, provenance.stamp(body, prov, path).encode())


def _add_row(text: str, heading: str, row: str, place: int | None = None) -> str:
    """The manifest with `row` added to the table under `## heading`: as row `place`, counted from 0, or as the last one."""
    doc = parse.parse_document(text)
    lines, prose = text.split("\n"), doc.prose.split("\n")
    at = next(n for n, line in enumerate(prose) if (m := parse.H2.fullmatch(line)) and m.group(1) == heading) + doc.body_line - 1
    n = at + 1
    while not lines[n].lstrip().startswith("|"):
        n += 1
    first = n = n + 2  # the header and its delimiter
    while n < len(lines) and lines[n].lstrip().startswith("|") and (place is None or n < first + place):
        n += 1
    return "\n".join(lines[:n] + [row] + lines[n:])


def _widen(text: str, heading: str, column: str) -> str:
    """The manifest with `column` added, empty, to the table under `## heading`, if it lacks it."""
    doc = parse.parse_document(text)
    rows = doc.table(heading)
    if rows and column in rows[0]:
        return text
    lines, prose = text.split("\n"), doc.prose.split("\n")
    n = next(n for n, line in enumerate(prose) if (m := parse.H2.fullmatch(line)) and m.group(1) == heading) + doc.body_line
    while not lines[n].lstrip().startswith("|"):
        n += 1
    lines[n] = lines[n].rstrip() + f" {column} |"
    lines[n + 1] = lines[n + 1].rstrip() + "---|"
    n += 2
    while n < len(lines) and lines[n].lstrip().startswith("|"):
        lines[n] = lines[n].rstrip() + " |"
        n += 1
    return "\n".join(lines)


def _collections(manifest: Manifest, a: Answers) -> list[Collection]:
    """The collections the manifest lacks for the kind: one that binds its skill to the visible
    `skill` kind, so the always-on estimate counts it, when the manifest registers that kind and no
    collection binds or ignore drops the skill's path, then each of its globs, then each child row."""
    name = a.kind.name
    have = {c.glob for c in manifest.collections if c.kind == name}
    skill = [SKILLS] if SKILLS.kind in manifest.kinds and not bind.placed(manifest, kindskill.path(name)) else []
    return skill + [Collection(g, name, a.paths.get(g, ""), a.typed) for g in a.files if g not in have] + list(a.children)


def _place(rows: tuple[Collection, ...], new: Collection) -> int:
    """Where a new row goes: last, or above the first row whose glob takes each file the new one's
    does and others too. The first row that matches a file binds it, so below that row the new one
    would bind nothing (D213)."""
    def takes(a: str, b: str) -> bool:
        return all(bind.binds(bind.glob_regex(a), a, _sample(s)) for s in (b.replace("**/", ""), b.replace("**", "*/*")))  # `**` holds no folder, or several
    return next((n for n, had in enumerate(rows) if not had.typed and takes(had.glob, new.glob) and not takes(new.glob, had.glob)), len(rows))


def _bound(manifest: Manifest, a: Answers) -> tuple[Collection, ...]:
    """The manifest's rows once the kind has its own."""
    rows = manifest.collections
    for c in _collections(manifest, a):
        at = len(rows) if a.in_order else _place(rows, c)
        rows = rows[:at] + (c,) + rows[at:]
    return rows


def _sample(glob: str) -> str:
    """A path the glob binds, each wildcard one name."""
    return re.sub(r"\*\*|\*|\?", "x", glob)


def children(manifest: Manifest, kinds: dict[str, Kind], a: Answers) -> tuple[Collection, ...]:
    """The rows a child path needs, for a child whose kind the host defines: each child of the new
    kind, from each of its globs, and each child another kind declares of it, from each of that
    kind's globs. None for a path a collection already binds or ignore drops."""
    new = a.kind
    pairs = [(g, c) for g in a.files for c in new.children if c.kind == new.name or c.kind in manifest.kinds]
    pairs += [(col.glob, c) for other, k in sorted(kinds.items()) if other != new.name for c in k.children if c.kind == new.name for col in manifest.collections if col.kind == other]
    own = dataclasses.replace(manifest, collections=manifest.collections + tuple(Collection(g, new.name, typed=a.typed) for g in a.files))
    out: list[Collection] = []
    for host, c in pairs:
        glob = child_glob(host, c)
        if not bind.placed(dataclasses.replace(own, collections=own.collections + tuple(out)), _sample(glob)):
            out.append(Collection(glob, c.kind, typed=a.typed))
    return tuple(out)


def _indexes(root: Path, manifest: Manifest, a: Answers) -> tuple[list[str], list[str]]:
    """The folder indexes of the kind's globs and its children's that the manifest does not ignore
    yet: those the run writes, for a folder that holds none, and those it adds to `ignore`, which
    are those plus each the folder holds already with no `type:` line (D49). A folder index that
    names its kind is left to it."""
    globs = (*(a.files if a.index else ()), *(c.glob for c in a.children)) if a.kind.format is Format.MARKDOWN else ()  # a log's folder takes no index of markdown links
    found = [p for p in dict.fromkeys(folder_index(g) for g in globs) if p and p not in manifest.ignore]
    write = [p for p in found if not (root / p).exists()]
    return write, [p for p in found if p in write or _untyped(root / p, manifest.discriminator)]


def _untyped(path: Path, discriminator: str) -> bool:
    try:
        return discriminator not in (parse.read_document(path).frontmatter or {})
    except (OSError, UnicodeDecodeError, parse.ParseError):
        return False


def render_index(path: str) -> str:
    """A folder's index, named for its folder, with nothing listed yet."""
    title = path.rpartition("/")[0].rpartition("/")[2].replace("-", " ").capitalize()
    return f"# {title}\n\n## Contents\n"


def _ignore(text: str, paths: list[str]) -> str:
    """The manifest with `paths` added to its frontmatter's `ignore` list."""
    if not paths:
        return text
    lines = text.split("\n")
    end = lines.index("---", 1)
    at = next((n for n in range(1, end) if lines[n].startswith("ignore:")), None)
    if at is None:
        lines.insert(end, f"ignore: [{', '.join(paths)}]")
        return "\n".join(lines)
    rest = lines[at].removeprefix("ignore:").strip()
    if rest.startswith("["):
        have = [x.strip() for x in rest.strip("[]").split(",") if x.strip()]
        lines[at] = f"ignore: [{', '.join(have + paths)}]"
    else:  # a block list, one `- glob` line each
        n = at + 1
        while n < end and lines[n].lstrip().startswith("- "):
            n += 1
        indent = lines[at + 1][: len(lines[at + 1]) - len(lines[at + 1].lstrip())] if at + 1 < n else "  "
        lines[n:n] = [f"{indent}- {p}" for p in paths]
    return "\n".join(lines)


def _register(root: Path, manifest: Manifest, a: Answers, indexes: list[str]) -> Step:
    text = manifest.path.read_text(encoding="utf-8")
    name = a.kind.name
    new = _ignore(text, indexes)
    if name not in manifest.kinds:
        new = _add_row(new, "Kinds", f"| {name} | kinds/{name}.md |")
    added = _collections(manifest, a)
    for column in ("path", "typed"):
        if any(getattr(c, column) for c in added):
            new = _widen(new, "Collections", column)
    header = list((parse.parse_document(new).table("Collections") or [{}])[0])
    rows, above = _bound(manifest, a), ""
    for at, c in enumerate(rows):
        if c not in added:
            continue
        cells = {"glob": c.glob, "kind": c.kind, "path": c.path, "typed": "yes" if c.typed else ""}
        new = _add_row(new, "Collections", "|" + "".join(f" {cells[h]} |" if cells.get(h) else " |" for h in header or ("glob", "kind")), at)
        if c.glob in a.files and (under := next((o for o in rows[at + 1:] if o not in added), None)):
            above = f", above `{under.glob}`, which would take its files"
    rel = bind.display(manifest.path, root)
    note = f"registers {name}" + (f" for {_either(a.files, 'and')}" if a.files else ", with no collection") + above + (f", and {SKILLS.kind} for `{SKILLS.glob}`" if SKILLS in added else "")
    return Step(rel, Action.SAME if new == text else Action.WRITE, new.encode(), note)


def registered(manifest: Manifest, a: Answers, indexes: tuple[str, ...] = ()) -> Manifest:
    """The manifest once the kind is registered, its definition, globs and folder indexes added."""
    name = a.kind.name
    return dataclasses.replace(
        manifest,
        ignore=manifest.ignore + tuple(i for i in indexes if i not in manifest.ignore),
        kinds=manifest.kinds | {name: manifest.kinds.get(name) or (manifest.path.parent / "kinds" / f"{name}.md").resolve()},
        collections=_bound(manifest, a),
    )


def kinds_after(root: Path, answers: Answers, manifest: Manifest, files: dict[str, str]) -> dict[str, Kind]:
    """The host's kinds once the run writes `files`, host paths to their text: the new kind read
    back as `check` will read it, its logic file included. Raises DefineError, naming each problem,
    when it would not load, such as when its logic file says something the kind cannot hold."""
    after = registered(manifest, answers)
    kinds, _, broken = bind.load_kinds(after, root, {**_definitions(root, after), **files})
    name = answers.kind.name
    own = [v for v in broken if v.file in {bind.display(manifest.path.parent / "kinds" / f"{name}.md", root), bind.display(manifest.path.parent / "kinds" / name / bind.LOGIC, root)}]
    if own or name not in kinds:
        raise DefineError("the kind would not load: " + "; ".join(f"{v.file}: {v.message}" for v in own or broken))
    return kinds


_TEXTS: dict[Path, tuple[tuple[int, int, int], str]] = {}


def hosted(root: Path, manifest: Manifest, name: str) -> frozenset[str]:
    """The globs that other kinds' children bind to the kind `name`: rows define wrote for those
    kinds, so a define of `name` that does not list them in `files` keeps them."""
    kinds, _, _ = bind.load_kinds(manifest, root, _definitions(root, manifest))
    return frozenset(g for g, k in child_globs(manifest, kinds) if k == name)


def _definitions(root: Path, manifest: Manifest) -> dict[str, str]:
    """Each kind definition's text by host path, read again only when the file changed since the
    last read: a run that defines many kinds loads every kind per kind, and this keeps its reads
    to one per file and write. A file that will not read is left out, for bind to report."""
    out = {}
    for path in manifest.kinds.values():
        try:
            st = path.stat()
            key = (st.st_ino, st.st_mtime_ns, st.st_size)
            seen = _TEXTS.get(path)
            if seen is None or seen[0] != key:
                seen = _TEXTS[path] = (key, path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        out[bind.display(path, root)] = seen[1]
    return out


def homes(manifest: Manifest, targets: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """The folders a kind's skill is written in: Claude Code's, and each target's, the manifest's or
    those `targets` names for this run. Raises DefineError when a target cannot render."""
    try:
        return kindskill.homes(kindskill.targets(manifest, targets, SUBSTRATE / "library" / "adapters"))
    except RenderError as e:
        raise DefineError(f"cannot render the kind's skill: {e}") from None


def _files(home: Path, answers: Answers) -> list[tuple[Path, str]]:
    """The kind and its operations, as this version writes them from the answers."""
    name = answers.kind.name
    renders = {"create.md": render_create, "edit.md": render_edit, "transition.md": render_transition, "split.md": render_split, "merge.md": render_merge}
    own = () if answers.kind.extends else kindskill.operations(answers.kind)  # an extension's steps are its base's (D129)
    return [(home / f"{name}.md", render_kind(answers)), *((home / name / op, renders[op](answers)) for op in own)]


def _read(root: Path, data: object, manifest: Manifest, kinds: dict[str, Kind]) -> Answers:
    """The answers, read in the host `manifest` and `kinds` describe. Raises DefineError."""
    name = data.get("name") if isinstance(data, dict) else None
    answers = found(root, parse_answers(data, manifest, hosted=frozenset(g for g, k in child_globs(manifest, kinds) if k == name)))
    return dataclasses.replace(answers, children=children(manifest, kinds, answers))


def rewritten(root: Path, name: str, manifest: Manifest, kinds: dict[str, Kind]) -> dict[str, str]:
    """A kind the host defined and its operations, by host path, as this version writes them from the
    answers the host keeps beside them. Empty when it keeps none. Raises DefineError when they do not read."""
    home = manifest.path.parent / "kinds"
    file = home / name / "answers.json"
    if not file.is_file():
        return {}
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as e:  # JSON that does not parse, or bytes that are not UTF-8
        raise DefineError(f"not JSON: {e}") from None
    answers = _read(root, data, manifest, kinds)
    if answers.kind.name != name:
        raise DefineError(f"`name` is `{answers.kind.name}`, and the folder is `{name}`")
    return {bind.display(path, root): body for path, body in _files(home, answers)}


def plan(root: Path, answers: Answers, manifest: Manifest, now: str, targets: tuple[str, ...] | None = None) -> list[Step]:
    """Every file the run writes: the kind, its operations, its skill in each folder `homes` names,
    the skill of each other kind whose text the new kind changes (one that links to it or hosts it),
    and the manifest."""
    name = answers.kind.name
    home = manifest.path.parent / "kinds"
    files = _files(home, answers)
    steps = [_generated(root, path, body, now) for path, body in files]
    indexes, ignored = _indexes(root, manifest, answers)
    texts = {bind.display(path, root): body for path, body in files}
    kinds = kinds_after(root, answers, manifest, texts)
    skills = kindskill.skills(root, registered(manifest, answers), kinds, index.path(manifest), texts)
    for folder in homes(manifest, targets):
        steps.append(_generated(root, root / kindskill.path(name, folder), skills[name], now, kindskill.SOURCE))
        steps += [s for other, text in skills.items() if other != name and (s := _refreshed(root, root / kindskill.path(other, folder), text, now))]
    kind_file = bind.display(home / f"{name}.md", root)
    logic_file = bind.display(home / name / bind.LOGIC, root)
    warned = [Step(kind_file, Action.WARN, note=w) for w in answers.warnings]
    warned += [Step(logic_file, Action.WARN, note=f"`## {h}` is not a heading the logic file reads, so it is ignored") for h in kinds[name].logic.ignored]
    steps += [Step(p, Action.WRITE, render_index(p).encode(), INDEX_NOTE) for p in indexes]
    return steps + [_register(root, manifest, answers, ignored)] + warned


def _refreshed(root: Path, path: Path, body: str, now: str) -> Step | None:
    """Another kind's skill, written again when the new kind changes its text: one that links to it
    or hosts it. None when it is already that text, missing, or the host's to keep: a hand edit is
    kept, as upgrade keeps it, so defining a kind never stops at another kind's skill."""
    if not path.is_file():
        return None
    step = _generated(root, path, body, now, kindskill.SOURCE)
    if step.action is Action.CONFLICT:
        return Step(step.path, Action.KEEP, note="edited by hand, so it keeps its text; upgrade shows the change")
    return None if step.action is not Action.WRITE else step


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.define")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def load(root: Path, manifest_path: Path) -> Manifest:
    manifest, found = bind.load_manifest(manifest_path.resolve(), root.resolve())
    if manifest is None:
        raise DefineError("the manifest does not load: " + "; ".join(f"{v.file}: {v.message}" for v in found))
    _, _, broken = bind.load_kinds(manifest, root.resolve())
    if broken:
        raise DefineError("a kind of this host does not load: " + "; ".join(f"{v.file}: {v.message}" for v in broken))
    return manifest


def reindex(root: Path, manifest_path: Path) -> tuple[Step, Report]:
    """Regenerate the index, and what `check` reports once it is written."""
    root = root.resolve()
    report = check(root, manifest_path)
    file = index.path(report.manifest)
    text = index.render(root, report.manifest, report.kinds, report.instances)
    same = file.is_file() and file.read_text(encoding="utf-8") == text
    if not same:
        _write(file, text.encode())
    fresh = tuple(v for v in report.violations if v.rule_id != "index-stale")  # the index was just written
    return Step(bind.display(file, root), Action.SAME if same else Action.WRITE), dataclasses.replace(report, violations=fresh)


def write(root: Path, data: object, manifest: Manifest, now: str | None = None, targets: tuple[str, ...] | None = None, in_order: bool = False) -> tuple[list[Step], Manifest]:
    """Define one kind into the host `manifest` describes, without the index or check.

    Returns the steps and the manifest with the kind registered, for the next kind of a run
    that defines several: the run loads the host once and calls `reindex` once at its end.
    When a step conflicts, nothing is written and the manifest comes back unchanged. Raises
    DefineError, writing nothing, when the answers cannot be used. With `in_order`, each new row
    goes last: the map's draft has shown which row takes each file.
    """
    kinds, _, _ = bind.load_kinds(manifest, root, _definitions(root, manifest))
    answers = dataclasses.replace(_read(root, data, manifest, kinds), in_order=in_order)
    steps = plan(root, answers, manifest, now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), targets)
    if any(s.action is Action.CONFLICT for s in steps):
        return steps, manifest
    ignored = tuple(_indexes(root, manifest, answers)[1])
    for s in steps:
        if s.action is Action.WRITE:
            _write(root / s.path, s.data)
    return steps, registered(manifest, answers, ignored)


LIBRARY_KINDS = SUBSTRATE / "library" / "kinds"  # where the library's kinds live, each answers file beside its kind's operations


def library(answers: Path) -> dict[Path, str]:
    """A kind the library ships, as define writes it from `answers`, `library/kinds/<name>/answers.json`:
    the kind beside its operations, in `library/kinds/`, unstamped, since materialize stamps each copy
    a host takes. A text kind (TEXT_KINDS) gets its operations alone. The answers are read in Substrate's own repository, with the kind not yet registered,
    and the writer is named where a host finds it, in its library copy. Raises DefineError."""
    data = json.loads(answers.read_text(encoding="utf-8"))
    name = data.get("name") if isinstance(data, dict) else None
    if answers.resolve() != (LIBRARY_KINDS / str(name) / "answers.json").resolve():
        raise DefineError(f"{answers}: a library kind's answers are library/kinds/<name>/answers.json, for the kind they name")
    own, _ = bind.load_manifest(SUBSTRATE / ".substrate" / "manifest.md", SUBSTRATE)
    if own is None:
        raise DefineError("Substrate's own manifest does not load")
    a = found(SUBSTRATE, parse_answers(data, dataclasses.replace(own, kinds={k: v for k, v in own.kinds.items() if k != name}, collections=tuple(c for c in own.collections if c.kind != name)), reserve=False))
    a = dataclasses.replace(a, by_name=True)
    if a.writer.startswith(validate.SHIPPED + "/"):
        a = dataclasses.replace(a, writer=validate.LIBRARY_COPY + a.writer.removeprefix(validate.SHIPPED))
    renders = {"create.md": render_create, "edit.md": render_edit, "transition.md": render_transition}
    if name in TEXT_KINDS:  # its definition is written by hand, and the answers hold what its operations say beside it
        kinds, _, broken = bind.load_kinds(own, SUBSTRATE)
        if broken or name not in kinds:
            raise DefineError(f"library/kinds/{name}.md does not load, or the manifest does not register it")
        a = dataclasses.replace(a, kind=kinds[name])
        return {} if a.kind.extends else {LIBRARY_KINDS / name / op: renders[op](a) for op in kindskill.operations(a.kind)}
    return {LIBRARY_KINDS / f"{name}.md": render_kind(a), **{LIBRARY_KINDS / name / op: renders[op](a) for op in kindskill.operations(a.kind)}}


def define(root: Path, data: object, manifest_path: Path | None = None, now: str | None = None, targets: tuple[str, ...] | None = None) -> list[Step]:
    """Define one kind and, when nothing conflicts, regenerate the index.

    Raises DefineError, writing nothing, when the answers or the host cannot be used.
    """
    root = root.resolve()
    manifest = load(root, manifest_path or root / ".substrate" / "manifest.md")
    steps, _ = write(root, data, manifest, now, targets)
    if any(s.action is Action.CONFLICT for s in steps):
        return steps
    return steps + [reindex(root, manifest.path)[0]]


def unsaid(names: list[str]) -> str:
    """The question `main` ends with about new kinds that nobody said this of."""
    each = " or ".join(f"a `{n}`" for n in names)
    return f"""What should a change to {each} set off? Nobody said. Ask, put the answer where it goes, and run this again:
  - files that link to it must be read again: `"follows": true` on that link field, whatever it is called, in the answers of their kind. One named `{DEPENDS_ON}` needs no mark, and `check` keeps saying that a file is behind until someone settles it
  - files that cannot name it, such as its translations, must be read again: the same, with `"path": "docs/{{lang}}/{{page}} -> docs/en/{{page}}"` on the link, which reads it from where the file sits
  - a move runs a skill, or somebody is told: an `action` or `notify` row in `hooks`
  - an edit runs a skill: a `document-updated` row under `## Subscriptions` in its logic file, when `type == {names[0]}`
  - nothing: `"sets-off": "nothing"`"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="define", description="Write a kind and its operations into a host from the define interview's answers.")
    parser.add_argument("answers", type=Path, nargs="+", help="the interview's answers, a JSON file; several define their kinds in turn")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--library", action="store_true", help="write each kind the library ships, in library/kinds/, from its answers there")
    parser.add_argument("--targets", type=lambda v: tuple(dict.fromkeys(n.strip() for n in v.split(",") if n.strip())), metavar="A,B", help="the harnesses the kind's skill is written for in this run, such as cursor,codex, in place of the manifest's `targets`; '' writes Claude Code's alone")
    args = parser.parse_args(argv)
    if args.library:
        for file in args.answers:
            try:
                written = library(file)
            except (OSError, ValueError, DefineError) as e:
                print(f"define: {file}: {e}. Nothing of it was written.", file=sys.stderr)
                return 2
            for path, text in written.items():
                same = path.is_file() and path.read_text(encoding="utf-8") == text
                if not same:
                    _write(path, text.encode())
                print(f"  {'same' if same else 'write'} {path.relative_to(SUBSTRATE).as_posix()}")
        return 0
    manifest = args.manifest or args.root / ".substrate" / "manifest.md"
    if not manifest.is_file():
        print(f"define: no manifest at {manifest}, so Substrate is not set up here. Set it up first, with the setup skill (/substrate:setup). Nothing was written.", file=sys.stderr)
        return 2
    root = args.root.resolve()
    try:
        host = load(root, manifest)
    except DefineError as e:
        print(f"define: {e}. Nothing was written.", file=sys.stderr)
        return 2
    had, new = host.kinds, []
    for n, file in enumerate(args.answers):
        where = f"{file}: " if len(args.answers) > 1 else ""
        written = "Nothing was written." if n == 0 else "Nothing of it was written; the kinds above were."
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            steps, host = write(root, data, host, targets=args.targets)
        except (OSError, ValueError) as e:  # an unreadable file, or JSON that does not parse
            print(f"define: {where}{e}", file=sys.stderr)
            return 2
        except DefineError as e:
            print(f"define: {where}{e}. {written}", file=sys.stderr)
            return 2
        name = data["name"]
        for s in steps:
            if s.action is not Action.SAME:
                print(f"  {s.action.value} {s.path}" + (f": {s.note}" if s.note else ""))
        if any(s.action is Action.CONFLICT for s in steps):
            print(f"define: {name} not written: a file above is not define's to replace." + (" The kinds above it were." if n else ""))
            return 1
        new += [name] if name not in had and "sets-off" not in data else []
        wrote = sum(s.action is Action.WRITE for s in steps)
        print(f"define: {name}: {wrote} file{'s' if wrote != 1 else ''} written, {sum(s.action is Action.SAME for s in steps)} unchanged.")
    step, report = reindex(args.root, manifest)
    if step.action is Action.WRITE:
        print(f"  write {step.path}")
    for line in report.lines():
        print(line)
    found = len(report.violations)
    notes = len(report.notes)
    print(f"check: {found or 'no'} violation{'s' if found != 1 else ''}" + (f", {notes} note{'s' if notes != 1 else ''}" if notes else "") + ".")
    if quiet := [n for n in new if not changed.sets_off(report.kinds, n)]:
        print(unsaid(quiet))
    if not (args.root / CHECKER).is_file():
        print(f"note: the operations run `{CHECK}`, which this host lacks until Substrate is materialized into it.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
