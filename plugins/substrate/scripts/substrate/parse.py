"""Read a markdown document: frontmatter, H2 sections, body tables and field values. Read a TSV
file: its header row and its records (parse_tsv).

The frontmatter parser reads a YAML subset specified from the research inventory
(docs/research/probes/yaml_constructs.py over the reference workflow library 0.15.51 and getfatday/skills), widened
by the refusals on github/awesome-copilot at b90a917. It returns the value PyYAML would
return, or raises FrontmatterError. It never guesses.

A document's frontmatter is read loosely (D123, D124): a block value that YAML may read as a
number or timestamp, or that holds `: ` or ` #`, is the text of the rest of its line, as the
document plugin reads it. Each such value is kept in `Document.loose` with its line and the
reason, and the `frontmatter-yaml` rule reports it for the kinds whose files Claude Code reads
as YAML. parse_frontmatter alone reads strictly and raises.

    block     a mapping; each key matches KEY, and a nested mapping's keys share one deeper column
    values    plain, "double", 'single' (on one line or several, folded as YAML folds them), a
              nested block mapping, a block sequence of scalars or of mappings, [a flow,
              sequence] on one line or several, {a: flow, mapping} on one line, `{some name}` as a key
              with no value, folded (> >-) and literal (| |-) block scalars, and no value at all
    plain     a string, except `true` and `false` (bool), `null` and `~` (None, no value),
              decimal integers (int) and YYYY-MM-DD calendar dates (datetime.date). A dotted
              version such as 1.2.0 is a string, and so is `~/path`
    escapes   \\" \\\\ \\/ \\n \\t inside double quotes, and a `\\` that joins two lines
    comments  a line that is only a comment, outside a block scalar, and a comment after a quoted
              value, a flow sequence or a key with no value

D132 widened the subset to every form a fresh vault copy holds that YAML reads. Everything else is
refused: anchors, aliases, tags, quoted keys outside a flow mapping, nested flow collections,
multi-line plain scalars, tabs, duplicate keys, whose value YAML leaves to the reader, keep (+)
chomping, indentation indicators, text after a quoted value, and any plain word YAML 1.1 would read
as another type (yes, on, off, 1.5, 0x1f, 12:30, 2026-02-30, 2026-01-01 10:00).
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path

from .model import MANY, Field, Source

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
KEY = re.compile(rf"({WORD.pattern}):(?: +(.*))?$")
ITEM = re.compile(r"( *)-(?: +(.*))?$")
INT = re.compile(r"-?(?:0|[1-9][0-9]*)")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){2,}")  # two dots: no YAML number or date has them
# Words YAML 1.1 resolves to bool or null. Only `true` and `false` are in the subset.
RESERVED = frozenset("yes Yes YES no No NO true True TRUE false False FALSE on On ON off Off OFF null Null NULL".split())
NULL = frozenset({"null", "Null", "NULL", "~"})  # no value, as YAML reads it (D127)
AMBIGUOUS = RESERVED - {"true", "false"} - NULL
INDICATORS = frozenset("-?:,[]{}#&*!|>'\"%@`=")  # not `~`: only a bare `~` is null, and `~/x` is text (D132)
# Every character PyYAML's int, float and timestamp resolvers can match. A plain scalar that
# starts with a digit, `+` or `.` is a string only if it holds a character outside this set.
NUMERIC = frozenset("0123456789-+_.: abcdefABCDEFxXoOiInNtTzZ")
ESCAPES = {'"': '"', "\\": "\\", "/": "/", "n": "\n", "t": "\t"}
BLOCK_HEADERS = frozenset({">", ">-", "|", "|-"})
# Characters PyYAML refuses, plus the ones it reads as line breaks or indentation.
FORBIDDEN = re.compile("[^\x0a\x20-\x7e\xa0-\u2027\u202a-\ud7ff\ue000-\ufefe\uff00-\ufffd\U00010000-\U0010ffff]")

FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
H2 = re.compile(r" {0,3}## +(.*?)(?: +#+)? *$")
DELIMITER = re.compile(r"\|? *:?-+:? *(?:\| *:?-+:? *)*\|? *")
CODE_SPAN = re.compile(r"(`+)(.*)\1")


class ParseError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line


class FrontmatterError(ParseError):
    pass


class Loose(FrontmatterError):
    """A block value YAML reads otherwise, which a loose reading takes as its text."""


class TableError(ParseError):
    pass


class HeaderError(TableError):
    """A TSV file's header that is not its kind's columns."""


def split_frontmatter(text: str) -> tuple[str | None, str, int]:
    """Return (frontmatter block or None, body, line number where the body starts)."""
    text = text.removeprefix("\ufeff")
    if not text.startswith("---\n"):
        return None, text, 1
    lines = text.split("\n")
    for j in range(1, len(lines)):
        if lines[j].rstrip(" ") == "---":
            return "\n".join(lines[1:j]), "\n".join(lines[j + 1 :]), j + 2
    raise FrontmatterError(1, "frontmatter opened with `---` is never closed")


def parse_frontmatter(raw: str, loose: list[tuple[int, str]] | None = None) -> dict[str, object]:
    """The frontmatter's values. With a `loose` list, a Loose value is read as its text and
    appended to it as (line, reason); without one, it raises."""
    bad = FORBIDDEN.search(raw)
    if bad:
        line = raw.count("\n", 0, bad.start()) + 2
        raise FrontmatterError(line, f"character {bad.group()!r} is outside the subset")
    lines = raw.split("\n")
    out, _ = _mapping(lines, 0, 0, loose)
    return out


def _width(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _next(lines: list[str], i: int) -> int:
    """The first line from i that is neither blank nor a comment."""
    while i < len(lines) and (not lines[i].strip(" ") or lines[i].lstrip(" ").startswith("#")):
        i += 1
    return i


def _mapping(lines: list[str], i: int, indent: int, loose: list | None = None) -> tuple[dict[str, object], int]:
    """A block mapping whose keys start at column `indent`; returns it and the line after it."""
    out: dict[str, object] = {}
    while (i := _next(lines, i)) < len(lines):
        line, lineno = lines[i], i + 2  # line 1 of the file is the opening `---`
        width = _width(line)
        if width < indent:
            break
        m = KEY.match(line, width) if width == indent else None
        if not m:
            raise FrontmatterError(lineno, f"expected `key: value` with the key at column {indent}")
        key, rest = m.group(1), (m.group(2) or "").strip(" ")
        if rest.startswith("#"):  # a comment, so the key's value starts on a later line, or is none
            rest = ""
        if key in RESERVED:
            raise FrontmatterError(lineno, f"key `{key}` reads as a bool or null in YAML")
        if key in out:
            raise FrontmatterError(lineno, f"duplicate key `{key}`")
        if not rest:
            out[key], i = _nested(lines, i + 1, indent, key, lineno, loose)
        elif rest in BLOCK_HEADERS:
            out[key], i = _block_scalar(lines, i + 1, rest, key, lineno, indent)
        elif rest[0] == "[":
            out[key], i = _flow_lines(lines, i, m.start(2), indent)
        elif rest[0] == "{":
            out[key] = _flow_mapping(rest, lineno)
            i += 1
        elif rest[0] in "\"'":
            out[key], i = _quoted_lines(lines, i, m.start(2) + len(m.group(2)) - len(m.group(2).lstrip(" ")), lineno)
        else:
            out[key] = _inline(rest, lineno, loose)
            i += 1
    return out, i


def _nested(lines: list[str], i: int, indent: int, key: str, lineno: int, loose: list | None = None) -> tuple[object, int]:
    """The value that starts on the line after `key:`: a block sequence, a nested mapping, or a flow sequence."""
    j = _next(lines, i)
    if j < len(lines):
        line, width = lines[j], _width(lines[j])
        if ITEM.fullmatch(line) and width >= indent:
            return _block_sequence(lines, j, width, loose)
        if width > indent and line[width] == "[":
            return _flow_lines(lines, j, width, indent)
        if width > indent and KEY.match(line, width):
            return _mapping(lines, j, width, loose)
        if width > indent:
            raise FrontmatterError(lineno, f"`{key}`'s value on the lines below is outside the subset")
    return None, i  # no value, as YAML reads it (D132)


def _quoted_lines(lines: list[str], i: int, col: int, lineno: int) -> tuple[str, int]:
    """The quoted value that opens at lines[i][col], on its line or several (D132); returns it and
    the line after it. After the close, only a comment may follow on its line."""
    text = "\n".join([lines[i][col:]] + lines[i + 1 :])
    value, end = _quoted(text, 0, lineno)
    last = i + text.count("\n", 0, end)
    after = text[end:].split("\n", 1)[0]
    if after.strip(" ") and not (after.startswith(" ") and after.lstrip(" ").startswith("#")):
        raise FrontmatterError(last + 2, "text after a quoted scalar")
    return value, last + 1


def _inline(text: str, lineno: int, loose: list | None = None) -> object:
    if text[0] in "\"'":
        value, end = _quoted(text, 0, lineno)
        if text[end:].strip(" "):
            raise FrontmatterError(lineno, "text after a quoted scalar")
        return value
    try:
        return _plain(text, lineno, flow=False)
    except Loose as e:
        if loose is None:
            raise
        loose.append((e.line, str(e).split(": ", 1)[1]))
        return text


def _quoted(text: str, start: int, lineno: int) -> tuple[str, int]:
    """Read a quoted scalar that opens at text[start]; return (value, index after the close).

    It may run over several lines, folded as YAML folds it: the spaces around a line break go, one
    break reads as a space, each blank line after it as a newline, and in double quotes a `\\` at a
    line's end joins the lines with nothing between them."""
    quote, out, i = text[start], [], start + 1
    while i < len(text):
        c = text[i]
        if c == "\n":
            while out and out[-1] in " \t":
                out.pop()
            i, breaks = i + 1, 0
            while i < len(text) and text[i] in " \t\n":
                breaks += text[i] == "\n"
                i += 1
            out.append("\n" * breaks if breaks else " ")
            continue
        if quote == "'" and c == "'":
            if text[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), i + 1
        if quote == '"' and c == '"':
            return "".join(out), i + 1
        if quote == '"' and c == "\\" and text[i + 1 : i + 2] == "\n":
            i += 2
            while i < len(text) and text[i] in " \t":
                i += 1
            continue
        if quote == '"' and c == "\\":
            escaped = text[i + 1 : i + 2]
            if escaped not in ESCAPES:
                raise FrontmatterError(lineno, f"escape `\\{escaped}` is outside the subset")
            out.append(ESCAPES[escaped])
            i += 2
            continue
        out.append(c)
        i += 1
    raise FrontmatterError(lineno, "a quoted scalar is never closed")


