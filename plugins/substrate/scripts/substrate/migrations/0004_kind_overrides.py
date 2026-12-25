"""Schema 4 to 5: a kind declares what it changes of what it inherits.

Schema 5 holds an extension to the kind it extends (D122, D129): it may add, and it changes what it
inherits only where an `## Overrides` table names it, one row per change with its reason. A schema 5
checker refuses an undeclared loosening, so the version moves.

Two files change. The file that describes the built-in kind, the one named `kind`, gains the Fields
row for the table after its `scoped` row, and the paragraph that says what the table does before the
one on children, as this version writes it. The library kind `procedure`, which extends `playbook`
and makes its owner and reply lines optional, gains the table that declares both. A kind that has the
table already is left alone. The runner moves the manifest's own line to 5.
"""
from __future__ import annotations

import re

TOUCHES = {"kinds"}
FRONT = re.compile(r"\A---\n(.*?\n)---\n", re.S)
NAME = re.compile(r"^name:[ \t]*(.*?)[ \t]*$", re.M)
EXTENDS = re.compile(r"^extends:[ \t]*playbook[ \t]*$", re.M)
SCOPED_ROW = re.compile(r"^\|[ \t]*scoped[ \t]*\|.*\n?", re.M)
OVERRIDES_ROW = re.compile(r"^\|[ \t]*overrides[ \t]*\|", re.M)
ROW = "| overrides | record | no | table | Overrides | | | |"
CHILDREN = "A kind may host files of other kinds beside each instance."
PARAGRAPH = (
    "A kind that extends another keeps every check and every step it inherits, and may add its own. "
    "To change what it inherits, such as making a required field optional, it names the change in an `## Overrides` table, "
    "with columns `inherited` and `why`, one row per change: `field <name>`, `section <heading>`, `lifecycle` or `lines-max` of the kind it extends. "
    "`check` notes each row, and a kind that loosens its base where no row says so, or names something its base does not hold, fails to load (D129).\n\n"
)
TABLE = (
    "\n## Overrides\n\n"
    "| inherited | why |\n"
    "|---|---|\n"
    "| field owner | a procedure runs as a step of the playbooks that call it, so the calling playbook owns the outcome |\n"
    "| field reply | the calling playbook writes the reply, so a procedure gives none |\n"
)


def migrate(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for path, text in files.items():
        front = FRONT.match(text)
        name = NAME.search(front[1]) if front else None
        if name is None:
            continue
        name, head, body = name[1].strip("\"'"), front[1], text[front.end():]
        if "\n## Overrides\n" in body:
            continue
        if name == "kind":
            row = SCOPED_ROW.search(body)
            if row and not OVERRIDES_ROW.search(body):
                line = row.group()
                body = body[: row.end()] + (ROW + "\n" if line.endswith("\n") else "\n" + ROW) + body[row.end():]
                if PARAGRAPH.strip() not in body and body.count(CHILDREN) == 1:
                    body = body.replace(CHILDREN, PARAGRAPH + CHILDREN)
                out[path] = text[: front.end()] + body
        elif name == "procedure" and EXTENDS.search(head):
            out[path] = text.rstrip("\n") + "\n" + TABLE
    return out
