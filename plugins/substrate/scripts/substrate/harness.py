"""Write a playbook in one harness's own names, as its adapter gives them (docs/plan.md, Core kinds and P12).

`python3 -m scripts.substrate.harness PLAYBOOK --adapter FILE [--without CAPABILITY ...] [--at PATH]`

The workflow library is written in one harness's names. An adapter instance gives another
harness's answer for each capability a step can need, and the text that harness uses for each
library name. `render` returns a playbook as that harness should read it: each library name
mapped, and each step that needs a capability the harness lacks replaced by one skip line, so a
run never stops on it. `--without` renders as if the adapter lacked a capability it has, such as
a session with subagents turned off.

A step needs a capability when its head names it: the bold text it opens with, or else its first
sentence. The head says what the step does, and the rest says how. A how-detail that names a
capability, such as "Delegate implementation to a subagent" in the middle of a planning step,
degrades without it and is left as written. CAPABILITIES holds the patterns, measured on the 22
playbooks of workflow library 0.15.51, as routes.STEP_LINKS holds the forms a step links by.

A Names row maps exact library text, a name or a whole sentence, to the harness's text. A row
may name one file it applies to, and there it wins over a row for the same text without one. A
row may name one tier it applies to, as provenance.Tier names where a file lives: `plugin`, the
render a plugin ships, or `materialized`, the copy a host holds. There it wins over a row for the
same text without one, so the two copies can name what each registers, such as a plugin's agent
by its scoped name and a host's by its own. An adapter renders for one tier, `plugin` unless
`at` says otherwise. A row whose harness text is empty removes its text, and a line left empty
goes with it, so a line that only the library's own harness doc needs, such as its ask to read
that doc, renders away. A row may name a file that is no markdown, such as a script that reads a
harness's own folder: there only that file's rows apply, through its whole text (map_file).

The check that every target adapter can render every step is the adapter kind's rule,
`capability-unhandled` in validate.py, and `name-unmatched` fails a row that maps nothing. The
renderer refuses what the first refuses.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path

from . import parse
from .provenance import Tier

KIND = "adapter"
# Every capability an adapter answers for, with the pattern a step's head matches when the step
# needs it. On the 22 playbooks, heads need subagents in 4 steps, multi-agent-workflows in 2 and
# scheduled-tasks in 1. The other patterns match no head there. Each is written from the
# library's own wording, so a step that needs one reads the way its harness doc describes it.
CAPABILITIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("subagents", re.compile(r"\b(?:[Dd]elegat\w*|[Ss]pawn\w*|subagents?)\b")),
    ("worktree-isolation", re.compile(r"\bcloud agents?\b|\b(?:own|isolated|separate) worktrees?\b|\bacross worktrees\b")),
    ("multi-agent-workflows", re.compile(r"\b[Ss]warm\b|\bN parallel\b|\*\*(?:swarm|arena)\*\*")),
    ("hooks", re.compile(r"\bhooks?\b")),
    ("model-selection", re.compile(r"\b(?:[Pp]ick|[Cc]hoose|[Ss]et) (?:the |each |a )?(?:\w+ )?model\b")),
    ("scheduled-tasks", re.compile(r"/loop\b|\bcron\b|\bscheduled tasks?\b|\bon a schedule\b")),
    ("automations", re.compile(r"\broutines?\b|\bupdate_state\b|\bSendToUser\b|\bAutomations\b")),
    ("review-bot", re.compile(r"\b(?:[Ss]tart|[Ww]ait for|[Cc]onfigure)\w* Bugbot\b")),
)
NAMES = tuple(name for name, _ in CAPABILITIES)
ITEM = re.compile(r"(?:\d+\.|[-*+])\s")
YES_NO = {"yes": True, "no": False}
# The tiers a render is written for: the copy a plugin ships, and the copy a host holds.
TIERS = (Tier.PLUGIN.value, Tier.MATERIALIZED.value)


class RenderError(Exception):
    """The adapter cannot render the playbook: some step needs a capability it neither has nor skips."""


@dataclass(frozen=True)
class Step:
    marker: str  # "4." or "-"
    first: int  # its first line, counted from the start of the body
    last: int
    text: str  # its lines, joined

    @property
    def head(self) -> str:
        """The bold text the step opens with, or else the first sentence of its first line."""
        s = " ".join(self.text.split("\n", 1)[0].split())[len(self.marker) :].strip()
        if s.startswith("**"):
            end = s.find("**", 2)
            return s[2:end].strip() if end > 2 else s
        depth = 0
        for i, ch in enumerate(s):
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if depth == 0 and ch in ".!?" and (i + 1 == len(s) or s[i + 1] == " "):
                return s[: i + 1]
        return s

    @property
    def title(self) -> str:
        """The head as a skip line names it: no parentheticals, no closing punctuation."""
        s, prev = self.head, None
        while s != prev:
            prev, s = s, re.sub(r"\s*\([^()]*\)", "", s)
        return " ".join(s.split()).rstrip(".,;:!? ")

    @property
    def needs(self) -> tuple[str, ...]:
        head = self.head
        return tuple(name for name, pattern in CAPABILITIES if pattern.search(head))


def steps(prose: str) -> list[Step]:
    """The top-level list items of a body. A step runs to the next item or the next unindented line."""
    lines = prose.split("\n")
    out: list[Step] = []
    start = end = None

    def close() -> None:
        if start is not None:
            out.append(Step(ITEM.match(lines[start]).group().strip(), start, end, "\n".join(lines[start : end + 1])))

    for n, line in enumerate(lines):
        if ITEM.match(line):
            close()
            start = end = n
        elif start is not None and line.strip() and line[0] in " \t":
            end = n
        elif start is not None and line.strip():
            close()
            start = None
    close()
    return out


@dataclass(frozen=True)
class Capability:
    has: bool | None  # None when the cell is neither yes nor no
    skip: str  # the reason a skip line gives when the capability is absent


@dataclass(frozen=True)
class Gap:
    step: Step
    capability: str
    problem: str  # why the adapter cannot render the step, or empty when its skip line covers it


@dataclass(frozen=True)
class Name:
    library: str  # the exact text in the library
    harness: str  # the text the harness reads in its place; empty removes it
    file: str = ""  # the one file the row applies to, by its path in the library; empty for every file
    tier: str = ""  # the one tier the row applies to, one of TIERS; empty for both


def names(library: Path) -> list[str]:
    """Each adapter in a folder that is a harness's. Any other reaches a system that runs no agents (systems.py)."""
    return sorted(p.stem for p in library.glob("*.md") if parse.read_document(p).table("Capabilities"))


