"""Schema 2 to 3: a kind with operations carries the words a request names it by.

Schema 3 adds `triggers` to the kind: the words or phrases a person uses for one file of the
kind, its name first. A kind with triggers gets a skill whose description is those words, so a
plain request such as "write me a PRD" finds the kind's operations without a command
(docs/research/discovery.md, design F). A schema 2 checker refuses the key, so the version moves.

Each kind whose page names its own create operation, as define writes it (`- Create one:
`<name>/create.md``), gains `triggers: ["<name>"]` as the last line of its frontmatter, which is
what define now writes for answers that give no triggers. A library kind has no operations and
is left alone. So is a kind that has `triggers` already. The file that describes the built-in kind,
the one named `kind`, gains the Fields row for the key after its `status-field` row, and the
paragraph that says what the key does before the one on lifecycles, as this version writes it. The
runner moves the manifest's own line to 3. Upgrade then writes each kind's skill.
"""
from __future__ import annotations

import json
import re

TOUCHES = {"kinds"}
FRONT = re.compile(r"\A---\n(.*?\n)---\n", re.S)
NAME = re.compile(r"^name:[ \t]*(.*?)[ \t]*$", re.M)
TRIGGERS = re.compile(r"^triggers[ \t]*:", re.M)
STATUS_ROW = re.compile(r"^\|[ \t]*status-field[ \t]*\|.*\n", re.M)
TRIGGERS_ROW = re.compile(r"^\|[ \t]*triggers[ \t]*\|", re.M)
ROW = "| triggers | list | no | frontmatter | | | | |\n"
LIFECYCLE = "A kind with a status has a lifecycle:"
PARAGRAPH = (
    "A kind with `triggers` is found from a plain request. Each trigger is a word or phrase a person uses for one file of the kind, "
    "such as `prd` or `requirements document`, the kind's name first. Such a kind gets a skill of its own, `.claude/skills/<name>/SKILL.md`, "
    "whose description is its triggers and nothing else, and `check` fails a trigger that two kinds share (`trigger-shared`).\n\n"
)


def migrate(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for path, text in files.items():
        front = FRONT.match(text)
        name = NAME.search(front[1]) if front else None
        if name is None:
            continue
        name = name[1].strip("\"'")
        head, body = front[1], text[front.end():]
        if name == "kind":
            row = STATUS_ROW.search(body)
            if row and not TRIGGERS_ROW.search(body):
                body = body[:row.end()] + ROW + body[row.end():]
                if "A kind with `triggers`" not in body and body.count(LIFECYCLE) == 1:
                    body = body.replace(LIFECYCLE, PARAGRAPH + LIFECYCLE)
                out[path] = text[:front.end()] + body
            continue
        if TRIGGERS.search(head) or not re.search(rf"^- Create one: `{re.escape(name)}/create\.md`$", body, re.M):
            continue
        out[path] = "---\n" + head + f"triggers: {json.dumps([name])}\n" + "---\n" + body
    return out
