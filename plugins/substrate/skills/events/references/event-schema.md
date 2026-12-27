# Event schema

The events dispatch routes, how a kind subscribes to one, the conditions a subscription may hold, the caps on one dispatch and the trace it writes. The dispatcher is `scripts/substrate/dispatch.py`, run through `scripts/dispatch.py` in this skill's folder.

Dispatch never emits these events itself. A command, a hook or a person emits one with `emit`. `derived` emits the events git history derives (`skills/events/references/event-model.md`): a creation is `document-created`, an update `document-updated` and a status change `lifecycle-changed`.

## Events

| event | payload | when |
|---|---|---|
| `document-created` | `path`, `type` | a typed file is created |
| `document-updated` | `path`, `type`, `changed-fields` | a typed file's fields or sections change |
| `link-created` | `from`, `to`, `field` | a link field gains a link |
| `entity-mentioned` | `entity-path`, `in-doc-path` | a file's body names an entity |
| `lifecycle-changed` | `path`, `type`, `from-status`, `to-status` | a file moves through its lifecycle |

A payload is a JSON object. `path`, `from`, `to`, `entity-path` and `in-doc-path` are paths from the host's root, `type` is the file's kind, `changed-fields` lists the fields and sections that changed, `field` is the link field, and `from-status` and `to-status` are lifecycle states. Field names are case-sensitive.

- A payload field the table does not list passes through to every handler unchanged.
- A payload that lacks a field its event needs is refused before any handler runs, with every missing field named, and no trace line is written.
- Only these five events exist. Any other name is refused with the list of known events, and no trace line is written.

## Subscriptions

A kind subscribes in its logic file, `.substrate/kinds/<name>/logic.md`, under `## Subscriptions`:

| event | handler | condition |
|---|---|---|
| lifecycle-changed | publish | to-status == reviewed |
| link-created | back-reference | always |

- **event** is one of the five above.
- **handler** names one of the kind's operations, in kebab case: create, edit or transition, or one the logic file declares with `## Operation: <name>`. A handler that names no operation yet is deferred with a reason that says where to declare it.
- **condition** says when the handler runs. An empty or missing cell is `always`.

`check` reads every logic file and fails one with an unknown event or a condition outside the grammar, naming the file and line. Dispatch refuses to run while a subscription row does not read, naming its file and line, so a broken subscription never drops out in silence. A kind that fails to load for any other reason is skipped with a warning that names its file, and the event goes to the other kinds.

A handler runs one of two ways. If `.claude/skills/<kind>/handlers/<handler>`, with no extension, `.sh` or `.py`, is an executable script, dispatch runs it from the root with the payload as JSON on stdin and passes its output through; `SUBSTRATE_PORTFOLIO`, `SUBSTRATE_DISPATCH_DEPTH` (its depth plus one) and `SUBSTRATE_STUBS_LEFT` are set. Otherwise the handler is `deferred`, and the agent that called dispatch runs the kind's operation of that name.

## Conditions

```text
condition  := "always"
            | field ("==" | "!=") literal
            | field "in" "{" literal ("," literal)* "}"
literal    := "quoted text" | bare-word
field      := a payload field, or a frontmatter key of the file the payload's `path` names
```

Examples: `always`, `from-status == "draft"`, `source-type in {web, slack, pdf}`, `type != "entity"`, `field == links-to`, `type in {memo, note}`.

A bare word is text, so `status == accepted` and `status == "accepted"` mean the same. Values compare as text, and a bool as `true` or `false`. A field the payload lacks is read from the frontmatter of the file at `path`, with Substrate's strict YAML reader. A file that reader cannot read has no fields, and dispatch warns with its path. A field neither holds makes `==` and `in` false and `!=` true. A condition is one expression: there is no `and`, `or`, `not` or parenthesis, and anything else fails `check` and dispatch alike.

## Caps

The manifest's frontmatter may set three caps, each a whole number:

| key | default | limits |
|---|---|---|
| `max-fanout` | 12 | the handlers one dispatch selects. The tail past it is dropped, and `caps.hit` is `max-fanout` |
| `max-depth` | 1 | how deep a cascade goes. A dispatch at a depth past it runs no handler, and `caps.hit` is `max-depth` |
| `max-stubs` | 5 | the new files one dispatch's handlers create. Once its handler scripts have created that many, every later handler is `capped`, and `caps.hit` is `max-stubs` |

A cap that is not a whole number fails `check`, and dispatch warns and keeps its default. Dispatch counts the new markdown files a script creates outside `.git/`, `.cache/`, `.claude/` and `.substrate/`. It cannot see the files a deferred handler's agent creates, so it gives each deferred handler `stubs-left`, the files the cap still allows.

## Output

`emit` prints one JSON object with sorted keys: `event`, `payload`, `depth`, `caps` (the three caps, `depth`, `stubs` created, and `hit` when one was hit), `selected` (kind, handler, condition), `skipped` (each with the reason `condition-false`) and `handlers`. Each handler has a `status`: `invoked` with its `exit`, `deferred` with a `reason` and `stubs-left`, `capped`, `timeout` past 30 seconds, or `error` with the message.

## Trace

Each dispatch appends one JSON line to `.cache/substrate-dispatch.log` at the root, with sorted keys: `ts` (UTC, to the second), `event`, `payload`, `handlers` and `caps`. The folder is created on first write. Keep `.cache/` out of git. A dispatch refused before routing, for an unknown event or a missing field, writes no line.

`replay --trace <file>` re-fires the events of a trace in order, each at depth 0, under a `--- replay line N: <event> ---` header, and appends their new trace lines. It reads the whole file first, so replaying the live trace re-fires only the lines it held, and it warns that the trace is live. A line that is not JSON stops the replay with its line number. A line with no event is skipped.
