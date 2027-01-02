"""`python3 -m scripts.substrate bring-in [--root ROOT] [--manifest PATH] --kind NAME [PATH ...]`
`python3 -m scripts.substrate bring-in [--root ROOT] [--manifest PATH] --apply DRAFT [--dry-run]`

Make files written without Substrate files of a kind, with their content kept.

The first form prints a draft and writes nothing. Each PATH is a text file or a folder of them, in the
host or outside it. With no PATH it takes the kind's own files that fail `check`, which is what
binding old files to a new kind leaves. The draft is JSON, one entry per file:

    from, sha256  the file, and the content the draft was made from
    to            where the new file goes. The same path types the file in place
    fields        frontmatter to set on top of what the file has
    sections      the new file's `##` sections, in order. {"heading", "line"} is the file's text from
                  that line to the next line another entry names. {"heading", "text"} is new text.
                  Entries with one heading become one section. Text above every `line` stays on top
    outline       the file's headings with their lines, for reading
    todo          what `check` would still report, for reading

--apply reads an edited draft and writes each file that keeps its content and passes its kind's
rules. It writes no other file, and says why. Kept means that every line of the text is in the new
file. Only a heading's level and case may change, and the case of an enum's value. A heading that a
section renames stays under the section as a smaller heading. Frontmatter the new file does not
carry stays at its end, as it was.
A value or text that the file did not hold marks the new file `inferred: true`, unless the draft's
`fields` set `inferred`. No original is changed or removed, except a file typed in place, and no
other file is overwritten.

Exit 0 on success, 1 when a file was refused, 2 when the run cannot start.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import bind, guard, heard, parse, validate
from .git import Git
from .enrich import EnrichError, Host, new_id, place
from .lint import MDLINK
from .model import BUILTIN, Field, FieldType, Format, Instance, Kind, Source, Violation

TEXT = (".md", ".markdown", ".txt")
HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
TOP_KEY = re.compile(rf"({parse.WORD.pattern}):(?: |$)")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9-]*")
ORIGINAL = "Original frontmatter"


class Refused(ValueError):
    """This file cannot be brought in as its draft says. Nothing was written for it."""


# ---------------------------------------------------------------- reading a file


@dataclass(frozen=True)
class Original:
    """A file as it was."""

    sha256: str
    raw: str | None  # its frontmatter block, None when it has none
    frontmatter: Mapping[str, object] | None  # None when it has none, or `raw` does not parse
    lines: tuple[str, ...]  # its body
    first: int  # the file line the body starts on

    @classmethod
    def read(cls, path: Path) -> Original:
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = "\0"
        except (OSError, ValueError) as e:  # ValueError: a NUL in the name
            raise Refused(f"cannot be read: {e}") from None
        if "\0" in text:
            raise Refused("is not UTF-8 text; convert it to markdown first")
        text = _newlines(text)
        try:
            raw, body, first = parse.split_frontmatter(text)
        except parse.FrontmatterError:  # a `---` that nothing closes is a rule across the page
            raw, body, first = None, text.removeprefix("\ufeff"), 1
        try:
            frontmatter = None if raw is None else parse.parse_frontmatter(raw, [])
        except parse.ParseError:
            frontmatter = None
        return cls(hashlib.sha256(data).hexdigest(), raw, frontmatter, tuple(body.split("\n")), first)


def _newlines(text: str) -> str:
    """The text with each line break as `check` reads it from a file: a lone carriage return is one."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def headings(lines: Iterable[str]) -> dict[int, tuple[int, str]]:
    """Index -> (level, words) of each heading outside a code fence."""
    out: dict[int, tuple[int, str]] = {}
    for n, (line, code) in enumerate(_coded(lines)):
        m = None if code else HEADING.fullmatch(line)
        if m:
            out[n] = (len(m[1]), m[2] or "")
    return out


def _coded(lines: Iterable[str]) -> list[tuple[str, bool]]:
    """Each line, and whether it is in a code fence or opens or closes one, as parse_document reads it."""
    return [(line, inside or opens) for line, inside, opens in _fenced(lines)]


def _fenced(lines: Iterable[str]) -> list[tuple[str, bool, bool]]:
    """Each line, whether a code fence is open before it, and whether it opens one."""
    out, fence = [], None
    for line in lines:
        m = parse.FENCE.match(line)
        if fence is None:
            fence = m[1] if m else None
            out.append((line, False, m is not None))
            continue
        out.append((line, True, False))
        if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not line[m.end():].strip():
            fence = None
    return out


