"""`substrate parts`: how the pieces of a repository fit together now, worked out from its types each time it is asked.

    parts                                each type, the words that open it, its skill, the playbook its steps come from,
                                         its files, and each text for agents whose last test no longer counts
    parts NAME ...                       one thing, by its name, path or link: what it points at and what points at it
                                         (graph.py), and of a plan, what each step is now
    parts --words [NAME ...]             the nine words, then what each part is, a line each (dictionary.py)
    parts --json                         every thing and every link, as data
    parts --tested WHERE PATH ...        these texts were tried as they stand. WHERE is the page, or a few words on it
    parts --same WHY PATH ...            what changed since alters no meaning, so the last test stands

Only a test is written down, in `tested.json` beside the manifest, since no file can show it. `try` keeps each adapter's
run there too (systems.py), and that one `check` asks for. A text for agents is a
file of a kind in TEXT_KINDS or of one that extends it, or a type's own page, and that Substrate did not write: what it
generates is as good as its source, which is where a change goes. Its test is behind when its words change, or when a rule
of its type's playbook does. Each paragraph, step or row of a playbook counts as one, so the list names the one that changed. An edit
alone never brings a text up to date (docs/research/architecture.md).

It fails nothing, and `check` is silent on it: a new rule flags every text at once, and a person picks which to try again. It calls no model and cannot tell whether a test was good.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import dictionary, graph, kindskill, provenance, steps, validate
from .bind import beside, display
from .heard import HEAR
from .model import KIND, TESTED, WRITER, Behind, Instance, Kind, Manifest, reference

WRITTEN = re.compile(r"\A" + re.escape(WRITER).replace(r"\{\}", "([^`]+)"))


@dataclass(frozen=True)
class Part:
    """One type, and what hangs on it. Every path is from the root."""

    kind: Kind
    skill: str | None  # the skill its words open, when it is there
    steps: tuple[str, ...]  # the playbooks its operations run
    globs: tuple[str, ...]
    files: tuple[str, ...]
    texts: tuple[str, ...]  # those of its files that an agent follows and that someone wrote here
    bound: tuple[str, ...] = ()  # the rows that bind it to another system, in place of a folder


def parts(root: Path, manifest: Manifest, kinds: Mapping[str, Kind], instances: Iterable[Instance]) -> list[Part]:
    """Each type the manifest registers, by name, then the type `kind` where somebody wrote a type's page here."""
    instances = list(instances)
    held: dict[str, list[str]] = {}
    for i in instances:
        held.setdefault(i.kind, []).append(i.path)
    out = []
    for name, kind in sorted(kinds.items()):
        skill, files = kindskill.path(name), sorted(held.get(name, ()))
        named = [reference(row.runs) for row in kind.scoped]
        folders = kindskill.sources(root, manifest, kind)
        if "create.md" in folders and (m := WRITTEN.match((root / folders["create.md"] / "create.md").read_text(encoding="utf-8"))):
            named.insert(0, m[1])
        steps = dict.fromkeys(found for n in named if (found := validate.find(root, n.removeprefix(validate.LIBRARY_COPY + "/"))) and found.endswith(".md"))
        out.append(Part(kind, skill if kind.triggers and (root / skill).is_file() else None, tuple(steps),
                        kindskill.files(manifest, name), tuple(files), tuple(f for f in files if not provenance.ours(root / f)) if kind.is_text else (), tuple(str(b) for b in manifest.bound if b.kind == name)))
    own = {i.path for i in instances if i.kind == KIND.name} | {display(f, root) for f in manifest.kinds.values() if f.is_relative_to(root.resolve())}
    texts = tuple(f for f in sorted(own) if not provenance.ours(root / f))
    return [*out, Part(KIND, None, (), kindskill.files(manifest, KIND.name), tuple(sorted(own)), texts)] if texts else out


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def rules(text: str) -> dict[str, str]:
    """Each rule of a playbook: its hash, and how it opens."""
    lines = text.splitlines()
    return {digest(line): " ".join(line.split()[:8]) for line in lines if line.strip() and not line.startswith(("#", "```"))}


def covers(root: Path, path: str, typed: Set[Path], page: bool) -> list[Path]:
    """The files that are one text: the file, and each Markdown file of a skill's folder, or of the folder a type's `page`
    has beside it, that is no file of a type itself."""
    file = root / path
    folder = file.parent if file.name == "SKILL.md" else file.with_suffix("") if page else None
    return [file, *sorted(f for f in folder.rglob("*.md") if f not in typed and f != file)] if folder else [file]


def words(files: list[Path]) -> str:
    """The hash of a text, over the files it covers."""
    return provenance.digest({f.relative_to(files[0].parent).as_posix(): provenance.normal(f.read_text(encoding="utf-8")).encode() for f in files})[len("sha256:"):][:12]