@dataclass(frozen=True)
class Harness:
    name: str
    harness: str
    capabilities: dict[str, Capability]
    names: tuple[Name, ...]
    verbatim: tuple[str, ...] = ()  # globs of library paths a render copies as written, such as a harness doc
    tier: str = Tier.PLUGIN.value  # the copy this adapter renders, one of TIERS
    skills: str = ""  # the folder, from a project's root, where the harness reads a project's skills

    @classmethod
    def of(cls, name: str, fields: Mapping[str, object]) -> Harness:
        """An adapter from an instance's fields. Rows it cannot read count as missing."""
        def rows(key: str) -> list[dict[str, str]]:
            value = fields.get(key)
            return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []

        caps = {r.get("capability", ""): Capability(YES_NO.get(r.get("has", "")), r.get("skip", "")) for r in rows("capabilities")}
        names = tuple(Name(r["library"], r.get("harness", ""), r.get("in", ""), r.get("tier", "")) for r in rows("names") if r.get("library"))
        harness, verbatim, skills = fields.get("harness"), fields.get("verbatim"), fields.get("skills")
        globs = tuple(g for g in verbatim if isinstance(g, str)) if isinstance(verbatim, list) else ()
        return cls(name, harness if isinstance(harness, str) else name, caps, names, globs, skills=skills if isinstance(skills, str) else "")

    @classmethod
    def read(cls, path: Path) -> Harness:
        doc = parse.read_document(path)
        fm = doc.frontmatter or {}
        name = fm.get("name") if isinstance(fm.get("name"), str) else path.stem
        return cls.of(name, {"harness": fm.get("harness"), "verbatim": fm.get("verbatim"), "skills": fm.get("skills"), "capabilities": doc.table("Capabilities"), "names": doc.table("Names")})

    def without(self, names: Iterable[str]) -> Harness:
        """This adapter with each named capability absent, keeping its skip line."""
        caps = dict(self.capabilities)
        for name in names:
            row = caps.get(name)
            caps[name] = Capability(False, row.skip if row else "")
        return replace(self, capabilities=caps)

    def at(self, tier: str) -> Harness:
        """This adapter rendering the copy a tier holds, one of TIERS."""
        if tier not in TIERS:
            raise RenderError(f"`{tier}` is no tier a render is written for; use one of {', '.join(TIERS)}")
        return replace(self, tier=tier)

    def lacks(self, step: Step) -> list[Gap]:
        """Each capability the step needs and this adapter lacks."""
        out = []
        for need in step.needs:
            row = self.capabilities.get(need)
            if row is None:
                out.append(Gap(step, need, "has no row for it"))
            elif row.has is None:
                out.append(Gap(step, need, "marks it neither yes nor no"))
            elif not row.has:
                out.append(Gap(step, need, "lacks it and gives no skip line" if not row.skip.strip() else ""))
        return out

    def gaps(self, prose: str) -> list[Gap]:
        """What stops this adapter rendering a playbook: each lacking capability with no skip line."""
        return [g for s in steps(prose) for g in self.lacks(s) if g.problem]

    def skip_line(self, gap: Gap) -> str:
        reason = " ".join(self.capabilities[gap.capability].skip.split())
        return f"Skipped in {self.harness}: {gap.step.title}. {reason}{'' if reason.endswith('.') else '.'}"

    @cached_property
    def _rows(self) -> tuple[list[Name], frozenset[str]]:
        """The rows for this tier, its own after those for both, and the files that have rows of their own."""
        rows = sorted((n for n in self.names if n.tier in ("", self.tier)), key=lambda n: bool(n.tier))
        return rows, frozenset(n.file for n in rows if n.file)

    @cached_property
    def _mappings(self) -> dict[str, tuple[re.Pattern[str], dict[str, str]] | None]:
        """Each file's mapping, built on first use. "" holds the rows for every file."""
        return {}

    def _mapping(self, path: str) -> tuple[re.Pattern[str], dict[str, str]] | None:
        """The rows for the file at `path` in this tier, longest first, so a name inside a longer
        one never wins. A row for the file wins over one for every file, and then a row for the
        tier over one for both."""
        rows, files = self._rows
        own = path in files
        key = path if own else ""
        if key not in self._mappings:
            table = {n.library: n.harness for n in rows if not n.file} | {n.library: n.harness for n in rows if own and n.file == path}
            pattern = re.compile("|".join(re.escape(k) for k in sorted(table, key=len, reverse=True))) if table else None
            self._mappings[key] = (pattern, table) if pattern else None
        return self._mappings[key]

    def map_names(self, line: str, path: str = "") -> str:
        """The line with each library text mapped: the rows for every file, and those for `path`."""
        mapping = self._mapping(path)
        if mapping is None:
            return line
        pattern, table = mapping
        return pattern.sub(lambda m: table[m.group()], line)