# ---------------------------------------------------------------- what counts as kept


def _norm(name: str) -> str:
    return re.sub(r"[\s_]+", "-", name.strip()).casefold()


def _plain(value: object) -> object:
    """A value as two ways to write it compare equal, such as a date and its text."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value if value is None or isinstance(value, bool) else str(value)


def _same(field: Field | None, one: object, other: object) -> bool:
    """Whether two values say the same in the field. Only an enum's closed list makes case mean nothing."""
    if field and field.type is FieldType.ENUM:
        return str(one).casefold() == str(other).casefold()
    return _plain(one) == _plain(other)


def _carried(key: str, value: object, frontmatter: Mapping[str, object], kind: Kind) -> bool:
    return any(_norm(k) == _norm(key) and _same(kind.field(k), v, value) for k, v in frontmatter.items())


def _content(lines: Iterable[str]) -> Counter:
    """The lines that say something, a heading by its words alone."""
    lines = list(lines)
    heads = headings(lines)
    return Counter(("#", heads[n][1].casefold()) if n in heads else ("", line.rstrip()) for n, line in enumerate(lines) if line.strip())


def lost(original: Original, text: str, kind: Kind) -> list[str]:
    """Each line of the original that `text` does not hold, read from the two files alone."""
    raw, body, _ = parse.split_frontmatter(text)
    gone = [line for _, line in (_content(original.lines) - _content(body.split("\n"))).elements()]
    if original.raw and original.raw not in body:
        now = parse.parse_frontmatter(raw, []) if raw is not None else {}
        if original.frontmatter is None:
            gone += original.raw.split("\n")
        else:
            gone += [k for k, v in original.frontmatter.items() if not _carried(k, v, now, kind)]
    return gone


# ---------------------------------------------------------------- writing the new file


def _value(value: object) -> str:
    if isinstance(value, str) and WORD.fullmatch(value) and value not in parse.RESERVED:
        return value
    return json.dumps(value, ensure_ascii=False)


def _entries(raw: str) -> list[tuple[str, list[str]]]:
    """Each top-level key with the lines that hold it, comments above the first under ''."""
    out: list[tuple[str, list[str]]] = [("", [])]
    for line in raw.split("\n"):
        m = TOP_KEY.match(line)
        if m:
            out.append((m[1], [line]))
        else:
            out[-1][1].append(line)
    return out


def _frontmatter(original: Original, fields: Mapping[str, object], drop: set[str], kind: Kind) -> tuple[list[str], bool]:
    """The new frontmatter's lines, and whether it carries all the original's said."""
    if original.frontmatter is None:
        return [f"{k}: {_value(v)}" for k, v in fields.items()], not original.raw
    out, whole, left = [], True, dict(fields)
    for key, lines in _entries(original.raw or ""):
        if key not in drop and key not in left:
            out += lines
            continue
        if key in left:
            out.append(f"{key}: {_value(left.pop(key))}")
        whole = whole and _carried(key, original.frontmatter[key], fields, kind) and "#" not in "\n".join(lines)
    return out + [f"{k}: {_value(v)}" for k, v in left.items()], whole


def _blocks(original: Original, sections: list[dict]) -> tuple[list[str], list[tuple[dict, list[str], int]]]:
    """The text above every section, and each section with its lines and where they started."""
    starts: dict[int, None] = {}
    inside = [open_ for _, open_, _ in _fenced(original.lines)]
    for s in sections:
        if "line" not in s:
            continue
        at = s["line"] - original.first
        if not 0 <= at < len(original.lines):
            raise Refused(f"section `{s['heading']}` starts at line {s['line']}, which is not a line of the text")
        if at in starts:
            raise Refused(f"two sections start at line {s['line']}")
        if inside[at]:
            raise Refused(f"section `{s['heading']}` starts at line {s['line']}, inside a code block")
        starts[at] = None
    order = sorted(starts)
    end = dict(zip(order, [*order[1:], len(original.lines)]))
    out = []
    for s in sections:
        at = s["line"] - original.first if "line" in s else -1
        out.append((s, list(original.lines[at:end[at]]) if at >= 0 else _newlines(s["text"]).strip("\n").split("\n"), at))
    return list(original.lines[: order[0]] if order else original.lines), out


