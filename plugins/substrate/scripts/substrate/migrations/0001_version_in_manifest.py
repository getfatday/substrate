"""Schema 1 to 2: the manifest alone records the schema version.

Schema 1 asked each kind file for `schema-version` as well, and the checker refused a kind whose
number was not its own. One host's kinds are read by one checker, so the number said nothing the
manifest's did not, and a kind could disagree with its manifest. It also meant every later
migration would rewrite every kind, the ones the owner edited included, just to move a number.

Schema 2 drops the line from each kind file. The file that describes the built-in kind, the one
named `kind`, also drops its Fields row for it. A kind file without the line, or without
frontmatter at all, holds nothing to move and is left alone: `check` reports what else it lacks.
A line with any value but 1 contradicts schema 1, so the run stops on it. The runner moves the
manifest's own line to 2.
"""
from __future__ import annotations

import re

TOUCHES = {"kinds"}
FRONT = re.compile(r"\A---\n(.*?\n)---\n", re.S)
VERSION = re.compile(r"^schema-version:[ \t]*(.*?)[ \t]*\n", re.M)
NAME = re.compile(r"^name:[ \t]*(.*?)[ \t]*$", re.M)
ROW = re.compile(r"^\|[ \t]*schema-version[ \t]*\|.*\n", re.M)


def migrate(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for path, text in files.items():
        front = FRONT.match(text)
        found = VERSION.findall(front[1]) if front else []
        if not found:
            continue
        if found != ["1"]:
            raise ValueError(f"{path}: `schema-version: {', '.join(found)}` is not the one line `schema-version: 1` that schema 1 writes")
        body = text[front.end():]
        name = NAME.search(front[1])
        if name and name[1].strip("\"'") == "kind":
            body = ROW.sub("", body, count=1)
        out[path] = "---\n" + VERSION.sub("", front[1], count=1) + "---\n" + body
    return out
