"""`python3 -m scripts.substrate.migrate [--root HOST] [--yes PLAN]`

Move a document-plugin host onto Substrate: define one kind for each type the plugin keeps at
`.config/documents/types/<name>.md`, by the table in the define skill's
`references/from-the-document-plugin.md`, and write the report `.substrate/migration.md`.
Setup must have set Substrate up in the host first.

The command runs the whole migration in a copy of the host, prints what that changed as a plan, and
writes nothing to the host. `--yes` with the plan's id makes the same changes there, all of them or
none. Any other id writes nothing and prints the plan as it is now.

- A type whose name Substrate reserves (`define.reserved`: a kind Substrate ships, a built-in
  command, or one of Substrate's skills) becomes `local-<name>`, and the `type:` line of each of
  its files says so (D122).
- The plugin's generated skill for a type, a `.claude/skills/<type>/` whose SKILL.md says
  `generated-by: document-define` and names the type's definition, gives way to the kind's
  skill. Any other skill of that name is the owner's: it is kept, and a kind that would replace
  it is not written.
- A type's custom logic file, `<name>.skill.md`, becomes the kind's logic file, as `sidecar` writes it.
- A line the table cannot read is reported with its file and line, and the rest of the type is
  still defined. A type define refuses is reported and stops no other.

The plugin's own files stay where they are. A second run writes nothing: the report records the
host as it stands, not what one run changed. Exit 0 for a plan and when every type is a kind, 1 when
some stayed behind (the report says why) or the yes was for another plan, 2 when the host cannot be
used or an error put every file back.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import bind, define, materialize, parse, sidecar
from .children import child_glob
from .materialize import Action, Step
from .model import BUILTIN, RESERVED, Child

TYPES = sidecar.TYPES
CARRIED = RESERVED.keys() - {"depends-on", "checked-at"}  # the plugin has neither, so a type that declares one keeps its own
REPORT = ".substrate/migration.md"
SOURCE = "scripts/substrate/migrate.py"
SKILLS = Path(".claude/skills")

# The plugin's field types, as define's answers spell them. `literal` is the discriminator's.
FIELD_TYPES = {
    "string": "string", "text": "string", "datetime": "string", "date": "date",
    "link": "link", "wikilink": "link", "links": "links", "wikilinks": "links",
    "list": "list", "array": "list", "boolean": "bool", "bool": "bool",
    "number": "number", "integer": "number", "int": "number", "object": "mapping",
}
DASH = r"\s+(?:—|–|--|-)\s+"
FIELD = re.compile(r"- `([^`:]+?)\s*:\s*([^`]*)`(?:" + DASH + r"(.*))?\s*$")
SECTION = re.compile(r"- `##\s+([^`]+?)`(?:" + DASH + r"(.*))?\s*$")
PLAIN_SECTION = re.compile(r"- ([^`:]+?):\s*(.*)$")
KEY = re.compile(r"- ([A-Za-z][\w-]*)\s*:\s*(.*)$")
MOVE = re.compile(r"\s*- (\S+)\s*(?:->|→)\s*([^\s:]+):?(?:(?:" + DASH + r"|(?<=:)\s+)(.*))?\s*$")
HOOK = re.compile(r"- (\S+)\s*(?:->|→)\s*(\S+?):\s*(.*)$")
LINKS_TO = re.compile(r"(\S+)\s+via\s+(\S+)(?:" + DASH + r"(one|many)\b)?", re.I)
PLACEHOLDER = re.compile(r"\{([^}]*)\}")
QUIET = {  # keys the plugin writes that a kind takes from elsewhere, or that only the plugin's skill used
    "Identity": {"schema-version", "naming-convention"},
    "Creation": {"template-sections", "template-designed-by", "reverse-source", "note"},
    "Collection": {"filename", "index"},
}


@dataclass(frozen=True)
class Unread:
    """A line of a type definition the migration could not carry into its kind."""
    file: str
    line: int
    why: str


@dataclass(frozen=True)
class TypeDef:
    """One of the plugin's types, read: define's answers under the plugin's own names."""
    name: str
    source: str  # the definition, relative to the host
    answers: dict
    unread: tuple[Unread, ...]


def _clean(text: str) -> str:
    """Descriptive text as one table cell holds it: `|` reads as `/`."""
    return " ".join(text.replace("|", "/").split())


def _values(text: str) -> list[str]:
    """`a, b (note), c` or `a / b` as the values a, b, c."""
    out = []
    for part in re.split(r"\s*[,/]\s*", text):
        v = re.sub(r"\([^)]*\)", "", part).strip().strip("`'\"").strip()
        if v and v not in out:
            out.append(v)
    return out


def _glob(location: str) -> tuple[str, str]:
    """A Collection `location`, such as `notes/{name}.md (one per note)`, as a glob and its path."""
    path = location.split(" (", 1)[0].strip().strip("`").removeprefix("./")
    return PLACEHOLDER.sub("*", path), path