def _nested(lines: list[str]) -> list[str]:
    """The lines with every heading moved down, by as much as puts the top one under a `##`."""
    heads = headings(lines)
    by = max(0, 3 - min((level for level, _ in heads.values()), default=3))
    return [re.sub(r"#+", "#" * min(6, heads[n][0] + by), line, count=1) if by and n in heads else line for n, line in enumerate(lines)]


def _body(original: Original, sections: list[dict]) -> list[str]:
    out, blocks = _blocks(original, sections)
    grouped: dict[str, list[tuple[dict, list[str], int]]] = {}
    for block in blocks:
        grouped.setdefault(block[0]["heading"], []).append(block)
    after = len(out)  # the original line that would come next if nothing moved
    for heading, members in grouped.items():
        for n, (_, lines, at) in enumerate(members):
            own = headings(lines[:1]).get(0)
            same = n == 0 and own is not None and own[1].casefold() == heading.casefold()
            if out and out[-1].strip() and not (same and at == after):
                out.append("")
            if same:
                out.append(lines[0] if own == (2, heading) else f"## {heading}")
                lines = lines[1:]
            elif n == 0:
                out += [f"## {heading}", ""]
            out += _nested(lines)
            after = at + len(lines) + same
    return out


def added(original: Original, entry: Mapping, kind: Kind, discriminator: str) -> list[str]:
    """The fields and sections whose value or text the file did not hold, by name."""
    held = [*(original.frontmatter or {}).values(), *Path(entry["to"]).with_suffix("").parts, *(words for _, words in headings(original.lines).values())]
    fields = [k for k, v in entry["fields"].items() if k not in (discriminator, "inferred") and not any(_same(kind.field(k), v, h) for h in held)]
    return [f"`{name}`" for name in fields + [s["heading"] for s in entry["sections"] if "text" in s]]


def compose(original: Original, entry: Mapping, kind: Kind, discriminator: str, bound: bool) -> str:
    """The new file: the original under the entry's fields and sections. `bound` is whether its path
    alone makes it one of the kind; else its frontmatter names the kind."""
    fields = dict(entry["fields"])
    if not bound:
        fields[discriminator] = kind.name
    if added(original, entry, kind, discriminator):
        fields.setdefault("inferred", True)
    known = {f.name for f in kind.fields if f.source is Source.FRONTMATTER} | {discriminator} | set(validate.RESERVED)
    drop = {k for k in original.frontmatter or {} if k not in known} if "field-unknown" in kind.rules else set()
    front, whole = _frontmatter(original, fields, drop, kind)
    body = _body(original, entry["sections"])
    if not whole:
        fence = "`" * max(3, *(len(run) + 1 for run in re.findall("`+", original.raw or "")), 3)
        while body and not body[-1].strip():
            body.pop()
        body += ["", f"### {ORIGINAL}", "", f"{fence}yaml", *(original.raw or "").split("\n"), fence]
    if original.raw is None and body and body[0].strip() and (front or body[0].rstrip() == "---"):
        body.insert(0, "")  # a body that opens with a rule would read as frontmatter
    head = ["---", *front, "---"] if front or original.raw is not None else []
    return "\n".join([*head, *body]).rstrip("\n") + "\n"


# ---------------------------------------------------------------- checking it


def _binding(host: Host, path: str, frontmatter: Mapping[str, object]) -> str | None:
    collections = [(bind.glob_regex(c.glob), c) for c in host.manifest.collections]
    found = bind.bind(path, dict(frontmatter), host.manifest.discriminator, collections)
    return found and found.kind


def judge(host: Host, kind: Kind, files: Mapping[str, str]) -> dict[str, list[Violation]]:
    """What `check` would report on each file, written all together, as {path: violations}."""
    found: dict[str, list[Violation]] = {}
    instances: list[Instance] = []
    for path, text in files.items():
        inst, violations = bind.read(host.root / path, host.root, kind, text)
        found[path] = list(violations)
        instances += [inst] if inst else []
    before = Git(host.root).get(*files) if kind.lifecycle else {}
    others = [i for i in host.linkable if i.path not in files]
    told = heard.of(host.root, host.manifest, host.kinds)
    ctx = validate.Context.of({**BUILTIN, **host.kinds}, [*others, *instances, *told.instances()], host.manifest.discriminator, before, elsewhere=told.meant)
    for v in validate.validate(instances, ctx):
        found[v.file].append(v)
    return found


