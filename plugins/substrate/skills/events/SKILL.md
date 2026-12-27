---
name: events
description: Answer what changed in this repository's typed files, when and by whom, from git history, or route an event to the kinds that subscribe to it. Use for /events, a file's history, a changelog or audit trail, recent status changes, who edited a file, or a catch-up on recent activity, and to emit or dispatch an event, list the event subscriptions, or replay a dispatch trace.
argument-hint: "[log|history|digest|emit|subscriptions|replay|derived] [filters or flags]"
allowed-tools: [Read, Bash, Glob, Grep]
---

# Events

Every create, update, status change, rename and delete of a typed file is an event. Git history derives them, and a kind may subscribe to them. You do one of two jobs: answer what changed, or route an event to its subscribers. A request that names no operation picks one by its words: "what's been happening" is `digest`, "list the subscriptions" is `subscriptions`.

Both scripts are in this skill's folder and need nothing installed.

## What changed: log, history, digest

This job never writes to the repository. `references/event-model.md` defines an event and how the log is derived.

1. Find the root with `git rev-parse --show-toplevel`. Outside a git repository, say that the log comes from commits, so there are no events, and stop. If the root has no `.substrate/manifest.md`, say in one line that Substrate is not set up here, so only files with a `type:` key count as typed, then go on.
2. Run the deriver with the filters the request implies:

	```bash
	python3 <this skill's folder>/scripts/run.py -C <root> log [filters]
	```

	| filter | keeps |
	|---|---|
	| `--type <kind>` | one kind's events, such as `decision` |
	| `--op <op>` | `created`, `updated`, `deleted`, `renamed` or `status-changed` |
	| `--document <text>` | files whose path holds the text |
	| `--since <ISO date>` | events at or after a date, such as `2026-05-01` |

	It prints a JSON array, oldest first. Each event carries `id`, `ts`, `commit`, `actor`, `document`, `type`, `op`, `changes`, `message` and `seq`, and a rename also `from-path`.
3. Lead with the direct answer, then show:
	- **log**: a table of date, file, operation, what changed and author.
	- **history**, one file's life: its events from `--document` as a timeline, with its creation and each status change called out. If the text matches more than one file, list them and ask which one.
	- **digest**, a catch-up over 14 days unless they give a range: counts by operation and by kind, each status change on its own line, and the most active files and authors.

Offer the raw JSON when the result is large, and show it only when asked. If the log is empty, say why: no commits yet, no typed files, or filters that excluded every event. If the deriver prints `error:`, show the line and the fix, such as a range that exists: `main~20..main`.

## Who reacts: emit, subscriptions, replay, derived

Dispatch never decides that an event happened: a person, a command or a hook emits one. `references/event-schema.md` lists the five events, their payloads, the condition grammar, the caps and the trace.

Find the root, the nearest folder at or above the working one that holds `.substrate/manifest.md`, and always pass it as `--portfolio`. If there is none, say that Substrate is not set up here, and stop. If the repository holds the document plugin's `.config/documents/types/`, add that `/substrate:define <type>` carries each type over as a kind, its subscriptions included.

```bash
python3 <this skill's folder>/scripts/dispatch.py <operation> ... --portfolio <root>
```

- `emit --event <name> --payload '<json>' [--depth N]` sends one event: `document-created`, `document-updated`, `link-created`, `entity-mentioned` or `lifecycle-changed`. Show its handlers as a table of kind, handler and status, then say which subscriptions a condition skipped, and which cap was hit if `caps.hit` names one.
- `subscriptions` prints who listens to what. Show the table, and say which kinds listen to which events. With none declared, say that a kind subscribes in the `## Subscriptions` table of `.substrate/kinds/<name>/logic.md`.
- `replay --trace <file>` sends a trace's events again, in order, and appends to the live trace, `.cache/substrate-dispatch.log`. To replay the live trace from a stable source, copy it first.
- `derived [<range>]` sends the created, updated and status-changed events of a stretch of git history, oldest first.

What each handler's `status` asks of you:

- `invoked`: its script ran. Show what it printed and its `exit` code. A non-zero exit does not stop the others.
- `deferred`: the kind has no script for it, so you run it. Follow the kind's operation of that name, from `.claude/skills/<kind>/SKILL.md` or the logic file the reason names, with the payload as its input. Create at most `stubs-left` new files across the deferred handlers, then stop.
- `capped`: the handlers before it created `max-stubs` new files, so it did not run.
- `timeout` or `error`: it ran past 30 seconds or could not start. Show the message.

A handler that emits another event passes its own depth plus one as `--depth`; a script reads it from `SUBSTRATE_DISPATCH_DEPTH`. Past `max-depth` no handler runs, which ends a cascade.

`ERROR:` with exit 2 means nothing was sent or traced. Show the line and the fix: name a known event, add the missing field, or fix the logic file at the line it names, then run `check`. `WARN:` does not stop the dispatch: pass each one on to the user.