def _table(lines: list[str], start: int) -> list[dict[str, str]]:
    """The rows of the pipe table beginning at or after `start`, keyed by the header."""
    rows, header = [], None
    for line in lines[start:]:
        s = line.strip()
        if not s.startswith("|"):
            if header:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
        elif not all(set(c) <= set("-: ") for c in cells):
            rows.append(dict(zip(header, cells)))
    return rows


def read_type(text: str, source: str, name: str, types: frozenset[str] = frozenset(), at: str | None = None) -> TypeDef:
    """The answers for the type `name`, read from its definition `text` at `source`, by the table
    in `from-the-document-plugin.md`, and each line it could not carry. `types` names the host's
    other types, which a child or a facet may name. `at` is the root type's file, from `root.md`'s
    `root-location`, which a root's own definition does not name."""
    lines = text.removeprefix("\ufeff").split("\n")
    unread: list[Unread] = []
    miss = lambda n, why: unread.append(Unread(source, n + 1, why))  # noqa: E731
    identity: dict[str, str] = {}
    fields: list[dict] = []
    sections: list[dict] = []
    relations: list[tuple[int, str]] = []
    status_field, values, moves = "status", [], []
    hooks: list[tuple[int, str, str]] = []  # (line, group, text), with an action's `skill:` line joined on
    mode, phases = "template", []
    files: list[dict | str] = [at] if at else []
    children: list[dict] = []
    facets: dict[str, tuple[str, str]] = {}
    h2 = h3 = None
    sub = None  # the key a run of indented lines belongs to
    for n, line in enumerate(lines):
        s = line.strip()
        if line.startswith("## "):
            h2, h3, sub = line[3:].strip(), None, None
            if h2 in ("Collections", "Facets"):
                for row in _table(lines, n + 1):
                    if h2 == "Collections":
                        children.append({"name": row.get("collection", ""), "kind": row.get("type", ""), "path": row.get("path", "")})
                    else:
                        facets[row.get("section", "")] = (row.get("file", "").removeprefix("./"), row.get("type", ""))
            elif h2 not in ("Identity", "Fields", "Sections", "Relationships", "Lifecycle", "Lifecycle Hooks", "Creation", "Collection", "Children"):
                miss(n, f"`## {h2}` declares nothing a kind reads, so it is left out")
            continue
        if line.startswith("### "):
            h3, sub = line[4:].strip(), None
            if h2 not in ("Fields", "Sections", "Lifecycle Hooks"):
                miss(n, f"`### {h3}` under `## {h2}` declares nothing a kind reads, so it is left out")
            continue
        if not s.startswith("- ") or h2 in (None, "Collections", "Facets"):
            continue  # prose, a table, or the title
        indented = line.startswith((" ", "\t"))
        if h2 == "Identity" and not indented and (m := KEY.match(s)):
            if m[1] in ("name", "display", "description"):
                identity[m[1]] = _clean(m[2])
            elif m[1] not in QUIET["Identity"]:
                miss(n, f"`{m[1]}` in `## Identity` declares nothing a kind reads, so it is left out")
        elif h2 == "Fields" and h3:
            m = FIELD.match(s)
            if m is None:
                miss(n, "a field line that is not `` `name: type` — what it holds ``")
                continue
            fname, raw, about = m[1].split(" (", 1)[0].strip(), m[2].strip(), _clean(m[3] or "")
            if not parse.KEY.fullmatch(f"{fname}:"):
                miss(n, f"`{m[1].strip()}` is not a frontmatter key, so the field is left out")
                continue
            if raw.startswith("literal") or fname == "type" or fname in CARRIED:
                continue  # the discriminator, or a field every kind carries
            if any(f["name"] == fname for f in fields):
                miss(n, f"`{fname}` is listed twice; the first one is kept")
                continue
            field = {"name": fname, "required": h3.lower().startswith("required")}
            word = raw.split("(", 1)[0].split()[0].lower() if raw else ""
            if word == "enum":
                field |= {"type": "enum", "values": _values(raw[raw.find("(") + 1:raw.rfind(")")])}
            elif raw.lower().startswith("list of"):
                field["type"] = "list"
            elif word in FIELD_TYPES and " or " not in raw:
                field["type"] = FIELD_TYPES[word]
            else:
                field["type"] = "string"
                miss(n, f"`{fname}: {raw}` has no Substrate type, so it is read as a string")
            if about:
                field["about"] = about
            fields.append(field)
        elif h2 == "Sections" and h3:
            m = SECTION.match(s) or PLAIN_SECTION.match(s)
            if m is None:
                miss(n, "a section line that is not `` `## Heading` — what goes under it ``")
                continue
            sec = {"heading": m[1].strip(), "required": h3.lower().startswith("required")}
            if any(x["heading"] == sec["heading"] for x in sections):
                miss(n, f"`## {sec['heading']}` is listed twice; the first one is kept")
                continue
            if m[2]:
                sec["about"] = _clean(m[2])
            sections.append(sec)
        elif h2 == "Relationships" and not indented:
            if s.startswith("- links-to:"):
                relations.append((n, s.split(":", 1)[1].strip()))
            elif not s.startswith("- linked-from:"):
                miss(n, "a relationship that is neither `links-to` nor `linked-from`")
        elif h2 == "Lifecycle":
            if indented and sub == "transitions":
                m = MOVE.match(line)
                if m is None:
                    miss(n, "a transition that is not `from -> to — when`")
                else:
                    moves.append((n, m[1], m[2], _clean(m[3] or "")))
            elif (m := KEY.match(s)) and not indented:
                sub = m[1]
                if m[1] == "status-field":
                    word = re.match(r"`?([\w-]+)", m[2].strip())
                    status_field = word[1] if word else "status"
                elif m[1] == "values":
                    values = _values(m[2])
                elif m[1] == "transitions":
                    for part in filter(None, (p.strip() for p in m[2].split(","))):
                        if (mm := MOVE.match("- " + part)):
                            moves.append((n, mm[1], mm[2], ""))
                else:
                    miss(n, f"`{m[1]}` in `## Lifecycle` declares nothing a kind reads, so it is left out")
            elif not indented:
                miss(n, "a lifecycle line that is not `status-field`, `values` or `transitions`")
        elif h2 == "Lifecycle Hooks" and h3:
            if indented and hooks and s.startswith("- skill:"):
                hooks[-1] = (hooks[-1][0], hooks[-1][1], hooks[-1][2] + " || " + s[2:])
            elif not indented:
                hooks.append((n, h3.lower(), s))
        elif h2 == "Creation":
            if indented and sub == "conversational-phases":
                if (m := KEY.match(s)):
                    phases.append({"phase": m[1], "asks": _clean(m[2]) or m[1]})
                else:
                    miss(n, "a conversational phase that is not `phase: what it asks`")
            elif (m := KEY.match(s)) and not indented:
                sub = m[1]
                if m[1] == "mode":
                    word = m[2].strip().split()[0].strip("`;,.").lower() if m[2].strip() else ""
                    if word in ("template", "conversational", "reverse"):
                        mode = "template" if word == "reverse" else word
                    else:
                        miss(n, f"mode `{m[2].strip()}` is not template, conversational or reverse, so the kind is created from a template")
                elif m[1] not in QUIET["Creation"] and m[1] != "conversational-phases":
                    miss(n, f"`{m[1]}` in `## Creation` declares nothing a kind reads, so it is left out")
        elif h2 == "Collection" and not indented and (m := KEY.match(s)):
            if m[1] in ("location", "location-fallback"):
                glob, path = _glob(m[2])
                if not glob.endswith(".md"):
                    miss(n, f"`{m[2].strip()}` names no markdown file, so it binds nothing")
                    continue
                if any((f if isinstance(f, str) else f["glob"]) == glob for f in files):
                    continue
                named = PLACEHOLDER.findall(path)
                files.append({"glob": glob, "path": path, "named": named} if named else glob)
            elif m[1] not in QUIET["Collection"]:
                miss(n, f"`{m[1]}` in `## Collection` declares nothing a kind reads, so it is left out")
        elif h2 == "Children" and not indented and (m := KEY.match(s)):
            kind = m[1] if m[1] in types else m[1].rstrip("s") if m[1].rstrip("s") in types else ""
            if kind:
                children.append({"name": m[1], "kind": kind, "path": m[2].split(" (", 1)[0].strip().strip("`"), "line": n})
            else:
                miss(n, f"the child `{m[1]}` names no type; give it a row in a `## Collections` table")

    names = {f["name"] for f in fields}
    for n, text_ in relations:
        m = LINKS_TO.match(text_)
        if m is None:
            miss(n, "a `links-to` line that is not `type via field — one|many — about`")
            continue
        target, via, card = m[1].strip("`"), m[2].strip("`"), (m[3] or "").lower()
        field = next((f for f in fields if f["name"] == via), None)
        if field is None:
            miss(n, f"`links-to` names the field `{via}`, which `## Fields` lacks")
            continue
        if field["type"] not in ("link", "links"):
            field["type"] = "links" if card == "many" else "link"
        elif card == "many":
            field["type"] = "links"
        field["target"] = target

    for f in fields:  # a link the Relationships give no type is text, as the plugin's checker reads it
        if f["type"] in ("link", "links") and "target" not in f:
            f["type"] = "string" if f["type"] == "link" else "list"
            miss(next((n for n, line in enumerate(lines) if line.strip().startswith(f"- `{f['name']}")), 0), f"`{f['name']}` is a link no `links-to` line gives a type, so it is read as text")

    home = next((PLACEHOLDER.sub("*", folder) + "/" if "/" in (place := f if isinstance(f, str) else f["path"]) and (folder := place.rsplit("/", 1)[0]) else ""
                 for f in files), None) if files else None
    kept_children = []
    for c in children:  # a Collections path is from the host's folder already; a Children path is from the root
        line = c.pop("line", None)
        path = c["path"]
        if line is not None:
            here = PLACEHOLDER.sub("*", path)
            if home is not None and re.fullmatch(re.escape(home).replace(r"\*", "[^/]*") + ".*", here):
                path = "./" + "/".join(path.split("/")[home.count("/"):])
            else:
                miss(line, f"the child `{c['name']}` lies outside the folder of a file of this type, so it is left out")
                continue
        elif not path.startswith("./"):
            path = "./" + path
        kept_children.append(c | {"path": path})
    children = kept_children

    answers: dict = {"name": name}
    if identity.get("name", name) != name:
        miss(0, f"`## Identity` names `{identity['name']}`, and the file names `{name}`; the kind takes the file's name")
    for key in ("display", "description"):
        if identity.get(key):
            answers[key] = identity[key]
    answers.setdefault("description", f"The {name} type, from the document plugin")
    if files:  # a path places a new file only when its every placeholder is a field
        answers["files"] = [f if isinstance(f, str) else {"glob": f["glob"], "path": f["path"]} if set(f["named"]) <= names else f["glob"] for f in files]
    if facets:
        for sec in sections:
            if sec["heading"] in facets:
                file, kind = facets.pop(sec["heading"])
                sec |= {"file": file, "kind": kind}
        for heading in facets:
            miss(0, f"the facet `{heading}` is no section of `## Sections`, so it is left out")

    status = next((f for f in fields if f["name"] == status_field), None)
    if not values and moves:  # no `values` line: the status field's values, or the states the moves name
        values = list(status.get("values", ())) if status and status["type"] == "enum" else list(dict.fromkeys(v for _, a, b, _ in moves for v in (a, b) if v != "*" and re.fullmatch(r"[\w-]+", v)))
    if values:
        known = set(values)
        kept = []
        for n, a, b, when in moves:
            froms = [v for v in values if v != b] if a == "*" else [a]
            if b not in known or any(f not in known for f in froms):
                miss(n, f"`{a} -> {b}` names a status `values` lacks, so it is left out")
                continue
            kept += [{"from": f, "to": b, **({"when": when} if when else {})} for f in froms]
        if status is None:
            status = {"name": status_field, "required": True}
            fields.append(status)
        status |= {"type": "enum", "values": values}
        if kept and not status["required"]:
            status["required"] = True
            miss(next((n for n, line in enumerate(lines) if line.strip().startswith(f"- `{status_field}")), 0), f"`{status_field}` is optional, and a lifecycle's field is required, so it is required")
        if kept:
            reached = {m["to"] for m in kept}
            start = list(dict.fromkeys([values[0], *(v for v in values if v not in reached)]))
            answers["lifecycle"] = {"field": status_field, "start": start, "moves": kept}
    elif moves:
        miss(moves[0][0], "transitions that name no status, so the kind has no lifecycle")

    hook_rows = []
    for n, group, text_ in hooks:
        m = HOOK.match(text_)
        if m is None or "lifecycle" not in answers:
            miss(n, "a hook that is not `from -> to: what it does`" if m is None else "a hook on a type with no lifecycle, so it is left out")
            continue
        a, b, rest = m[1], m[2], m[3].strip()
        rest, _, joined = rest.partition(" || ")
        rest = rest if group.startswith("guard") else _clean(rest)
        skill = (joined or rest).split("skill:", 1)[1].strip() if "skill:" in (joined or rest) else ""
        if group.startswith("guard"):
            row = {"hook": "guard"} | ({"skill": skill} if skill and rest.startswith("skill:") else {})
            if "skill" not in row:
                does, _, message = rest.partition(" | ")
                row |= {"does": _clean(does)} | ({"message": _clean(message).strip("\"'")} if message else {})
        elif group.startswith("action"):
            if not skill:
                miss(n, "an action that names no skill, so it is left out")
                continue
            row = {"hook": "action", "skill": skill} | ({"does": rest} if rest and not rest.startswith("skill:") else {})
        elif group.startswith("notification"):
            row = {"hook": "notify", "does": rest}
        else:
            miss(n, f"a hook under `### {group}`, which is not Guards, Actions or Notifications")
            continue
        hook_rows.append({"from": a, "to": b, **row})

    answers["fields"] = fields
    if sections:
        answers["sections"] = sections
    if hook_rows:
        answers["hooks"] = hook_rows
    answers["mode"] = mode
    if phases and mode == "conversational":
        answers["phases"] = phases
    if children:
        answers["children"] = children
    return TypeDef(name, source, answers, tuple(sorted(unread, key=lambda u: u.line)))


