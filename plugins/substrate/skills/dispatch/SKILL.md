---
name: dispatch
description: Route an event to the kinds that subscribe to it, list the event subscriptions in this repository, or replay a dispatch trace. Use for /dispatch, to dispatch or fan out an event, to list or audit subscriptions, to replay a trace, or for event routing after a typed file is created, updated, linked or moved through its lifecycle.
argument-hint: "<emit|subscriptions|replay|derived> [--event <name>] [--payload <json>] [--depth N] [--trace <file>] [--portfolio <root>]"
allowed-tools: [Read, Bash, Glob, Grep]
---

# Dispatch

You route an event to the kinds that subscribe to it. Dispatch is mechanism only: it never decides that an event happened. A person, a command or a hook emits one, and dispatch finds the subscriptions, checks each condition, keeps to the caps, runs or defers each handler and writes one trace line. `references/event-schema.md` in this skill's folder lists the five events, their payloads, the condition grammar, the caps and the trace.

## Setup

1. Find the host's root: the nearest folder at or above the working one that holds `.substrate/manifest.md`. If there is none, tell the user that Substrate is not set up here, and stop. If the repository holds the document plugin's `.config/documents/types/`, add that `/substrate:define <type>` carries each type over as a kind, its subscriptions included.
2. The dispatcher is `scripts/dispatch.py` in this skill's folder. It needs nothing installed. Always pass the root you found as `--portfolio`, so the run never depends on the folder the shell is in:

	```bash
	python3 <this skill's folder>/scripts/dispatch.py <operation> ... --portfolio <root>
	```

## Operations

Route the request to one operation. `/dispatch emit ...`, `/dispatch subscriptions` and `/dispatch replay ...` name theirs. A plain request names it in words: "list the subscriptions" is `subscriptions`.

### emit: dispatch one event

Run `emit --event <name> --payload '<json>' --portfolio <root>`, adding `--depth N` when the user gives one. The event is one of `document-created`, `document-updated`, `link-created`, `entity-mentioned` and `lifecycle-changed`, and the payload a JSON object with that event's fields.

It prints one JSON object: `event`, `payload`, `depth`, `caps`, `selected`, `skipped` and `handlers`. Present it as a table of handlers: kind, handler, status. Then say which subscriptions a condition skipped, and which cap was hit, if `caps.hit` names one.

Each handler's `status` says what happened:

- `invoked`: its script ran, and `exit` is its exit code. Show any output it printed. A non-zero exit does not stop the others.
- `deferred`: the kind has no script for it. You run it: follow the kind's operation of that name, from `.claude/skills/<kind>/SKILL.md` or the logic file the reason names, with the payload as its input. Create at most `stubs-left` new files across the deferred handlers, and stop once you reach it.
- `capped`: the handlers before it created `max-stubs` new files, so it did not run.
- `timeout` or `error`: its script ran past 30 seconds or could not start. Show the message.

A handler that emits another event passes its own depth plus one as `--depth`. A script reads it from `SUBSTRATE_DISPATCH_DEPTH`. Past `max-depth` dispatch runs no handler and records the hit, which is what ends a cascade.

### subscriptions: the subscription map

Run `subscriptions --portfolio <root>`. It prints a count line and a table of kind, event, handler and condition, sorted by event, kind and handler. Show the table and say which kinds listen to which events. With none declared it prints `(no subscriptions declared)`: say that a kind subscribes in the `## Subscriptions` table of its logic file, `.substrate/kinds/<name>/logic.md`.

### replay: fire a trace again

Run `replay --trace <file> --portfolio <root>`. It emits each traced event again at depth 0, in order, under a `--- replay line N: <event> ---` header, and appends new lines to the trace. The live trace is `.cache/substrate-dispatch.log`. Replaying it warns, since each replayed event appends to it: copy it first when the user wants a stable source.

### derived: dispatch what git history derived

Run `derived [<range>] --portfolio <root>` to emit, oldest first, the event each change in the range is: a created file is `document-created`, an update `document-updated`, and a status change `lifecycle-changed`. Renames and deletions have no event. The changes come from the events skill's deriver, so the same history gives the same dispatches.

## Errors

The dispatcher prints `ERROR: ...` on stderr and exits 2, and writes no trace line, when the event is unknown, the payload is not a JSON object or lacks a field, the root does not exist, or a subscription row in a logic file does not read. Show the line and the fix: name a known event, add the missing field, or fix the logic file at the line it names, then run `check`. A `WARN:` line does not stop the dispatch: a kind that fails to load for another reason is skipped and its file named, a file whose frontmatter a condition cannot read is named and read as having no fields, and a cap in the manifest that is not a whole number keeps its default. Pass each warning on to the user.
