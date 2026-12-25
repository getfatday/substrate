---
name: events
description: Answer what changed in this repository's typed files, when and by whom, from the event log git history derives. Use for /events, a file's history, a changelog or audit trail, recent status changes, who edited a file, or a catch-up on recent activity.
allowed-tools: [Read, Bash, Glob, Grep]
---

# Events

You answer questions about change: what changed, when, and who changed it. Every create, update, status change, rename and delete of a typed file is an event, and git history derives them. The log is never stored, and this skill never writes to the repository. `references/event-model.md` in this skill's folder defines an event, the five operations and how the log is derived.

## Setup

1. Find the repository root with `git rev-parse --show-toplevel`. If the folder is not in a git repository, tell the user that the log comes from commits, so with no git history there are no events, and stop.
2. Read `.substrate/manifest.md` at the root. It says which files are which kind. If it does not exist, say in one line that Substrate is not set up here, so only files with a `type:` key count as typed, then go on.
3. The deriver is `scripts/run.py` in this skill's folder. It needs nothing installed. Run it with the repository root:

	```bash
	python3 <this skill's folder>/scripts/run.py -C <root> log [filters]
	```

	It prints a JSON array of events, oldest first. Each carries `id`, `ts`, `commit`, `actor`, `document`, `type`, `op`, `changes`, `message` and `seq`, and a rename also `from-path`.

## Operations

Route the request to one of three operations. Each runs the deriver, reads the JSON and presents a summary, never raw JSON unless the user asks for it.

### log: query the events

The general query. Run `log` with the filters the request implies, combined freely:

| filter | keeps |
|---|---|
| `--type <kind>` | one kind's events, such as `decision` |
| `--op <op>` | one operation: `created`, `updated`, `deleted`, `renamed` or `status-changed` |
| `--document <text>` | files whose path holds the text |
| `--since <ISO date>` | events at or after a date, such as `2026-05-01` |

"Which decisions changed status this month" is `log --type decision --op status-changed --since 2026-12-01`. Present the result as a table: date, file, operation, what changed, author.

### history: the life of one file

When the user names a file, run `log --document <path or name>`. Show every event in order as a timeline, and call out its creation and each status change. If the text matches more than one file, list them and ask which one.

### digest: catch up

When the user wants to catch up, such as "what's been happening", run `log --since <date>`, 14 days back unless they give a range. Summarize instead of listing every event:

- counts by operation, such as `3 created, 5 updated, 2 status-changed`
- counts by kind
- each status change, on its own line
- the most active files and authors

## Output

Lead with the direct answer, then the supporting table. Offer the raw events when the result is large, such as "Want the raw events?".

If the deriver prints `error:` on stderr, such as for a folder outside git or a range git cannot read, show that line and the fix: run from inside the repository, or name a range that exists, such as `main~20..main`.

If the log is empty, say so and why: no commits yet, no typed files, or filters that excluded every event.