@dataclass
class Book:
    """What was tested: a line for each text, the rules of each playbook those tests were made under, and a line for the
    last passing run of each adapter."""

    path: Path
    tests: dict[str, dict[str, str]]
    rules: dict[str, dict[str, str]]
    adapters: dict[str, dict[str, object]]

    @classmethod
    def beside(cls, manifest: Path) -> Book:
        path = beside(manifest, "tested.json")
        held = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return cls(path, held.get("tests", {}), held.get("rules", {}), held.get("adapters", {}))

    def save(self) -> None:
        used = {row.get("rules") for row in self.tests.values()}
        rows = lambda held: ",\n".join(f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(held.items()))
        held = {"adapters": self.adapters, "rules": {k: v for k, v in self.rules.items() if k in used}, "tests": self.tests}
        parts = [f'  "{name}": {{\n{rows(held[name])}\n  }}' for name in held if held[name]]
        self.path.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8")


@dataclass(frozen=True)
class Text:
    """A text for agents as it stands: the hash of its words, the rules its type's playbooks hold, and the files of both."""

    path: str
    words: str
    rules: Mapping[str, str]
    files: tuple[str, ...] = ()
    steps: tuple[str, ...] = ()


def texts(root: Path, found: Iterable[Part]) -> dict[str, Text]:
    found = list(found)
    typed = {root / f for p in found for f in p.files}
    held = {s: rules((root / s).read_text(encoding="utf-8")) for p in found if p.texts for s in p.steps}
    out = {}
    for p in found:
        for f in p.texts:
            files = covers(root, f, typed, p.kind is KIND)
            out[f] = Text(f, words(files), {h: r for s in p.steps for h, r in held[s].items()}, tuple(display(x, root) for x in files), p.steps)
    return out


def behind(held: Mapping[str, Text], book: Book) -> list[Behind]:
    """Each text whose last test is behind its words, and each whose last test is behind the rules it was made under."""
    out = []
    for path, text in held.items():
        row = book.tests.get(path)
        if row is None:
            continue
        again = f"try it again, then run `substrate parts --tested WHERE {path}`"
        if row["words"] != text.words:
            out.append(Behind(path, TESTED, text.files, ("its words changed",), again))
        old = book.rules.get(row.get("rules", ""))
        if old is None:
            why = ["nobody kept which rules it was tested under"] if text.rules else []
        else:
            gone, new = [old[h] for h in old if h not in text.rules], [text.rules[h] for h in text.rules if h not in old]
            why = [f"a rule {'changed' if r in new else 'went'}: {r} ..." for r in gone] + [f"a new rule: {r} ..." for r in new if r not in gone]
        if why:
            out.append(Behind(path, TESTED, text.steps, tuple(why), again))
    return out


def record(book: Book, chosen: Iterable[Text], today: str, tested: str = "", same: str = "") -> None:
    """Write down a test, or that the last one stands. Raises ValueError for `same` on a text with no test."""
    for t in chosen:
        if not tested and t.path not in book.tests:
            raise ValueError(f"{t.path} has no test on record, so none can stand")
        version = digest("".join(sorted(t.rules)))
        if t.rules:
            book.rules[version] = dict(t.rules)
        row = {"tested": tested, "on": today} if tested else {k: v for k, v in book.tests[t.path].items() if k in ("tested", "on")} | {"same": same}
        book.tests[t.path] = row | {"words": t.words} | ({"rules": version} if t.rules else {})


def why(path: str, late: Iterable[Behind]) -> list[str]:
    """Why the last test of a text is behind, a line each."""
    return [f"    {w}" for b in late if b.path == path and b.how == TESTED for w in b.why]


def lines(found: Iterable[Part], held: Mapping[str, Text], book: Book, report) -> list[str]:
    """What `parts` prints: the map, then what it adds up to."""
    out, counted, late, never, old = [], 0, 0, 0, behind(held, book)
    for p in found:
        out.append(p.kind.name + (f": say {', '.join(f'`{w}`' for w in p.kind.triggers)}" if p.kind.triggers else ""))
        out += [f"  skill: {p.skill}"] if p.skill else []
        out += [f"  steps from: {s}" for s in p.steps]
        if p.files or p.globs or not p.bound:
            out.append(f"  files: {len(p.files) or 'none'}" + (f" in {', '.join(p.globs)}" if p.globs else "") + (f". {len(p.texts)} written here, the rest by Substrate" if p.texts and len(p.texts) < len(p.files) else ""))
        out += [f"  {line}" for line in report.heard.holds(p.kind.name)]
        for f in p.texts:
            because, counted = why(f, old), counted + 1
            never += f not in book.tests
            late += bool(because)
            out += [f"  behind: {f}", *because] if because else []
    return [*out, f"{counted} texts for agents. {counted - late - never} tested as they stand, {late} behind, {never} with no test on record."]