def map_file(text: str, adapter: Harness, path: str) -> str:
    """A file that is no markdown, such as a script, with the adapter's rows for that one file
    mapped through the whole text. Rows for every file never reach it: they map prose, and a
    script's text is code the row was not written against. A file no row names is returned as is."""
    rows = {n.library: n.harness for n in sorted((n for n in adapter.names if n.file == path and n.tier in ("", adapter.tier)), key=lambda n: bool(n.tier))}
    if not rows:
        return text
    pattern = re.compile("|".join(re.escape(k) for k in sorted(rows, key=len, reverse=True)))
    return pattern.sub(lambda m: rows[m.group()], text)


def mapped_text(text: str) -> str:
    """The text of a file that a render maps: its frontmatter's lines, then its body outside fenced code."""
    doc = parse.parse_document(text)
    return "\n".join(text.split("\n")[: doc.body_line - 1] + [doc.prose])


def render(text: str, adapter: Harness, playbook: bool = True, path: str = "") -> str:
    """The file as the adapter's harness should read it. Raises RenderError on a gap.

    A playbook's steps that need a capability the adapter lacks become skip lines. Any other file
    (`playbook=False`), such as a skill, has no steps: only its names are mapped. Names are mapped
    in the frontmatter too, since a harness reads some of it, such as an agent's model. `path` is
    the file's path in the library, so the rows for that one file apply too. A line the mapping
    empties is left out, and so is the blank line after it when it stood alone as a paragraph.
    """
    doc = parse.parse_document(text)
    gaps = adapter.gaps(doc.prose) if playbook else []
    if gaps:
        g = gaps[0]
        raise RenderError(f"the step \"{g.step.title}\" needs `{g.capability}`, and {adapter.name} {g.problem}")
    lines = text.split("\n")
    offset = doc.body_line - 1
    prose = doc.prose.split("\n")
    skipped: dict[int, str] = {}  # body line -> the skip line that replaces the step it opens
    for step in steps(doc.prose) if playbook else ():
        lacking = adapter.lacks(step)
        if lacking:
            skipped[step.first] = f"{step.marker} {adapter.skip_line(lacking[0])}"
            skipped.update({n: "" for n in range(step.first + 1, step.last + 1)})
    out: list[str] = []
    after_dropped = False  # the last line was left out, and stood alone as a paragraph
    for n, line in enumerate(lines, start=-offset):  # n counts body lines, so the frontmatter's are negative
        if n in skipped:
            if skipped[n]:
                out.append(adapter.map_names(skipped[n], path))
            continue
        mapped = adapter.map_names(line, path) if n < 0 or (n < len(prose) and line == prose[n]) else line
        if line.strip() and not mapped.strip():
            after_dropped = not out or not out[-1].strip()
            continue
        if after_dropped and not mapped.strip():
            after_dropped = False
            continue
        after_dropped = False
        out.append(mapped)
    result = "\n".join(out)
    if doc.frontmatter is not None:
        try:
            name = (parse.parse_document(result).frontmatter or {}).get("name")
        except parse.ParseError as e:
            raise RenderError(f"the mapped frontmatter no longer parses: {e}") from None
        if name != doc.frontmatter.get("name"):
            raise RenderError(f"the mapping changed the frontmatter's `name` to `{name}`, and a harness finds the file by it")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Render a playbook as a harness's adapter says it should read.")
    parser.add_argument("playbook", type=Path)
    parser.add_argument("--adapter", type=Path, required=True, help="an adapter instance, such as library/adapters/claude-code.md")
    parser.add_argument("--without", action="append", default=[], metavar="CAPABILITY", help="render as if the adapter lacked this capability")
    parser.add_argument("--at", default="", metavar="PATH", help="the playbook's path in the library, so the adapter's rows for that one file apply too")
    args = parser.parse_args(argv)
    unknown = [c for c in args.without if c not in NAMES]
    if unknown:
        print(f"harness: `{unknown[0]}` is no capability; use one of {', '.join(NAMES)}", file=sys.stderr)
        return 2
    try:
        adapter = Harness.read(args.adapter).without(args.without)
        sys.stdout.write(render(args.playbook.read_text(encoding="utf-8"), adapter, path=args.at))
    except (RenderError, parse.ParseError, OSError) as e:
        print(f"harness: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
