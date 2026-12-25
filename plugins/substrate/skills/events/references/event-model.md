# Event model

Git history is the repository's write-ahead log. A commit is a transaction: all of its files land, or none do. An event is one typed file's change within one commit, recovered by diffing that commit against its first parent. Events are never written or stored. The log is a derived view, a pure function of the commit graph, so any clone derives the same events.

The deriver is `scripts/substrate/events.py` in the plugin. The skill runs it through `scripts/run.py` in its own folder.

## Typed files

A typed file is a markdown file, or a tsv file of a kind whose `format` is `tsv`, that binds to a kind, as the manifest at that commit binds it. A collection glob binds it first, then, for a markdown file, its discriminator key, `type` unless the manifest names another. A commit with no `.substrate/manifest.md` binds by `type` alone. A file is typed for a change when it binds before the change, as the parent's manifest reads it, or after, as the commit's manifest reads it.

These are never documents: files under `.substrate/`, `.claude/` or `.config/`, files the manifest's ignore list drops, and the operation files `define` writes beside each kind.

## The event schema

Each event is a JSON object:

```json
{
  "id": "a1b2c3d4e5f6...:decisions/0004-cache.md:0",
  "ts": "2026-05-22T14:03:11Z",
  "commit": "a1b2c3d4e5f6...",
  "actor": "Ana Diaz <ana@example.com>",
  "document": "decisions/0004-cache.md",
  "type": "decision",
  "op": "status-changed",
  "changes": [{"field": "status", "from": "proposed", "to": "accepted"}],
  "message": "decision: accept the cache",
  "seq": 0
}
```

| Field | Meaning |
|---|---|
| `id` | `{commit}:{document}:{seq}`, content-addressed and globally unique |
| `ts` | the commit's author date, ISO-8601 in UTC |
| `commit` | the full SHA of the commit the event comes from |
| `actor` | the commit's author, `Name <email>` |
| `document` | the file's path from the repository root |
| `type` | the kind the file binds to, after the change or else before it |
| `op` | the operation, one of the five below |
| `changes` | the field and section deltas |
| `message` | the commit's subject line |
| `seq` | the event's index within its commit |
| `from-path` | the old path, on a `renamed` event only |

### Changes

A field delta records a frontmatter key whose value changed: `{"field": "owner", "from": "ana", "to": "raj"}`. A new key has `"from": null`, and a removed one `"to": null`. A value is the text as written, or a list of texts for `[a, b]` and `- item` lines.

A section delta records a `##` section: `{"section": "Context", "change": "modified"}`, where `change` is `added`, `removed` or `modified`. A heading inside a fenced code block is not a section.

Field deltas come first, sorted by key, then section deltas, sorted by heading. `changes` is empty only for `created` and `deleted` events, where the operation is the whole story.

## Operations

Exactly one operation applies to each event.

| `op` | When |
|---|---|
| `created` | the file did not exist in the first parent |
| `deleted` | the file existed in the first parent and not in the commit |
| `renamed` | git detected a move. `document` is the new path and `from-path` the old one |
| `status-changed` | the kind's status field changed value: `status`, unless the kind definition's `status-field` names another, its own or one it inherits through `extends` |
| `updated` | any other change to fields or sections |

`status-changed` takes precedence over `updated`. When a commit changes the status field and other fields, the event is `status-changed` and `changes` keeps every delta. A lifecycle move is then one filter away.

## Derivation

1. Walk the history first-parent, oldest first: `git log --first-parent --reverse -- '*.md' '*.tsv'`. The first-parent walk gives one canonical order however the branches merged.
2. Diff each commit against its first parent with rename detection, markdown and tsv files only. A tsv file has no frontmatter or sections, so its update lists no field or section change. A root commit, and a commit whose parent lies past a shallow clone's boundary, diffs against the empty tree, so each of its files reads as created.
3. Keep each changed file that is typed and not under `.substrate/`, `.claude/` or `.config/`. Read it before and after from the two trees, diff its frontmatter and its sections, and classify the operation.
4. Assign `seq`: sort the commit's events by path in UTF-8 byte order, and `seq` is each one's zero-based index in that list. It depends on the commit alone, never on the clock, the filesystem or the walk.
5. Compute `id` as `{commit}:{document}:{seq}`.

History holds files that no check ever passed. The deriver reads them leniently and never refuses one: a frontmatter block that never closes reads as no frontmatter, bytes that are not UTF-8 are replaced, and a leading BOM and CRLF line endings read as plain text.

## Determinism

The deriver holds four properties.

1. **Reproducible.** Deriving the same range twice prints byte-identical JSON, with sorted keys.
2. **Clone-independent.** Two clones of the same history derive byte-identical events. No local state leaks into an event: no local time zone, user, absolute path or filesystem order.
3. **Content-addressed ids.** The commit, the path and `seq` fix an `id`, and history fixes all three. The same change has the same `id` everywhere, with no coordination.
4. **Append-only under fast-forward.** New commits append events and never change an event derived from an earlier commit, because each commit's events read only that commit, its first parent and the manifest each of them holds.

## What is not an event

- An uncommitted edit. A change becomes an event once it is committed.
- A change to an untyped file, or to a file under `.substrate/`, `.claude/` or `.config/`.
- A merge's second-parent commits. The first-parent walk never visits them, and their net effect shows in the merge commit's diff against its first parent.
- A change to the manifest or a kind definition alone. It changes how later commits bind their files, not the files.

Reacting to events, through subscriptions, conditions or handlers, is out of scope here. The events are stable, identified values, so a dispatcher can consume this log without changing how it is derived.

## Commands

```text
python3 scripts/run.py [-C REPO] derive [RANGE]
python3 scripts/run.py [-C REPO] log [RANGE] [--type KIND] [--op OP] [--document TEXT] [--since ISO]
python3 scripts/run.py --version
```

`derive` prints every event. `log` keeps the events every filter matches: `--type` names a kind, `--op` one of the five operations, `--document` text the path must hold, and `--since` a date or time, read as UTC when it has no offset. `RANGE` is a git revision range such as `main~20..main`. With none, the walk covers all of `HEAD`. An empty repository prints `[]`. Outside a git repository, or for a range git cannot read, the deriver prints `error: ...` on stderr and exits 1.
