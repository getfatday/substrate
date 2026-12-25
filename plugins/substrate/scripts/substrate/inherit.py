"""`substrate inherit`: the fields a new file takes from its parent, read from a spawn marker.

A hook outside Substrate writes the marker when a person starts a child of some file, such as a
session spawned from another session:

    parent: <the parent's handle, its file stem>
    written_at: <unix seconds>
    max_age_seconds: <how long the marker holds, 120 when absent>

A kind's `## After: create` hook (its logic file) runs this command and puts what it prints into
the new file's frontmatter:

    python3 .substrate/substrate inherit --marker <path> --portfolio <root> --parent-dir <folder>
        --inherit-fields <a,b> [--self-type <kind>] [--parent-field <name>] [--max-age <seconds>]

It prints each named field the parent's frontmatter holds, as the parent writes it, then
`<parent-field>: "[[<parent path>|<handle>]]"` (`parent-<self-type>` by default), then
`inferred: true`, so a person confirms the inherited values later. A missing parent prints only
`inferred: true`. The marker is deleted on every run, fresh or stale, so a second create never
takes it again. A missing, stale or empty marker, or no `--portfolio` or `--parent-dir`, prints
nothing. Every run exits 0, except an unknown flag or one without its value, which exits 2.

The parent is the newest file in the parent folder whose name ends in `_<handle>.md`, else
`<handle>.md`, else `<handle>/index.md`.
"""
from __future__ import annotations

import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MAX_AGE = 120
FLAGS = {"--marker": "marker", "--max-age": "max_age", "--portfolio": "portfolio", "--parent-dir": "parent_dir", "--inherit-fields": "fields", "--self-type": "self_type", "--parent-field": "parent_field"}


class Usage(ValueError):
    """The command line names a flag the command does not take, or leaves one without its value."""


@dataclass(frozen=True)
class Request:
    """The flags, as given: an empty string is a flag not given."""

    marker: str = ""
    max_age: str = str(DEFAULT_MAX_AGE)
    portfolio: str = ""
    parent_dir: str = ""
    fields: str = ""
    self_type: str = ""
    parent_field: str = ""

    @property
    def link_field(self) -> str:
        return self.parent_field or (f"parent-{self.self_type}" if self.self_type else "")

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(n for n in (f.replace(" ", "") for f in self.fields.split(",")) if n)


@dataclass(frozen=True)
class Marker:
    parent: str
    written_at: int
    max_age: int

    def fresh(self, now: int) -> bool:
        return now - self.written_at <= self.max_age


def parse_args(argv: list[str]) -> Request:
    given: dict[str, str] = {}
    args = iter(argv)
    for flag in args:
        if flag not in FLAGS:
            raise Usage(f"unknown arg: {flag}")
        value = next(args, None)
        if value is None:
            raise Usage(f"{flag} needs a value")
        given[FLAGS[flag]] = value
    return Request(**given)


def _number(text: str | None, default: int) -> int:
    try:
        return int(text) if text is not None else default
    except ValueError:
        return default


def read_marker(path: Path, max_age: str) -> Marker:
    """The marker's first `parent:`, `written_at:` and `max_age_seconds:` lines, each its first word.
    A `written_at` that is not a number reads as 0, so the marker is stale."""
    first: dict[str, str | None] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        for key in ("parent", "written_at", "max_age_seconds"):
            if key not in first and line.startswith(f"{key}:"):
                words = line.split()
                first[key] = words[1] if len(words) > 1 else None
    return Marker(first.get("parent") or "", _number(first.get("written_at"), 0), _number(first.get("max_age_seconds"), _number(max_age, DEFAULT_MAX_AGE)))


def find_parent(folder: Path, handle: str) -> Path | None:
    """The parent file of `handle` in `folder`, or None."""
    if not folder.is_dir():
        return None
    named = sorted((p for p in folder.iterdir() if p.name.endswith(f"_{handle}.md")), key=lambda p: p.stat().st_mtime, reverse=True)
    if named:
        return named[0]
    for candidate in (folder / f"{handle}.md", folder / handle / "index.md"):
        if candidate.is_file():
            return candidate
    return None


def field_value(text: str, name: str) -> str | None:
    """A field's value as the frontmatter writes it, between the first two `---` lines, or None
    when it is absent or empty."""
    fences = 0
    pattern = re.compile(rf"{re.escape(name)}:[ \t]*")
    for line in text.splitlines():
        if line == "---":
            fences += 1
            if fences == 2:
                return None
            continue
        if fences == 1:
            m = pattern.match(line)
            if m:
                return line[m.end():] or None
    return None


def lines(request: Request, now: int) -> list[str]:
    """What the command prints, one line each. Deletes the marker it reads."""
    if not request.marker:
        return []
    path = Path(str(Path.home()) + request.marker[1:] if request.marker.startswith("~") else request.marker)
    if not path.is_file():
        return []
    marker = read_marker(path, request.max_age)
    path.unlink(missing_ok=True)
    if not marker.parent or not marker.fresh(now) or not request.portfolio or not request.parent_dir:
        return []
    root = Path(request.portfolio)
    parent = find_parent(root / request.parent_dir, marker.parent)
    out = []
    if parent is not None and parent.is_file():
        text = parent.read_text(encoding="utf-8", errors="replace")
        out += [f"{name}: {value}" for name in request.names if (value := field_value(text, name)) is not None]
        if request.link_field:
            rel = os.path.relpath(parent, root).removesuffix(".md")
            out.append(f'{request.link_field}: "[[{rel}|{marker.parent}]]"')
    return out + ["inferred: true"]


def main(argv: list[str]) -> int:
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    try:
        request = parse_args(argv)
    except Usage as e:
        print(e, file=sys.stderr)
        return 2
    for line in lines(request, int(time.time())):
        print(line)
    return 0