MOST = 20  # the things that do not fit their type which one answer shows


def _unfit(report, t: graph.Thing) -> list[str]:
    """How a thing in another system breaks its type, or how each thing of a type does."""
    if t.type != "kind":
        wrong = [f"    {v.message}" for v in report.unfit.get(t.path, ())]
        return [f"  does not fit `{t.type}`. Mend it in its system, or change the type:", *wrong] if wrong else []
    wrong = [f"    {i.path}: {v.message}" for i in report.outside if i.kind == t.name for v in report.unfit.get(i.path, ())]
    return ["  do not fit it. Mend each in its system, or change the type:", *wrong[:MOST], *([f"    and {len(wrong) - MOST} more"] if len(wrong) > MOST else [])] if wrong else []


def _steps(report, path: str) -> list[str]:
    """The steps of a plan and what each is now, with what was last heard of what it waits for elsewhere."""
    i = next((i for i in report.instances if i.path == path), None)
    plan = steps.read(i.prose) if i and i.kind in report.kinds and steps.RULE in report.kinds[i.kind].rules else []
    return ["  steps:", *(f"    {row}" for row in steps.rows(plan, steps.order(plan, report.heard.look)))] if plan else []


def main(argv: list[str]) -> int:
    from . import cli  # cli runs this module, so it is read only here

    parser = argparse.ArgumentParser(prog="substrate parts", description="Show how the types, their skills, playbooks and files fit together, and which texts for agents to try again.")
    parser.add_argument("paths", nargs="*", help="things to show, by name or path, or the texts a test is about")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--json", action="store_true", help="print every thing and link as JSON")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--words", action="store_true", help="say what each part is, and why each rule and type exists, after the nine words it is said in")
    how.add_argument("--tested", default="", metavar="WHERE", help="write down that these texts were tried as they stand, and where the test is")
    how.add_argument("--same", default="", metavar="WHY", help="write down that the last test stands, and why")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = (args.manifest or root / ".substrate" / "manifest.md").resolve()
    report = cli.check(root, manifest) if manifest.is_file() else None
    if report is None or report.manifest is None:
        print(f"substrate parts: no manifest at {manifest} that loads", file=sys.stderr)
        return 2
    if args.words:
        try:
            print("\n".join(dictionary.lines(root, report, args.paths)))
        except KeyError as e:
            print(f"substrate parts: nothing here is named {e.args[0]}", file=sys.stderr)
            return 2
        return 0
    found = parts(root, report.manifest, report.kinds, report.instances)
    held, book = texts(root, found), Book.beside(manifest)
    paths = [display((root / p).resolve(), root) for p in args.paths]
    if args.tested or args.same:
        unknown = next((p for p in paths if p not in held), None)
        if unknown or not paths:
            print(f"substrate parts: {f'{unknown} is no text for agents that a type holds' if unknown else 'name the texts'}", file=sys.stderr)
            return 2
        try:
            record(book, [held[p] for p in paths], date.today().isoformat(), args.tested, args.same)
        except ValueError as e:
            print(f"substrate parts: {e}", file=sys.stderr)
            return 2
        book.tests = {p: row for p, row in book.tests.items() if p in held}
        book.save()
    if args.tested or args.same:
        print("\n".join(lines([p for p in found if set(paths) & set(p.files)], held, book, report)))
        return 0
    if not (args.json or args.paths):
        print("\n".join(lines(found, held, book, report)))
        return 0
    whole = graph.of(root, report)
    if args.json:
        print(json.dumps(whole.json(), indent=1))
        return 0
    for name, path in zip(args.paths, paths):
        things = whole.find(path) or whole.find(name)
        if not things:
            silent = [str(b) for b in report.manifest.bound if not any(i.kind == b.kind for i in report.outside)]
            print(f"substrate parts: nothing here is named {name}" + (f". Nobody has asked for {', '.join(f'`{b}`' for b in silent)} here: run `{HEAR}`" if silent else ""), file=sys.stderr)
            return 2
        for t in things:
            kind = next((p for p in found if t.type == "kind" and p.kind.name == t.name), None)
            print("\n".join(graph.lines(whole, t) + (lines([kind], held, book, report)[1:-1] if kind else []) + _unfit(report, t) + _steps(report, t.path)))
            if t.path in held:
                because = why(t.path, report.behind)
                print("\n".join(["  no test on record"] if t.path not in book.tests else ["  try it again:", *because] if because else ["  tested as it stands"]))
    return 0