def local_name(name: str) -> str:
    """The kind's name: the type's, or `local-<name>` where Substrate reserves it (D122)."""
    return f"local-{name}" if name in BUILTIN or define.reserved(name) else name


def renamed(answers: dict, names: dict[str, str]) -> dict:
    """`answers` with every type it names, its own included, under its kind's name."""
    a = {**answers, "name": names.get(answers["name"], answers["name"])}
    a["fields"] = [f | ({"target": names[f["target"]]} if f.get("target") in names else {}) for f in answers.get("fields", [])]
    for key, field in (("sections", "kind"), ("children", "kind")):
        if key in answers:
            a[key] = [r | ({field: names[r[field]]} if r.get(field) in names else {}) for r in answers[key]]
    return a


def generated_skill(root: Path, name: str) -> bool:
    """Whether `.claude/skills/<name>/` is the plugin's generated skill for the type `name`."""
    skill = root / SKILLS / name / "SKILL.md"
    if not skill.is_file():
        return False
    try:
        fm = parse.parse_document(skill.read_text(encoding="utf-8")).frontmatter
    except (parse.ParseError, UnicodeDecodeError):
        return False
    return fm.get("generated-by") == "document-define" and str(fm.get("type-definition", "")).removeprefix("./") == (TYPES / f"{name}.md").as_posix()