def _plain(text: str, lineno: int, flow: bool) -> object:
    if text in NULL:
        return None
    if INT.fullmatch(text):
        return int(text)
    if DATE.fullmatch(text):
        try:
            return datetime.date.fromisoformat(text)
        except ValueError:
            raise FrontmatterError(lineno, f"plain scalar `{text}` reads as a date, and is no calendar date") from None
    if text[0] in INDICATORS or text.startswith("<<"):
        raise FrontmatterError(lineno, f"plain scalar `{text}` starts with a YAML indicator; quote it")
    if VERSION.fullmatch(text):
        return text
    if text[0] in "0123456789+." and set(text) <= NUMERIC:
        raise (FrontmatterError if flow else Loose)(lineno, f"plain scalar `{text}` may read as a number or timestamp; quote it")
    if ": " in text or text.endswith(":") or " #" in text:
        raise (FrontmatterError if flow else Loose)(lineno, f"plain scalar `{text}` holds `: ` or ` #`; quote it")
    if flow and any(c in text for c in ",[]{}:#"):
        raise FrontmatterError(lineno, f"flow item `{text}` holds a flow indicator; quote it")
    if text in AMBIGUOUS:
        raise FrontmatterError(lineno, f"`{text}` reads as a bool or null in YAML; quote it, or write true or false")
    if text in ("true", "false"):
        return text == "true"
    return text


