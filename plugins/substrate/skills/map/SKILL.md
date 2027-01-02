---
name: map
description: List the kinds of file a repository has, describe the work that happens there, or sort its files into kinds. Use for "what kinds of file do we have" and which kinds' skills are stale, edited or missing. Use for who does what in a repository, a folder or a prompt, what moves through it, who hands work to whom and which document types are missing. Use to map files into kinds, such as skills, runbooks or decision records, as a draft you correct, whose kinds and checks are written only after you say yes.
argument-hint: "[<repository, folder or prompt> | kinds [<repository>]]"
---

# Map

Three jobs. Asked what happens somewhere, who does what or which document types are missing, describe the work. Asked to type a repository's files, map them into kinds, from "Map a repository into kinds" on. Asked `kinds`, or which kinds a repository has, follow "List the kinds" and nothing else.

`scripts/run.py` is in this skill's folder.

# Describe the work

You write one file, `work-model.md`, that says how work moves through a source: a repository, a folder of code, or a prompt. Its format is the kind `library/kinds/work-model.md`, two folders above this skill's. Read that first.

1. Pick the source's folder. Save a prompt that came in the message as a file, word for word, in a folder of its own. The model goes in the source's folder unless the user names another place.
2. List every way work starts there: a person asks, a command runs, an event or a hook fires, a timer goes off, a file or a record changes. In a repository, read the instruction files, the commands and skills, the hooks, the scheduled and CI jobs, and the folders whose files carry a status. In code, start from what callers can call and what the code listens or waits for. In a prompt, take what it describes and what it asks for.
3. Follow each start to its end, and write a step each time something is done that someone else, or a later step, picks up. A function call inside a step is no step. Do not stop at the first way that works: follow failure, retry, refusal and approval too.
4. Fill the tables from what you read, and quote it. A document's `type` is a name from the repository's `.substrate/index.md` when it has one, and `none` otherwise.
5. Write under Gaps what the work needs and nothing states: who picks up a result, what happens on failure, where something is kept, which states a document goes through.
6. Go down your list from step 2 again, and read a prompt again sentence by sentence. Each start and each sentence is in the file now, or you add it, or you leave it out on purpose. Under the title, name what you left out and why. Leave out private details, and name each actor by its role, not by a person's name. Never say which actors are people, here or in the reply.
7. Run `python3 scripts/run.py check <file>` and fix each line it prints. Never bend a claim to fit a quote.
8. Run `python3 scripts/run.py report <file>`. It works out the hand-offs, the missing document types, the dead ends and the actors with no step. Look each dead end and each idle actor up in the source before you reply: add the step you missed, and leave one the source really has.

Reply with where the file is, what happens there in a few sentences, what you left out, and the parts of the report the user asked about, as it printed them. Add no hand-off, missing type or dead end of your own. End with the gaps that matter most. In a repository that has a `.substrate/` whose index does not list `work-model`, add that its checks refuse the file until `/substrate:setup` brings the kind.

# Map a repository into kinds

You map the repository's markdown files into kinds, show the owner a draft, apply their corrections, and write the kinds only after they say yes to a draft they saw. The owner should spend a few minutes and mostly correct. Propose, never quiz: every message carries a draft they can accept as it stands.

When the repository has no `.substrate/manifest.md`, follow `../setup/SKILL.md` first, and come back here once its plan is written. A request to map is no yes to that plan.

Run `scripts/run.py` from the repository root. Only its `confirm` step writes kinds. `propose` and `show` write two files and nothing else: `.substrate/proposals.json`, the draft, and `.substrate/proposals.md`, every file each row binds and every check that would fail.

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
| correct a state, a move or a link | the row's `fields` and `lifecycle`: copy both from that kind's part of `.substrate/proposals.md` and edit them |
| ignore a folder | add a glob such as `drafts/**` to `ignore` |

Use a short script for an edit to many rows. Fix every line `show` lists under "Fix these" before you send the draft.

## Write it

Only when the owner's latest message says yes to the draft you sent, or tells you to go ahead without review:

1. Run `python3 scripts/run.py confirm . --draft <id>`, with the id of that draft. It refuses any other id, so a draft the owner has not seen is never written.
2. Show its output. A `define` line names a kind it writes with define, and its answers file. A `bind` line binds a glob to a kind that exists. The last line says whether `check` reports what the draft showed.
3. Say what is next in two lines: which files fail and why, and that a kind changes by editing `.substrate/kinds/<name>/answers.json` and running the define skill's generator on it. When files that hold the right content fail, offer `/substrate:bring-in` on that kind: it adds what they lack and keeps every line they have.

# List the kinds

This job only reads. The root is what `git -C <repository> rev-parse --show-toplevel` prints for the repository the user names, or this one. Outside git it is the folder itself.

1. If `<root>/.substrate/manifest.md` does not exist, say in one line that Substrate is not set up there, and stop. If `<root>/.config/documents/types/` holds the document plugin's type definitions, first show a table with one row for each `<name>.md`: its `display` and `description` from `## Identity`, its location from `.config/documents/root.md`, Skill `missing`, Custom logic `yes` when `<name>.skill.md` sits beside it, and Status `disabled`. Say `/substrate:define <name>` turns one into a kind.
2. Run `python3 <this skill's folder>/scripts/run.py list-types --root <root>`. It exits 2 when the manifest does not load: show the reason and stop.
3. Show the table as it printed it, with its count line. Then explain in plain words only what needs a person:
	- **Skill.** `stale`: the kind or Substrate changed since the skill was written. `missing`: the kind lists triggers and has no skill. For either, offer `/substrate:setup`, which writes it. `edited`: a person changed it, and setup keeps it. `none`: the kind lists no triggers, so it needs no skill.
	- **Features.** `C` the kind hosts children, `F` a section may move to its own file, `H` another kind hosts it, `L` it has a lifecycle.
	- **Custom logic.** What its logic file, `.substrate/kinds/<name>/logic.md`, declares.
	- **Status.** `disabled`: the kind does not load. Run `python3 .substrate/substrate check` there and show the line it prints for the kind.