def retype(root: Path, old: str, new: str, discriminator: str, write: bool = True) -> list[str]:
    """Rewrite `<discriminator>: old` as `<discriminator>: new` in the frontmatter of each markdown
    file under `root` outside its dot folders. Returns the files it rewrote, or with `write` False,
    the files it would rewrite."""
    line = re.compile(rf"^{re.escape(discriminator)}:[ \t]*(['\"]?){re.escape(old)}\1[ \t]*$", re.M)
    done = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules")
        for f in sorted(files):
            if not f.endswith(".md"):
                continue
            path = Path(folder) / f
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if not text.startswith("---"):
                continue
            end = text.find("\n---", 3)
            if end < 0 or not line.search(text[:end]):
                continue
            if write:
                path.write_text(line.sub(f"{discriminator}: {new}", text[:end], count=1) + text[end:], encoding="utf-8")
            done.append(path.relative_to(root).as_posix())
    return done


def _order(defs: list[TypeDef]) -> list[TypeDef]:
    """The types with each one a facet names before the type that names it, else by name."""
    left, out = sorted(defs, key=lambda d: d.name), []
    while left:
        ready = [d for d in left if all(s.get("kind") in {o.name for o in out} or s.get("kind") not in {x.name for x in left} for s in d.answers.get("sections", []))] or left[:1]
        out.append(ready[0])
        left.remove(ready[0])
    return out


