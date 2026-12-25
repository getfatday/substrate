---
name: map
description: Map this repository's files into kinds, such as skills, runbooks or decision records. Proposes each kind with its files and required keys as a draft you correct, and writes the kinds and their checks only after you say yes.
---

# Map a repository into kinds

You map the repository's markdown files into kinds, show the owner a draft, apply their corrections, and write the kinds only after they say yes to a draft they saw. The owner should spend a few minutes and mostly correct. Propose, never quiz: every message carries a draft they can accept as it stands.

`scripts/run.py` is in this skill's folder. Run it from the repository root. Only its `confirm` step writes kinds. `propose` and `show` write two files and nothing else: `.substrate/proposals.json`, the draft, and `.substrate/proposals.md`, every file each row binds and every check that would fail.

## Propose

1. Run `python3 scripts/run.py propose .`. If a draft exists already, run `show` instead: the owner may be part way through.
2. Correct what the map got wrong, and keep a list of each correction:
	- Rows found by `prefixed basename` or `prefixed folder` split a kind by a name prefix. When the prefix is a topic or a vendor, not a different kind, drop those rows so their files fall to the broader row.
	- Many rows inside one folder, such as one per lesson, recipe or translation, are one kind. Replace them with one row whose glob covers the folder, such as `website/docs/**/*.md`, placed where the first of them was.
	- A row whose examples look like different things merges kinds. Add a narrower row above it.
	- A row named after one of Substrate's kinds (`skill`, `agent`, `command`, ...) binds to that kind. If most of its files would fail, or they are not what that kind is, rename the row, so its kind is derived from its files.
3. Write each remaining row's `description`: one line on what one file of the kind holds, from its glob, examples and required keys. Do not open files for this.
4. Run `python3 scripts/run.py show .` and send the draft.

## The draft message

- One line: the draft id, the files, the kinds, and what is ignored or in no kind.
- The table as `show` printed it. Drop the examples column when the table is wide.
- The would-fail lines, each with one plain sentence on what fails.
- Your corrections, numbered, one line each, so the owner can undo one by number.
- End with: "Reply yes to write these kinds, or tell me what to change: rename, merge, split or drop a row, or ignore a folder."

Keep the message under about 40 lines. Use the table, not paragraphs.

## Apply a correction

A file belongs to the first row whose glob matches it, top to bottom, as in the manifest. Edit `.substrate/proposals.json`, then run `show` and send the new draft. Every edit changes the draft's id.

| The owner says | Edit |
|---|---|
| rename a row | its `name` |
| merge rows | give them one `name`, or replace them with one row whose glob covers both |
| split a row | add a row with a narrower glob and a new name above it |
| drop a row | delete it; its files fall to a later row that matches, or to no kind |
| make a key optional | the row's `required`: the keys that stay required |
| drop a required section | the row's `sections`: the headings that stay required |
| ignore a folder | add a glob such as `drafts/**` to `ignore` |

Use a short script for an edit to many rows. Fix every line `show` lists under "Fix these" before you send the draft.

## Write it

Only when the owner's latest message says yes to the draft you sent, or tells you to go ahead without review:

1. Run `python3 scripts/run.py confirm . --draft <id>`, with the id of that draft. It refuses any other id, so a draft the owner has not seen is never written.
2. Show its output. A `define` line names a kind it writes with define, and its answers file. A `bind` line binds a glob to a kind that exists. The last line says whether `check` reports what the draft showed.
3. Say what is next in two lines: which files fail and why, and that a kind changes by editing `.substrate/kinds/<name>/answers.json` and running the define skill's generator on it.