def _source(host: Host, name: str) -> Path:
    return host.root / name  # an absolute name stands alone


def _target(host: Host, entry: Mapping) -> str:
    """The path the new file takes, relative to the root. Raises Refused when it cannot go there."""
    to = entry["to"]
    if not to:
        raise Refused("the draft names no place for it: set `to`")
    if not to.isprintable():
        raise Refused("`to` holds a character that no file name should")
    path = (host.root / to).resolve()
    if not path.is_relative_to(host.root):
        raise Refused(f"`{to}` is outside the repository")
    rel = path.relative_to(host.root).as_posix()
    if path.suffix != ".md":
        raise Refused(f"`{rel}` is not a .md file")
    if not guard._checked(rel, host.root, host.manifest):
        raise Refused(f"`{rel}` is a place `check` does not read")
    try:
        exists = path.exists()
    except OSError as e:
        raise Refused(f"cannot go to `{rel}`: {e.strerror}") from None
    if exists and path != _source(host, entry["from"]).resolve():
        raise Refused(f"`{rel}` exists already")
    return rel


def build(host: Host, kind: Kind, entry: Mapping) -> tuple[Original, str, str]:
    """(the original, the new path, the new text) for one entry. Raises Refused."""
    original = Original.read(_source(host, entry["from"]))
    if original.sha256 != entry["sha256"]:
        raise Refused("changed since the draft was made; draft it again")
    path = _target(host, entry)
    seen = {**(original.frontmatter or {}), **entry["fields"]}
    text = compose(original, entry, kind, host.manifest.discriminator, _binding(host, path, seen) == kind.name)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as e:
        raise Refused(f"the draft holds {e.object[e.start]!a}, which is not a character") from None
    try:
        gone = lost(original, text, kind)
        bound = _binding(host, path, parse.parse_document(text).frontmatter or {})
    except parse.ParseError as e:
        raise Refused(f"the new file would not parse: {e}") from None
    if gone:
        raise Refused("the new file would lose " + "; ".join(f"`{line.strip()}`" for line in gone[:3]) + (f" and {len(gone) - 3} more lines" if len(gone) > 3 else ""))
    if bound != kind.name:
        raise Refused(f"the manifest makes `{path}` a {bound}, not a {kind.name}")
    return original, path, text


def strays(host: Host, entry: Mapping, original: Original, path: str) -> list[str]:
    """The relative links that worked where the file was and do not where it goes."""
    was, now = _source(host, entry["from"]).resolve().parent, (host.root / path).parent
    prose = "\n".join(line for line, code in _coded(original.lines) if not code)
    named = dict.fromkeys(t.split("#")[0] for t in MDLINK.findall(prose))
    return [t for t in named if t and not re.match(r"[a-z][a-z0-9+.-]*:|/", t, re.I) and (was / t).exists() and not (now / t).exists()]


# ---------------------------------------------------------------- the draft


def _fields(original: Original, kind: Kind) -> dict[str, object]:
    """The kind's fields the file already holds under another spelling of the name or the value."""
    out: dict[str, object] = {}
    have = original.frontmatter or {}
    for f in kind.fields:
        if f.source is not Source.FRONTMATTER:
            continue
        name = f.name if f.name in have else next((k for k in have if _norm(k) == _norm(f.name)), None)
        if name is None:
            top = [words for level, words in headings(original.lines).values() if level == 1]
            if f.name == "title" and f.type is FieldType.STRING and len(top) == 1 and top[0]:
                out["title"] = top[0]
            continue
        value = have[name]
        if f.type is FieldType.ENUM:
            value = next((v for v in f.values if v.casefold() == str(value).casefold()), value)
        if name != f.name or value != have[name]:
            out[f.name] = value.isoformat() if isinstance(value, datetime.date) else value
    return out


def _sections(original: Original, kind: Kind) -> list[dict]:
    """The file's own sections, each under the kind's spelling where the kind lists it: its `##`
    headings, or the level it uses for sections instead."""
    heads = headings(original.lines)
    levels = [level for level, _ in heads.values()]
    level = 1 if levels.count(1) > 1 else min((n for n in levels if n > 1), default=None)
    listed = {_norm(s.heading): s.heading for s in kind.sections}
    return [{"heading": listed.get(_norm(words), words), "line": n + original.first} for n, (at, words) in heads.items() if at == level and words]


