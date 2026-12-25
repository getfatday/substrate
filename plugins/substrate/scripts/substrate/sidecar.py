"""`python3 -m scripts.substrate.sidecar NAME [--root HOST]`

Write the kind NAME's logic file, `.substrate/kinds/NAME/logic.md`, from the document plugin's
custom logic file for the type NAME, `.config/documents/types/NAME.skill.md`. The define skill
runs it before the generator when it turns one of the plugin's types into a kind.

Each heading is renamed and every other line is kept, line for line, so a line number in the
logic file is the same line of the plugin's file:

    ## Operations, then ### <op>        ## Operation: <op>
    ## Hooks, then ### pre-<op>         ## Before: <op>       update-status is transition,
    ## Hooks, then ### post-<op>        ## After: <op>        store is create
    ## Subscriptions                    the same table
    scripts/inherit-parent-fields.sh    python3 .substrate/substrate inherit, which takes the same flags

It refuses what the plugin's generator refuses, naming the plugin's file and its line, and writes
nothing: a hook not named `pre-<op>` or `post-<op>`, an operation declared twice or one every kind
has already, a file that declares nothing, and each refusal of the logic file's reader, such as an
unknown event or a condition outside the grammar. A heading the logic file does not read is a
`warn` line, as the plugin warns of an unknown heading, and the file is still written.

Exit 0 when the logic file is written or already holds the same text, 1 when it holds other text
(a conflict: the owner's logic file is never replaced), 2 when the plugin's file is missing or refused.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

from . import bind, parse
from .model import OPERATIONS, TRANSITION, LogicError

TYPES = Path(".config/documents/types")
H3 = re.compile(r" {0,3}### +(.*?)(?: +#+)? *$")
HOOK = re.compile(r"(pre|post)-([a-z][a-z0-9]*(?:-[a-z0-9]+)*)")
POSITION = {"pre": "Before", "post": "After"}
RENAMED = {"update-status": TRANSITION, "store": "create"}  # the plugin's operation names that Substrate spells its own way
BUILT_IN = OPERATIONS + (TRANSITION,) + tuple(RENAMED)
# The plugin's inherit script, however a hook calls it, and the host's command of the same flags and output.
INHERIT = re.compile(r"(?:(?:bash|sh) +)?[^\s`'\"]*scripts/inherit-parent-fields\.sh")


class Refused(ValueError):
    """The plugin's file holds something the kind's logic file cannot. Nothing was written."""


def translate(text: str, source: str) -> str:
    """The logic file for the plugin's custom logic `text`, with the same number of lines."""
    lines = text.split("\n")
    section = None
    seen: dict[str, int] = {}
    for n, line in enumerate(lines):
        lines[n] = line = INHERIT.sub("python3 .substrate/substrate inherit", line)
        h2, h3 = parse.H2.fullmatch(line), H3.fullmatch(line)
        if h2:
            section = h2.group(1).strip()
            if section in ("Operations", "Hooks"):
                lines[n] = ""
        elif h3 and section == "Operations":
            op = h3.group(1).strip()
            if op in seen:
                raise Refused(f"{source}: line {n + 1}: duplicate operation `{op}`: declared twice, first at line {seen[op]}; remove one")
            if op in BUILT_IN:
                raise Refused(f"{source}: line {n + 1}: operation `{op}` collides with a default operation every kind has, and overrides are not supported; hook it with `pre-{op}` or `post-{op}`, or rename it")
            seen[op] = n + 1
            lines[n] = f"## Operation: {op}"
        elif h3 and section == "Hooks":
            hook = HOOK.fullmatch(h3.group(1).strip())
            if hook is None:
                raise Refused(f"{source}: line {n + 1}: hook `{h3.group(1).strip()}` does not match `pre-{{op}}` or `post-{{op}}`; name it after the operation it runs before or after, such as `pre-create`")
            lines[n] = f"## {POSITION[hook[1]]}: {RENAMED.get(hook[2], hook[2])}"
    return "\n".join(lines)


def read(text: str, source: str) -> tuple[str, ...]:
    """The headings the logic file `text` does not read, or Refused with the reader's message."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / bind.LOGIC
        path.write_text(text, encoding="utf-8")
        try:
            return bind.read_logic(path).ignored
        except LogicError as e:
            if str(e).startswith("it declares no operation"):
                raise Refused(f"{source}: the file declares no operations, hooks or subscriptions; add one, or remove the file") from None
            raise Refused(f"{source}: {e}") from None
        except parse.ParseError as e:
            raise Refused(f"{source}: {e}") from None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sidecar", description=__doc__.split("\n\n")[1])
    ap.add_argument("name", help="the plugin's type, and the kind it becomes")
    ap.add_argument("--root", default=".", help="the host (default: the current folder)")
    args = ap.parse_args(argv)
    root = Path(args.root)
    source = (TYPES / f"{args.name}.skill.md").as_posix()
    if not (root / source).is_file():
        print(f"sidecar: {source} does not exist", file=sys.stderr)
        return 2
    try:
        text = translate((root / source).read_text(encoding="utf-8").removeprefix("\ufeff"), source)
        ignored = read(text, source)
    except Refused as e:
        print(f"sidecar: {e}. Nothing was written.", file=sys.stderr)
        return 2
    dest = Path(".substrate/kinds") / args.name / bind.LOGIC
    for heading in ignored:
        print(f"  warn {source}: `## {heading}` is not a heading the logic file reads, so it is ignored")
    if (root / dest).exists():
        if (root / dest).read_text(encoding="utf-8") == text:
            print(f"  unchanged {dest.as_posix()}")
            return 0
        print(f"  conflict {dest.as_posix()}: it holds other text than {source} gives; nothing was written")
        return 1
    (root / dest).parent.mkdir(parents=True, exist_ok=True)
    (root / dest).write_text(text, encoding="utf-8")
    print(f"  write {dest.as_posix()}: from {source}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