@dataclass
class Outcome:
    kinds: list[tuple[str, str]] = dataclasses.field(default_factory=list)  # (kind, definition)
    renames: list[tuple[str, str, str]] = dataclasses.field(default_factory=list)  # (type, kind, why)
    refused: list[tuple[str, str]] = dataclasses.field(default_factory=list)  # (type, why)
    unread: list[Unread] = dataclasses.field(default_factory=list)
    kept: list[tuple[str, str]] = dataclasses.field(default_factory=list)  # (skill folder, why the owner keeps it)
    log: list[str] = dataclasses.field(default_factory=list)  # what this run changed, and define's warnings


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _undeclared(report, kinds: set[str]) -> dict[tuple[str, str], int]:
    """(kind, key) -> the files of a migrated kind whose frontmatter holds a key the kind does not declare (D136)."""
    kind_of = {i.path: i.kind for i in report.instances}
    out: dict[tuple[str, str], int] = {}
    for v in report.violations:
        kind = kind_of.get(v.file) if v.rule_id == "field-unknown" else None
        m = re.search(r"declares no field `([^`]+)`", v.message) if kind in kinds else None
        if m:
            out[(kind, m[1])] = out.get((kind, m[1]), 0) + 1
    return out


def render_report(out: Outcome, counts: dict[str, int], typed: dict[str, int], read: int, undeclared: dict[tuple[str, str], int] | None = None) -> str:
    """The report: `counts` holds the files each kind binds, `typed` the files whose `type:` line names it,
    `undeclared` the files that hold each key a kind does not declare."""
    lines = ["# Migration from the document plugin", "",
             f"Substrate read {read} type definition{'s' if read != 1 else ''} in `{TYPES.as_posix()}/` and keeps a kind for each it could define. The plugin's files stay where they are; Substrate reads its own kinds from now on.", "",
             "## Kinds", "", "| Kind | Definition | Files it binds |", "|---|---|---|"]
    lines += [f"| {k} | {_cell(src)} | {counts.get(k, 0)} |" for k, src in sorted(out.kinds)] or ["| none | | |"]
    lines += ["", "## Renames", "", "Each type here takes `local-<name>`, since its own name reaches a command first, and each of its files says so on its `type:` line.", "", "| Type | Kind | Why | Files typed with the new name |", "|---|---|---|---|"]
    lines += [f"| {t} | {k} | {_cell(why)} | {typed.get(k, 0)} |" for t, k, why in sorted(out.renames)] or ["| none | | | |"]
    if out.kept:
        lines += ["", "## Skills kept", "", "The owner's own skills under a renamed type's old name. The migration leaves them be.", "", "| Skill | Why |", "|---|---|"]
        lines += [f"| {_cell(k)} | {_cell(why)} |" for k, why in sorted(out.kept)]
    lines += ["", "## Keys no kind declares", "", "Frontmatter keys the files of a kind hold and its definition never names. Substrate reports each as `field-unknown`. Declare a key as a field of its kind, or take it out of the files.", "", "| Kind | Key | Files |", "|---|---|---|"]
    lines += [f"| {k} | `{_cell(key)}` | {n} |" for (k, key), n in sorted((undeclared or {}).items(), key=lambda x: (x[0][0], -x[1], x[0][1]))] or ["| none | | |"]
    lines += ["", "## Not migrated", "", "| Type | Why |", "|---|---|"]
    lines += [f"| {t} | {_cell(why)} |" for t, why in sorted(out.refused)] or ["| none | |"]
    lines += ["", "## Lines not read", "", "| File | Line | Why |", "|---|---|---|"]
    lines += [f"| {_cell(u.file)} | {u.line} | {_cell(u.why)} |" for u in sorted(out.unread, key=lambda u: (u.file, u.line))] or ["| none | | |"]
    return "\n".join(lines) + "\n"