def _files(host: Host, kind: Kind, paths: list[Path]) -> list[Path]:
    """The files to bring in: the ones named, or the kind's own that fail."""
    if paths:
        out: dict[Path, None] = {}
        for p in paths:
            if not p.exists():
                raise EnrichError(f"{p} does not exist")
            inside = sorted(f for f in p.rglob("*") if f.suffix.lower() in TEXT and f.is_file() and ".git" not in f.parts) if p.is_dir() else [p]
            out.update(dict.fromkeys(f.resolve() for f in inside))
        return list(out)
    own = {i.path: i.file.read_text(encoding="utf-8") for i in host.instances if i.kind == kind.name}
    failing = {path for path, found in judge(host, kind, own).items() if found}
    failing |= {path for path in host.unread if _binding(host, path, {}) == kind.name}
    return [host.root / path for path in sorted(failing)]


def _place(host: Host, kind: Kind, file: Path, original: Original, taken: set[str]) -> tuple[str, dict[str, object]]:
    """Where the file goes, and the fields its place names. Where it is, when that makes it one of the kind."""
    here = bind.display(file, host.root)
    if not Path(here).is_absolute() and _binding(host, here, original.frontmatter or {}) == kind.name:
        return here, {}
    stem = new_id(file.stem) or file.stem
    for n in range(1, 1000):
        try:
            path, fields = place(host, kind, stem if n == 1 else f"{stem}-{n}")
        except ValueError:
            break
        if path not in taken and not (host.root / path).exists():
            return path, {k: v for k, v in fields.items() if kind.field(k) and k != (kind.lifecycle and kind.lifecycle.field)}
    return "", {}


def draft(host: Host, kind: Kind, paths: list[Path]) -> dict:
    entries, taken = [], set()
    built: dict[str, tuple[dict, str]] = {}
    for file in _files(host, kind, paths):
        name = bind.display(file, host.root)
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            entries.append({"from": ascii(name), "todo": ["its name is not UTF-8; rename it first"]})
            continue
        try:
            original = Original.read(file)
        except Refused as e:
            entries.append({"from": name, "todo": [str(e)]})
            continue
        to, fields = _place(host, kind, file, original, taken)
        taken.add(to)
        entry = {"from": name, "sha256": original.sha256, "to": to, "fields": {**{k: v for k, v in fields.items() if k not in (original.frontmatter or {})}, **_fields(original, kind)},
                 "sections": _sections(original, kind), "outline": [[n + original.first, original.lines[n].strip()] for n in headings(original.lines)]}
        try:
            _, path, text = build(host, kind, entry)
            built[path] = entry, text
        except Refused as e:
            entry["todo"] = [str(e)]
        entries.append(entry)
    for path, found in judge(host, kind, {p: text for p, (_, text) in built.items()}).items():
        built[path][0]["todo"] = [f"{v.rule_id}: {v.message}" for v in found]
    return {"kind": kind.name, "files": entries}


