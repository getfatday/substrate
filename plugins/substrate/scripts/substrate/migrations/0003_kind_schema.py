"""Schema 3 to 4: the kind widens.

Schema 4 adds what a kind may declare: a creation `mode`, `## Hooks` on its lifecycle moves,
`## Children` it hosts, the `## Phases` a conversational kind asks, the `## Scoped` operations
that run a playbook or principle of their own, facet columns in `## Sections`, a placement
`path` column in the manifest's Collections, the reserved fields every kind takes, a logic file
beside the kind, and a `schema-version` line, which must be its host's. A schema 3 checker
refuses the new keys and columns, so the version moves.

Every new key is optional, so a schema 3 kind is a schema 4 kind as it stands. Only the file that
describes the built-in kind, the one named `kind`, changes: it gains the Fields rows for the new
keys and tables, `display`, `format` and `lines-max` among them, and the paragraphs that say what each does before its `## Fields` heading, as
this version writes it. The runner moves the manifest's own line to 4.
"""
from __future__ import annotations

import re

TOUCHES = {"kinds"}
FRONT = re.compile(r"\A---\n(.*?\n)---\n", re.S)
NAME = re.compile(r"^name:[ \t]*(.*?)[ \t]*$", re.M)
TRIGGERS_ROW = re.compile(r"^\|[ \t]*triggers[ \t]*\|.*\n", re.M)
LIFECYCLE_ROW = re.compile(r"^\|[ \t]*lifecycle[ \t]*\|.*\n?", re.M)
SCHEMA_ROW = re.compile(r"^\|[ \t]*schema-version[ \t]*\|", re.M)
DESCRIPTION_ROW = re.compile(r"^\|[ \t]*description[ \t]*\|.*\n", re.M)
DISPLAY_ROW = "| display | string | no | frontmatter | | | | |\n"
FIELDS = "\n## Fields\n"
AFTER_TRIGGERS = '| schema-version | number | no | frontmatter | | | | |\n| mode | enum | no | frontmatter | | | template, conversational, reverse | "template" |\n| format | enum | no | frontmatter | | | markdown, tsv | "markdown" |\n| lines-max | number | no | frontmatter | | | | |\n'
AFTER_LIFECYCLE = "| hooks | record | no | table | Hooks | | | |\n| children | record | no | table | Children | | | |\n| phases | record | no | table | Phases | | | |\n| scoped | record | no | table | Scoped | | | |\n"
PARAGRAPHS = (
    "A kind may say which schema it is written in with `schema-version`, as define writes it. The number must be the host's, the one its manifest records, and upgrade moves both together. A kind without the line is read in its manifest's schema.",
    'Every kind takes seven fields without declaring them, which the tools that scan and lint a host set: `inferred`, a bool that says a field was filled by inference until a person confirms the file; `supersedes` and `superseded-by`, a link each, to the file this one replaces and to the file that replaces it; `supersedes-propagated`, a bool that says the back-link is written; `contradiction-with`, one link or a list, to files that state the opposite; `depends-on`, one link or a list, to the files this one is written from; and `checked-at`, the commit those files were at when this one was last found to still hold. Their links are not resolved, since lint reports one that dangles, and `check` notes a `depends-on` that names nothing. `check` also notes each file that is behind one it depends on, read from git history, and each file that waits for one of those (`behind.py`). A kind that declares one of these names keeps its own field.',
    'A link field is a relationship. Its `target` is the kind it links to, and a `link` holds one while `links` holds many. Which kinds link to a kind is derived from their fields, never declared, so it cannot go stale. A link, or a child, may name a kind the host does not define yet: the kind loads, `check` notes it, and a value resolves to nothing until that kind exists.',
    "`mode` says how a new instance is written. `template`, the default, writes it from the kind's create template. `conversational` asks each row of a `## Phases` table (`phase`, `asks`) in order, then writes the template. A `reverse` mode is accepted and read as `template`.",
    "A kind with a lifecycle may hang hooks on its moves in a `## Hooks` table, one row per hook: `from`, `to`, `hook`, and `does`, `skill` and `message` as the hook needs. A `guard` is judged before the move and refuses it with its `message`, or by the `skill` it names. An `action` runs its `skill` after the move, and the move stands if it fails. A `notify` row says whom to tell, and never blocks. `from` may be `*`, any state, and a hook on the exact move replaces the `*` ones of the same hook. Hooks run in the order the table lists them, a kind's own before the ones it inherits through `extends`. A `skill` cell's first token is the path of the file that does the work, such as a principle's `SKILL.md`, and its other words are its arguments. `check` finds the path from the host's root, then from the host's library copy, `.substrate/library/workflow.claude-code/`, and reports `link-unresolved` when neither holds it. A first token with no `/` names a skill, as the document plugin names one, such as `peer-review check`: `.claude/skills/<name>/SKILL.md` in the host, then `skills/<name>/SKILL.md` in the library copy. A host with no library copy gets a note instead.",
    "A `## Scoped` table, with columns `operation`, `runs` and `why`, holds a row only for an operation that runs a different playbook or principle from the one that writes the kind's file, such as a move to `done` that runs a principle of its own. The operation's first word is an operation of the kind or one of the routes `store`, `list`, `get` and `validate`, and its other words narrow it. `runs` is found by path as a hook's `skill` is. The create operation names the playbook that writes the kind's file, when one does, once, as its first line, so it needs no row. The kind's skill says, for each row, \"Before `<operation>`, follow `<path>`\". A kind's own row replaces the one of the same operation it inherits through `extends`.",
    "A kind may host files of other kinds beside each instance. A `## Children` table lists them: a `name`, the `kind`, and the `path` from the hosting file's folder, such as `./stories/{story-id}.md`, where each `{field}` is a field of that kind. A Sections row with a `file` and a `kind` is a facet: the section may move to that file beside the instance, and a required facet section is present when either holds it. Where one kind is both a facet and a child, the facet's file is its place. A manifest's Collections row may add a `path` too, where a new file of the kind goes, built from its fields, such as `runbooks/{category}/{name}.md` under the glob `runbooks/*/*.md`. Every file the path can name must be one the glob binds.",
    "A kind may have a logic file, `<name>/logic.md` beside its definition, which its owner writes and define never does. Each `##` heading in it declares one item. `Operation: <name>` adds an operation, with its instructions under the heading. `Before: <operation>` and `After: <operation>` add instructions before or after that operation's steps, in file order. A `Subscriptions` table (`event`, `handler`, `condition`) names the events the kind listens for, and an `Enrichment` table (`setting`, `value`) tunes how enrich proposes its links. Any other heading declares nothing: `check` notes it and reads on. The define skill's `references/example/` holds a worked example: a kind and its logic file.",
    "`format` says what the kind's files are written in. `markdown`, the default, reads `.md` files. `tsv` reads `.tsv` files, such as a log a helper appends to: each `## Fields` row is a column, in order, and the file's first row must name them exactly. Each later row is one record, and a row with another cell count fails `table-invalid`. TSV has no quoting, so a tab inside a cell splits it. A later row that repeats the header is skipped, since a log helper can write it again. A tsv kind's fields leave `source` empty or write `column`, each holds a string, enum, date, number or bool, and a `pattern`, when given, is a regex each cell must match whole, such as an ISO 8601 time. `field-required` fails an empty cell in a required column and `field-type` a cell of the wrong type or pattern. A tsv kind has no sections, children or lifecycle. A collection binds only files its kind can read, and one whose glob matches only files of the other format gets a note that says so.",
    "A kind may say how a title names it with `display`, such as `Meeting Note`. Without it, a title reads the name in words, `Meeting note`.",
    "Three rules hold a file to its `## Sections` table as a whole. `section-order` fails a file whose listed sections come out of the table's order, and skips a heading the table does not list. `sections-closed` fails each H2 the table does not list, so a file holds no section the kind does not name. It matches a heading exactly, as `section-required` does, so `Blast Radius` is not the section `Blast radius`, and the hint names the listed spelling. `lines-max` fails a file whose body runs past the kind's `lines-max`, a whole number of lines. It counts from the body's first non-blank line to its last, fenced code included, and leaves out the frontmatter and the stamp. A kind that lists `lines-max` sets the number, and one that sets the number lists the rule, or it fails to load.",
)