def root_type(root: Path) -> tuple[str | None, str | None]:
    """The root type and its file, from `root.md`'s `root-type` and `root-location`. The plugin's
    canonical layout places every other type from the root's `## Collections`, so the root's file is
    where they start."""
    found = root / TYPES.parent / "root.md"
    if not found.is_file():
        return None, None
    keys = {m[1]: m[2].strip().strip("`") for line in found.read_text(encoding="utf-8").splitlines() if (m := KEY.match(line.strip()))}
    at = keys.get("root-location", "").removeprefix("./") or None
    return keys.get("root-type") or None, at if at and at.endswith(".md") else None


def placed(defs: list[TypeDef], fields_of: dict[str, set[str]]) -> list[TypeDef]:
    """Each type that names no location of its own takes the folders another type's children put
    it in, as its own files: the glob, and the path where every placeholder is a field of it. In
    the plugin's canonical layout the root's Collections place every other type, and a kind that
    knew none of its folders told an agent its file may sit anywhere (D145)."""
    given: dict[str, list] = {}
    for d in defs:
        for host in d.answers.get("files", []):
            glob = host if isinstance(host, str) else host["glob"]
            for c in d.answers.get("children", []):
                child = Child(c["name"], c["kind"], c["path"])
                path = re.sub(r"^\./", "", c["path"])
                folder = glob.rpartition("/")[0]
                path = f"{folder}/{path}" if folder else path
                found = child_glob(glob, child)
                entry = {"glob": found, "path": path} if set(PLACEHOLDER.findall(path)) <= fields_of.get(c["kind"], set()) else found
                given.setdefault(c["kind"], []).append(entry)
    out = []
    for d in defs:
        if d.answers.get("files") or d.name not in given:
            out.append(d)
            continue
        out.append(dataclasses.replace(d, answers=d.answers | {"files": list({(e if isinstance(e, str) else e["glob"]): e for e in given[d.name]}.values())}))
    return out


