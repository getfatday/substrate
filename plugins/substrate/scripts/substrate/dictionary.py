"""The dictionary: nine words for everything in Substrate, then what each part of a repository is. `parts --words` prints it.

The nine are written here alone. `docs/architecture.md` shows them, and a contract test holds the page to this file. The
parts are worked out each time: a type and a file of a type from the repository (graph.py), a rule from beside its code
(model.Rule), a command from what `--help` says, and a module from its own first words. A rule and a type say why they
exist too. So nobody keeps a list, and a part that says nothing of itself shows here as a gap.
"""
from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from . import graph, guard, heard, index, kindskill, rendered, routes, systems, validate
from .bind import display
from .model import BUILTIN, Rule

WORDS = {
    "Type": "What gives its things their states, links, rules and reactions",
    "Thing": "Something with a name and one home. A file, a run, a pull request. Rules, commands and actors are things too",
    "State": "One value from the list its type names. Written down, or worked out by looking",
    "Link": "One thing points at another and says how: made from, uses, holds, yields to. It has states too, such as behind or broken",
    "Change": "A thing or a link moved to another state and something noticed. A commit, an unsaved edit, a hook, a comparison, a clock and an outside message are only ways to notice",
    "Rule": "What must hold. A machine or words hold it. Where two rules meet, a link says which yields",
    "Reaction": "When this change, then that command, and what shows it was done",
    "Command": "What to do: a check, a script or prose. It can start others, here or through an issue",
    "Actor": "Who does it, and where",
}
PACKAGE = Path(__file__).resolve().parent
USAGE = re.compile(r"`[^`]*`")  # a command to type


@dataclass(frozen=True)
class Entry:
    """One part."""

    name: str
    type: str
    says: str  # what it is
    why: str = ""  # why it exists, for a rule and a type
    path: str = ""  # its file, from the root

    @property
    def lacks(self) -> tuple[str, ...]:
        """What it ought to say of itself and does not."""
        owed = {"type": self.type, "description": self.says, **({"why": self.why} if self.type in ("rule", "type") else {})}
        return tuple(what for what, said in owed.items() if not said)

    def line(self) -> str:
        why = f" Why: {_sentence(self.why or 'Not written down')}" if self.type in ("rule", "type") else ""
        return f"{self.name}: {self.type}. {_sentence(self.says or 'No description')}{why}"


def _sentence(text: str) -> str:
    """The text on one line, with its capital and its full stop."""
    text = " ".join(text.split())
    return text[:1].upper() + text[1:] + ("" if re.search(r"[.!?]['\"]?$", text) else ".")


def rules() -> dict[str, Rule]:
    """Every rule `check` or the guard reports."""
    return {**validate.RULES, **validate.STRUCTURAL, **index.RULES, **routes.RULES, **kindskill.RULES, **rendered.RULES, **systems.RULES, **heard.RULES, **guard.RULES}


def _modules(root: Path) -> Iterator[Entry]:
    """The checker's own code as the repository holds it, and the scripts beside it. Each says what it is in the first
    paragraph of its docstring that is more than a command to type."""
    home = PACKAGE if PACKAGE.is_relative_to(root) else root / ".substrate" / "substrate"
    for file in sorted([*home.parent.glob("*.py"), *home.rglob("*.py")]):
        said = ast.get_docstring(ast.parse(file.read_text(encoding="utf-8"))) or ""
        yield Entry(file.stem, "module", next((index.first(p) for p in said.split("\n\n") if re.search(r"\w", USAGE.sub("", p))), ""), path=display(file, root))


def entries(root: Path, report) -> list[Entry]:
    """Every part of a repository `check` has read (cli.Report): its types, the rules, the commands, its files, the code."""
    from . import cli  # cli runs parts, which runs this

    root, kinds = root.resolve(), {**BUILTIN, **report.kinds}
    opens = {", ".join(kind.triggers): name for name, kind in kinds.items() if kind.triggers}  # a type's own skill says only these (kindskill.py)
    return [
        *(Entry(name, "type", kind.description, kind.why) for name, kind in sorted(kinds.items())),
        *(Entry(name, "rule", rule.holds, rule.why) for name, rule in rules().items()),
        *(Entry(name, "command", does) for name, does in cli.COMMANDS.items()),
        *(Entry(t.name, t.type, f"Opens the type {opens[t.says]}: {t.says}" if t.says in opens else t.says or t.heard, path=path) for path, t in graph.of(root, report).things.items() if t.type not in ("kind", graph.FILE)),
        *_modules(root),
    ]


def lines(root: Path, report, names: list[str]) -> list[str]:
    """What `parts --words` prints: all of it, or the words and parts with these names. Raises KeyError for a name nothing has.
    The things of a type in another system may be thousands, so they show by name alone."""
    words, found = {word: f"{word}: {_sentence(means)}" for word, means in WORDS.items()}, entries(root, report)
    away = {i.path for i in report.outside}
    out = [] if names else [*words.values(), *(e.line() for e in found if e.path not in away)]
    for name in names:
        key = validate.key(name)
        mine = [line for word, line in words.items() if validate.key(word) == key]
        mine += [e.line() for e in found if name.removeprefix("./") == e.path or key in (validate.key(e.name), e.name.removeprefix("principle-"))]
        if not mine:
            raise KeyError(name)
        out += mine
    return out