def read_draft(path: Path) -> dict:
    """The edited draft, each entry's keys in the shape `build` reads. Raises EnrichError."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise EnrichError(f"cannot read the draft {path}: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("kind"), str) or not isinstance(data.get("files"), list):
        raise EnrichError("the draft needs a `kind` and a list of `files`")
    for n, e in enumerate(data["files"], 1):
        if not isinstance(e, dict) or not isinstance(e.get("from"), str):
            raise EnrichError(f"file {n} of the draft names no `from`")
        if not (isinstance(e.get("sha256"), str) and isinstance(e.get("to"), str) and isinstance(e.get("fields"), dict) and isinstance(e.get("sections"), list)):
            raise EnrichError(f"{e['from']}: an entry needs `sha256`, `to`, `fields` and `sections`; take out a file that cannot be brought in")
        for key in e["fields"]:
            if not parse.WORD.fullmatch(key):
                raise EnrichError(f"{e['from']}: `{key}` cannot be a frontmatter key")
        for s in e["sections"]:
            ok = isinstance(s, dict) and isinstance(s.get("heading"), str) and s["heading"].strip() and "\n" not in s["heading"]
            if not ok or (type(s.get("line")) is int) == isinstance(s.get("text"), str):
                raise EnrichError(f"{e['from']}: a section needs a `heading`, and a `line` or a `text`")
    return data


# ---------------------------------------------------------------- apply


def _write(file: Path, text: str, over: bool) -> None:
    """Write the whole file or leave what is there. `over` says that the file replaces itself."""
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.parent / f".bring-in-{os.getpid()}"
    try:
        part.write_text(text, encoding="utf-8")
        if over:
            shutil.copymode(file, part)
        elif file.exists():  # named by another file of the draft, where the file system ignores case
            raise FileExistsError(17, "it exists already")
        os.replace(part, file)
    finally:
        part.unlink(missing_ok=True)


def apply(host: Host, kind: Kind, entries: list[dict], dry_run: bool) -> tuple[list[str], bool]:
    """Write what can be written. Returns the lines to print, and whether every file was written."""
    refused: dict[str, list[str]] = {}
    ready: dict[str, tuple[dict, Original, str]] = {}
    places: dict[str, str] = {}
    for entry in entries:
        try:
            original, path, text = build(host, kind, entry)
            if places.setdefault(path.casefold(), entry["from"]) != entry["from"] or path in ready:
                raise Refused(f"`{path}` is where {places[path.casefold()]} goes")
        except Refused as e:
            refused[entry["from"]] = [str(e)]
        else:
            ready[path] = (entry, original, text)
    while True:  # a file refused here may be what another one links to
        failing = {p: v for p, v in judge(host, kind, {p: text for p, (_, _, text) in ready.items()}).items() if v}
        if not failing:
            break
        for path, violations in failing.items():
            refused[ready.pop(path)[0]["from"]] = [f"{v.rule_id}: {v.message}. Fix: {v.fix_hint}" for v in violations]
    lines, written = [], 0
    for path, (entry, original, text) in ready.items():
        if not dry_run:
            file = host.root / path
            try:
                _write(file, text, over=file == _source(host, entry["from"]).resolve())
            except OSError as e:
                refused[entry["from"]] = [f"`{path}` cannot be written: {e.strerror}"]
                continue
        written += 1
        count = sum(1 for line in original.lines if line.strip())
        marked = (parse.parse_document(text).frontmatter or {}).get("inferred") is True
        new = ", ".join(added(original, entry, kind, host.manifest.discriminator))
        lines.append(f"{'would write' if dry_run else 'write'} {path}: all {count} lines of {entry['from']} kept" + (f"; marked inferred, not in the original: {new}" if marked and new else ""))
        lines += [f"  link {t}: it is not at that path from {path}" for t in strays(host, entry, original, path)]
    for name, reasons in refused.items():
        lines += [f"refuse {name}: {reason}" for reason in reasons]
    lines.append(f"bring-in: {written} {'to write' if dry_run else 'written'}, {len(refused)} refused" + (". Dry run, nothing was written" if dry_run else ""))
    return lines, not refused


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="substrate bring-in", description="Make files written without Substrate files of a kind, with their content kept.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--kind", help="the kind the files become")
    parser.add_argument("paths", nargs="*", type=Path, metavar="PATH", help="a text file, or a folder of them (default: the kind's own files that fail check)")
    parser.add_argument("--apply", type=Path, metavar="DRAFT", help="write the files of an edited draft")
    parser.add_argument("--dry-run", action="store_true", help="with --apply: say what would be written and write nothing")
    args = parser.parse_args(argv)
    try:
        if bool(args.apply) == bool(args.kind) or (args.apply and args.paths):
            raise EnrichError("name a --kind to draft for, or --apply a draft alone")
        host = Host.load(args.root, args.manifest)
        data = read_draft(args.apply) if args.apply else None
        kind = host.kind(data["kind"] if data else args.kind)
        if kind.format is not Format.MARKDOWN:
            raise EnrichError(f"a {kind.name} is a {kind.format.value} file, and bring-in writes markdown")
        if data:
            lines, whole = apply(host, kind, data["files"], args.dry_run)
            print("\n".join(lines))
            return 0 if whole else 1
        print(json.dumps(draft(host, kind, args.paths), indent=2, ensure_ascii=False))
    except EnrichError as e:
        print(f"bring-in: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