def _gap(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \n":
        i += 1
    return i


def _flow_sequence(text: str, lineno: int) -> tuple[list[object], int]:
    """Read the flow sequence that opens `text`; return (items, index after its `]`).

    Its items may sit on several lines, but each item is whole on one line.
    """
    items: list[object] = []
    i = _gap(text, 1)
    if text[i : i + 1] == "]":
        return items, i + 1
    while True:
        line = lineno + text.count("\n", 0, i)
        if i == len(text):
            raise FrontmatterError(line, "a flow sequence must close with `]`")
        if text[i] in "\"'":
            value, i = _quoted(text, i, line)
        else:
            end = min((p for p in map(lambda c: text.find(c, i), ",]\n") if p >= 0), default=len(text))
            item = text[i:end].rstrip(" ")
            if not item:
                raise FrontmatterError(line, "empty flow item")
            value, i = _plain(item, line, flow=True), end
        items.append(value)
        i = _gap(text, i)
        if text[i : i + 1] == "]":
            return items, i + 1
        if text[i : i + 1] != ",":
            raise FrontmatterError(lineno + text.count("\n", 0, i), "expected `,` between flow items")
        i = _gap(text, i + 1)
        if text[i : i + 1] == "]":  # a trailing comma
            return items, i + 1


def _flow_mapping(text: str, lineno: int) -> dict[str, object]:
    """A flow mapping on one line, `{key: value, ...}`: each key text, quoted or not, each value a scalar."""
    if not text.endswith("}"):
        raise FrontmatterError(lineno, "a flow mapping must close on its own line")
    inner, out, i = text[1:-1], {}, 0
    while (i := _gap(inner, i)) < len(inner):
        if inner[i] in "\"'":
            key, i = _quoted(inner, i, lineno)
        else:
            end = min((p for p in (inner.find(",", i), inner.find(": ", i)) if p >= 0), default=len(inner))
            item, i = inner[i:end].rstrip(" "), end
            key = _plain(item, lineno, flow=True) if item else None
            if not isinstance(key, str) or "?" in key:
                raise FrontmatterError(lineno, f"the flow mapping key `{item}` is no text in YAML; quote it")
        if key in out:
            raise FrontmatterError(lineno, f"duplicate key `{key}`")
        i = _gap(inner, i)
        if i == len(inner) or inner[i] == ",":  # `{name}`: a key with no value (D132)
            out[key] = None
            i += 1
            continue
        if inner[i : i + 2] != ": ":
            raise FrontmatterError(lineno, f"expected `: ` after the flow mapping key `{key}`")
        i = _gap(inner, i + 2)
        if inner[i : i + 1] in ("\"", "'"):
            out[key], i = _quoted(inner, i, lineno)
        else:
            end = inner.find(",", i)
            end = len(inner) if end < 0 else end
            item = inner[i:end].rstrip(" ")
            if not item:
                raise FrontmatterError(lineno, f"the flow mapping key `{key}` has no value")
            out[key], i = _plain(item, lineno, flow=True), end
        i = _gap(inner, i)
        if i < len(inner) and inner[i] != ",":
            raise FrontmatterError(lineno, "expected `,` between flow mapping entries")
        i += 1
    return out


def _flow_lines(lines: list[str], i: int, col: int, indent: int) -> tuple[list[object], int]:
    """The flow sequence that opens at lines[i][col], on one line or more; returns it and the line after it.

    Each line after the first is indented more than the key, but the closing `]` may stand at the key's column.
    """
    text = "\n".join([lines[i][col:]] + lines[i + 1 :])
    items, end = _flow_sequence(text, i + 2)
    last = i + text.count("\n", 0, end)
    after = text[end:].split("\n", 1)[0]
    if after.strip(" ") and not (after.startswith(" ") and after.lstrip(" ").startswith("#")):
        raise FrontmatterError(last + 2, "text after a flow sequence")
    for n in range(i + 1, last + 1):
        line, width = lines[n], _width(lines[n])
        closing = n == last and line.lstrip(" ").startswith("]")
        if line.strip(" ") and (width < indent or (width == indent and not closing)):
            raise FrontmatterError(n + 2, "a flow sequence's lines must be indented more than its key")
    return items, last + 1


def _block_sequence(lines: list[str], i: int, indent: int, loose: list | None = None) -> tuple[list[object], int]:
    """A block sequence whose dashes stand at column `indent`, each item a scalar on its line."""
    items: list[object] = []
    while (i := _next(lines, i)) < len(lines):
        line, width = lines[i], _width(lines[i])
        m = ITEM.fullmatch(line)
        if width < indent or (width == indent and not m):
            break
        if width > indent:
            raise FrontmatterError(i + 2, "sequence items must share one indentation, and each fit on one line")
        text = (m.group(2) or "").strip(" ")
        if not text:
            raise FrontmatterError(i + 2, "empty sequence item")
        if text[0] in "[>|":
            raise FrontmatterError(i + 2, "a sequence item must be a scalar or a mapping")
        col = m.start(2) + len(m.group(2)) - len(m.group(2).lstrip(" "))
        if KEY.match(line, col):  # `- key: value`, its other keys below at the same column (D132)
            item, i = _mapping([*lines[:i], " " * col + line[col:], *lines[i + 1 :]], i, col, loose)
            items.append(item)
            continue
        if text[0] in "\"'":
            value, i = _quoted_lines(lines, i, col, i + 2)
            items.append(value)
            continue
        items.append(_inline(text, i + 2, loose))
        i += 1
    return items, i


def _block_scalar(lines: list[str], i: int, header: str, key: str, lineno: int, parent: int) -> tuple[str, int]:
    """A folded or literal scalar whose lines are indented more than its key, at column `parent`."""
    content: list[str] = []
    indent = None
    while i < len(lines):
        line = lines[i]
        width = _width(line)
        if not line.strip(" "):
            if indent is None:
                raise FrontmatterError(i + 2, "a block scalar cannot start with a blank line")
            if width > indent:
                raise FrontmatterError(i + 2, "whitespace-only line inside a block scalar")
            content.append("")
            i += 1
            continue
        if indent is None:
            if width <= parent:
                break
            indent = width
        if width < indent:
            if width > parent:
                raise FrontmatterError(i + 2, "block scalar line is less indented than its first line")
            break
        text = line[indent:]
        if header[0] == ">" and text.startswith(" "):
            raise FrontmatterError(i + 2, "more-indented line inside a folded scalar")
        content.append(text)
        i += 1
    # Clip chomping keeps the line break after the last content line, if the block has one.
    broken = i < len(lines)
    while content and not content[-1]:
        content.pop()
        broken = True
    if not content:
        raise FrontmatterError(lineno, f"`{key}` block scalar is empty")
    if header[0] == "|":
        value = "\n".join(content)
    else:
        value, blanks = content[0], 0
        for text in content[1:]:
            if not text:
                blanks += 1
                continue
            value += "\n" * blanks if blanks else " "
            value += text
            blanks = 0
    return value + ("\n" if broken and not header.endswith("-") else ""), i


@dataclass(frozen=True)
class Document:
    frontmatter: dict[str, object] | None
    prose: str  # the body with fenced code blanked out
    sections: tuple[str, ...]
    body_line: int  # the file line where the body starts
    lines: int = 0  # the body's lines, fenced code included, from its first non-blank line to its last
    loose: tuple[tuple[int, str], ...] = ()  # (line, reason) for each value read as text that YAML reads otherwise

    def table(self, heading: str, trailing: tuple[str, ...] = ()) -> list[dict[str, str]] | None:
        """The rows of the table under `## heading`, or None when there is no such table. A row may
        leave off cells at its end whose columns `trailing` names: they read as empty."""
        lines = self.prose.split("\n")
        start = next((n for n, line in enumerate(lines) if (m := H2.fullmatch(line)) and m.group(1) == heading), None)
        if start is None:
            return None
        end = next((n for n in range(start + 1, len(lines)) if H2.fullmatch(lines[n])), len(lines))
        rows: list[dict[str, str]] | None = None
        n = start + 1
        while n < end:
            if lines[n].lstrip().startswith("|") and n + 1 < end and DELIMITER.fullmatch(lines[n + 1].strip()):
                if rows is not None:
                    raise TableError(self.body_line + n, f"section `{heading}` holds more than one table")
                header = [c.lower() for c in _cells(lines[n])]
                rows, n = [], n + 2
                while n < end and lines[n].lstrip().startswith("|"):
                    cells = _cells(lines[n])
                    if len(cells) < len(header) and set(header[len(cells):]) <= set(trailing):
                        cells += [""] * (len(header) - len(cells))
                    if len(cells) != len(header):
                        raise TableError(self.body_line + n, f"row has {len(cells)} cells, the header has {len(header)}")
                    rows.append(dict(zip(header, cells)))
                    n += 1
                continue
            n += 1
        return rows


def _code_span(cell: str) -> str | None:
    """The text of a cell that is one code span, as CommonMark reads it, or None.

    The span's fence is a run of backticks that no run inside it matches, so `` `x` `` holds
    `x` with its backticks. One space inside each end is dropped when both are there.
    """
    m = CODE_SPAN.fullmatch(cell)
    if not m or len(m.group(1)) in {len(run) for run in re.findall("`+", m.group(2))}:
        return None
    text = m.group(2)
    return text[1:-1] if text.startswith(" ") and text.endswith(" ") and text.strip(" ") else text


def cell(text: str) -> str:
    """The table cell a reader takes back as `text`: one that would read as a code span's
    content is fenced by a longer run of backticks, and each `|` is escaped."""
    if _code_span(text) is not None:
        fence = "`" * (max(len(run) for run in re.findall("`+", text)) + 1)
        text = f"{fence} {text} {fence}"
    return text.replace("|", "\\|")


def _cells(line: str) -> list[str]:
    s = line.strip().removeprefix("|")
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells = []
    for part in re.split(r"(?<!\\)\|", s):
        text = part.strip().replace("\\|", "|")
        span = _code_span(text)
        cells.append(text if span is None else span)
    return cells


def parse_document(text: str) -> Document:
    raw, body, body_line = split_frontmatter(text)
    loose: list[tuple[int, str]] = []
    frontmatter = None if raw is None else parse_frontmatter(raw, loose)
    prose_lines, sections, fence = [], [], None
    for line in body.split("\n"):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
        elif fence is not None and m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end() :].strip():
            fence = None
        elif fence is None:
            prose_lines.append(line)
            h = H2.fullmatch(line)
            if h:
                sections.append(h.group(1))
            continue
        prose_lines.append("")
    filled = [n for n, line in enumerate(body.split("\n")) if line.strip()]
    lines = filled[-1] - filled[0] + 1 if filled else 0
    return Document(frontmatter, "\n".join(prose_lines), tuple(sections), body_line, lines, tuple(loose))