def migrate(root: Path, manifest_path: Path | None = None, now: str | None = None) -> Outcome:
    """Migrate the host at `root`; see the module's text. Raises define.DefineError when the host
    cannot be used, writing nothing."""
    root = root.resolve()
    manifest_path = manifest_path or root / ".substrate" / "manifest.md"
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    host = define.load(root, manifest_path)
    folder = root / TYPES
    paths = sorted(p for p in folder.glob("*.md") if not p.name.endswith(".skill.md")) if folder.is_dir() else []
    types = frozenset(p.stem for p in paths)
    top, at = root_type(root)
    defs = [read_type(p.read_text(encoding="utf-8"), (TYPES / p.name).as_posix(), p.stem, types, at if p.stem == top else None) for p in paths]
    names = {t: local_name(t) for t in types}
    fields_of = {d.name: {f["name"] for f in d.answers.get("fields", [])} for d in defs}
    for i, d in enumerate(defs):  # a child's path names fields of the child's type, or the child is left out
        kept, lost = [], []
        for c in d.answers.get("children", []):
            missing = [p for p in PLACEHOLDER.findall(c["path"]) if c["kind"] in fields_of and p not in fields_of[c["kind"]]]
            (lost if missing else kept).append((c, missing))
        if lost:
            defs[i] = dataclasses.replace(d, answers=d.answers | {"children": [c for c, _ in kept]},
                                          unread=d.unread + tuple(Unread(d.source, 0, f"the child `{c['name']}` names `{{{m[0]}}}`, which is no field of {c['kind']}, so it is left out") for c, m in lost))
    defs = placed(defs, fields_of)
    out = Outcome()
    for d in _order(defs):
        out.unread += d.unread
        kind = names[d.name]
        data = renamed(d.answers, names) | {"typed": True}  # a plugin type's folder binds only the files that name it (D135)
        try:
            define.parse_answers(data, host, hosted=define.hosted(root, host, kind))
        except define.DefineError as e:
            out.refused.append((d.name, str(e)))
            continue
        aside = Path(tempfile.mkdtemp(prefix="migrate-"))
        moved = []
        for old in dict.fromkeys((d.name, kind)):
            if generated_skill(root, old):
                shutil.move(str(root / SKILLS / old), aside / old)
                moved.append(old)
        logic = root / TYPES / f"{d.name}.skill.md"
        dest = root / ".substrate" / "kinds" / kind / bind.LOGIC
        wrote = False
        try:
            if logic.is_file():
                text = sidecar.translate(logic.read_text(encoding="utf-8").removeprefix("\ufeff"), (TYPES / logic.name).as_posix())
                sidecar.read(text, (TYPES / logic.name).as_posix())
                if dest.is_file() and dest.read_text(encoding="utf-8") != text:
                    raise define.DefineError(f"{dest.relative_to(root).as_posix()} holds other text than {logic.name} gives")
                if not dest.is_file():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(text, encoding="utf-8")
                    wrote = True
            steps, host = define.write(root, data, host, now)
        except (define.DefineError, sidecar.Refused) as e:
            steps, why = None, str(e)
        else:
            conflict = next((s for s in steps if s.action is define.Action.CONFLICT), None)
            why = f"{conflict.path}: {conflict.note}" if conflict else ""
        if why:
            for old in moved:
                shutil.move(str(aside / old), root / SKILLS / old)
            if wrote:
                dest.unlink()
                if not any(dest.parent.iterdir()):
                    dest.parent.rmdir()
            shutil.rmtree(aside, ignore_errors=True)
            out.refused.append((d.name, why))
            continue
        shutil.rmtree(aside, ignore_errors=True)
        if wrote:
            out.log.append(f"  write {dest.relative_to(root).as_posix()}: from {logic.name}")
        out.log += [f"  remove {(SKILLS / old).as_posix()}/: the plugin's generated skill for {d.name}" for old in moved]
        ahead = set(names.values())  # a link to a kind this run defines resolves once the run ends
        out.log += [f"  {s.action.value} {s.path}" + (f": {s.note}" if s.note else "") for s in steps if s.action is not define.Action.SAME
                    and not (s.action is define.Action.WARN and (m := re.search(r"(?:target|kind) `([^`]+)` is not a kind", s.note)) and m[1] in ahead)]
        out.kinds.append((kind, d.source))
        if kind != d.name:
            out.renames.append((d.name, kind, define.reserved(d.name) or f"`{d.name}` is built in"))
            for f in retype(root, d.name, kind, host.discriminator):
                out.log.append(f"  retype {f}: {d.name} -> {kind}")
            if (root / SKILLS / d.name).is_dir():
                out.kept.append(((SKILLS / d.name).as_posix() + "/", f"not the plugin's generated skill, so it is the owner's; `/{d.name}` reaches a command before it"))
    step, report = define.reindex(root, host.path)
    if step.action is define.Action.WRITE:
        out.log.append(f"  write {step.path}")
    counts: dict[str, int] = {}
    for inst in report.instances:
        counts[inst.kind] = counts.get(inst.kind, 0) + 1
    typed = {k: len(retype(root, k, k, host.discriminator, write=False)) for _, k, _ in out.renames}
    undeclared = _undeclared(report, {k for k, _ in out.kinds})
    written = define._generated(root, root / REPORT, render_report(out, counts, typed, len(defs), undeclared), now, SOURCE)
    if written.action is define.Action.WRITE:
        define._write(root / REPORT, written.data)
        out.log.append(f"  write {REPORT}")
    elif written.action is define.Action.CONFLICT:
        out.log.append(f"  conflict {REPORT}: {written.note}")
    return out