def _described(body: str) -> str:
    """The description of the built-in kind with the schema 4 rows and paragraphs."""
    triggers, lifecycle = TRIGGERS_ROW.search(body), LIFECYCLE_ROW.search(body)
    if SCHEMA_ROW.search(body) or not triggers or not lifecycle or lifecycle.start() < triggers.end():
        return body
    row = lifecycle.group()
    tail = AFTER_LIFECYCLE if row.endswith("\n") else "\n" + AFTER_LIFECYCLE.rstrip("\n")
    body = body[: triggers.end()] + AFTER_TRIGGERS + body[triggers.end() : lifecycle.end()] + tail + body[lifecycle.end() :]
    described = DESCRIPTION_ROW.search(body)
    if described and described.end() < triggers.end():
        body = body[: described.end()] + DISPLAY_ROW + body[described.end() :]
    if PARAGRAPHS[0] not in body and body.count(FIELDS) == 1:
        body = body.replace(FIELDS, "\n" + "\n\n".join(PARAGRAPHS) + "\n" + FIELDS)
    return body


def migrate(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for path, text in files.items():
        front = FRONT.match(text)
        name = NAME.search(front[1]) if front else None
        if name is None:
            continue
        name = name[1].strip("\"'")
        if name == "kind":
            new = _described(text[front.end():])
            if new != text[front.end():]:
                out[path] = text[: front.end()] + new
    return out