def read_document(path: Path) -> Document:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise FrontmatterError(1, f"not UTF-8: {e.reason}") from None
    return parse_document(text)


def extract(fields: tuple[Field, ...], doc: Document) -> dict[str, object]:
    """Each field's raw value from its source, or its default. Missing fields are absent."""
    out: dict[str, object] = {}
    for f in fields:
        value: object = None
        if f.source in (Source.COLUMN, Source.PATH):
            continue  # a cell of a tsv file's row, which no markdown document holds, and a path, which bind.py knows
        if f.source is Source.FRONTMATTER:
            value = (doc.frontmatter or {}).get(f.name)
        elif f.source is Source.BODY:
            found = [((m.group(1) if m.re.groups else m.group(0)) or "").strip() for m in re.finditer(f.pattern, doc.prose, re.M)]
            value = found if f.type in MANY else (found[0] if found else None)
            value = value or None
        else:
            value = doc.table(f.pattern)
        if value is None:
            value = f.default
        if value is not None:
            out[f.name] = value
    return out


@dataclass(frozen=True)
class Tsv:
    """A TSV file: its header row, then each record with the file line it sits on."""

    header: tuple[str, ...]
    rows: tuple[tuple[int, tuple[str, ...]], ...]


def parse_tsv(text: str) -> Tsv:
    """The header and records of a TSV file. A later row that repeats the header is left out,
    since a log helper that writes the header before its first row can write it again (D93).
    One line break may end the file. Raises TableError for a file with no header, a header
    that names a column twice, and a row whose cell count is not the header's, a blank line
    included. TSV has no quoting, so a tab inside a cell splits it and shows as a long row."""
    lines = text.removeprefix("\ufeff").split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines or lines[0] == "":
        raise TableError(1, "the file holds no header row")
    header = tuple(lines[0].split("\t"))
    twice = next((c for c in header if header.count(c) > 1), None)
    if twice is not None:
        raise TableError(1, f"the header names `{twice}` twice")
    rows = []
    for n, line in enumerate(lines[1:], start=2):
        cells = tuple(line.split("\t"))
        if cells == header:
            continue
        if len(cells) != len(header):
            split = ": a tab inside a cell splits it" if len(cells) > len(header) else ""
            raise TableError(n, f"row has {len(cells)} cells, the header has {len(header)}{split}")
        rows.append((n, cells))
    return Tsv(header, tuple(rows))


def read_tsv(path: Path) -> Tsv:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise TableError(1, f"not UTF-8: {e.reason}") from None
    return parse_tsv(text)