def rehearse(root: Path, now: str) -> tuple[Outcome, tuple[Step, ...]]:
    """Migrate a copy of the host, and return the outcome with the writes and deletes that would make
    the host the same. The copy links to each file but the markdown, which a migration writes in place."""
    def copy(src: str, dst: str) -> None:
        if src.endswith(".md"):
            shutil.copy(src, dst)
        else:
            os.symlink(src, dst)

    root = root.resolve()
    with tempfile.TemporaryDirectory(prefix="migrate-") as tmp:
        there = Path(tmp).resolve() / root.name
        shutil.copytree(root, there, symlinks=True, ignore=lambda folder, names: [".git"] if Path(folder) == root else [], copy_function=copy)
        out = migrate(there, now=now)
        steps = []
        for folder, _, files in os.walk(there):
            for f in files:
                path = Path(folder) / f
                rel = path.relative_to(there)
                if path.is_symlink():  # a link this made, or the host's own
                    continue
                data = path.read_bytes()
                if not (root / rel).is_file() or (root / rel).read_bytes() != data:
                    steps.append(Step(rel.as_posix(), Action.WRITE, data, os.access(path, os.X_OK)))
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if Path(folder, d) != root / ".git"]
            gone = [(Path(folder) / f).relative_to(root) for f in files]
            steps += [Step(rel.as_posix(), Action.DELETE) for rel in gone if not os.path.lexists(there / rel)]
    return out, tuple(sorted(steps, key=lambda s: s.path))


def _counted(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def summary(out: Outcome) -> str:
    return f"{_counted(len(out.kinds), 'kind')}, {len(out.renames)} renamed, {len(out.refused)} not migrated, {_counted(len(out.unread), 'line')} not read"


def render_plan(root: Path, out: Outcome, steps: tuple[Step, ...], plan: str) -> str:
    """What a yes would do, as a person reads it."""
    behind = ["", "These stay behind, each until its reason is gone:", "", *(f"- `{t}`: {why}" for t, why in out.refused)] if out.refused else []
    if not steps:
        return "\n".join([f"Nothing to do. Every type of the document plugin that can be a kind is one: {summary(out)}. See {REPORT}.", *behind]) + "\n"
    added, changed = ([s.path for s in steps if s.action is Action.WRITE and (root / s.path).is_file() is there] for there in (False, True))
    removed = [s.path for s in steps if s.action is Action.DELETE]
    renamed = {t: k for t, k, _ in out.renames}
    retyped = [line.split(": ", 1)[0].removeprefix("  retype ") for line in out.log if line.startswith("  retype ")]
    replaced = [line.split(": ", 1)[0].removeprefix("  remove ").rstrip("/") for line in out.log if line.startswith("  remove ")]
    lines = [f"# Migration plan {plan}", "", f"A yes would turn {_counted(len(out.kinds), 'type')} of the document plugin into types of Substrate. It changes {_counted(len(steps), 'file')}: {len(added)} added, {len(changed)} changed, {len(removed)} removed.", "",
             "| The plugin's type | Becomes |", "|---|---|", *(f"| `{Path(src).stem}` | `{kind}` |" for kind, src in sorted(out.kinds, key=lambda k: k[1]))]
    if renamed:
        lines += ["", f"{', '.join(f'`{t}`' for t in renamed)} {'takes' if len(renamed) == 1 else 'take'} a new name, since a command has the old one. So the `type:` line changes in {_counted(len(retyped), 'file')} of yours:", "", *(f"- `{f}`" for f in retyped)]
    if replaced:
        lines += ["", "These skills, which the document plugin wrote, give way to Substrate's:", "", *(f"- `{f}`" for f in replaced)]
    lines += behind
    if out.unread:
        lines += ["", f"{_counted(len(out.unread), 'line')} of the old definitions cannot carry over. `{REPORT}` will name each."]
    lines += ["", "The plugin's own files stay where they are, and so does every other file of yours.", "", f"Nothing is written yet. On a yes, run this again with `--yes {plan}`."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="migrate", description=__doc__.split("\n\n")[1])
    ap.add_argument("--root", type=Path, default=Path.cwd(), help="the host (default: the current folder)")
    ap.add_argument("--yes", metavar="PLAN", help="write the plan with this id, which a person saw and agreed to")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    if not (root / materialize.MANIFEST).is_file():
        print("migrate: Substrate is not set up here. Set it up first, with the setup skill (/substrate:setup). Nothing was written.", file=sys.stderr)
        return 2
    try:
        out, steps = rehearse(root, "1970-01-01T00:00:00Z")
        plan = hashlib.sha256(repr([(s.path, s.action.value, s.data) for s in steps]).encode()).hexdigest()[:8]
        if args.yes != plan or not steps:
            if args.yes and steps:
                print(f"The repository or the plugin has changed since plan {args.yes} was shown, so nothing was written. Here is the plan as it is now.\n")
            print(render_plan(root, out, steps, plan), end="")
            return 1 if (args.yes if steps else out.refused) else 0
        out, steps = rehearse(root, materialize.utc_now())
    except define.DefineError as e:
        print(f"migrate: {e}. Nothing was written.", file=sys.stderr)
        return 2
    try:
        materialize.apply(root, steps)
    except OSError as e:
        print(f"migrate: {e}\nEvery file and folder is back: they are as they were.", file=sys.stderr)
        return 2
    for line in out.log:
        print(line)
    print(f"migrate: {summary(out)}; see {REPORT}.")
    return 1 if out.refused else 0


if __name__ == "__main__":
    sys.exit(main())
