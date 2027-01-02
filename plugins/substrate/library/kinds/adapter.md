---
name: adapter
description: How Substrate reaches one system. For a harness, where agents live, it holds what the harness can do and its name for each library name. For any other, such as a ticket tracker, it names the program for each thing Substrate may ask.
why: "Each system has words and limits of its own, so they stand in one file that a program reads and checks, and nothing else has to know them."
rules: [field-required, field-type, field-unknown, adapter-abilities, adapter-name-taken, capability-unhandled, name-unmatched]
triggers: [connect a system, ticket system, issue tracker]
---

# Adapter

An adapter is a markdown file that says how Substrate reaches one system. What it holds depends on the system.

- Any system that holds things, such as the tickets of a tracker, has `## Abilities`: which program to run to list them, to get one and to hear what changed.
- A harness, such as Claude Code, is the system where agents live. It has `## Capabilities`, from which the workflow library is written in its words. Where a program can start its agents, tell them more or stop them, it has `## Abilities` for that too.

## A system that holds things

1. Write the typed file, `.substrate/adapters/<name>.md`, and put its programs in the folder beside it, `.substrate/adapters/<name>/`. The name says which system, such as `tickets`.
2. Save what the system says in the folders under "Saved answers".
3. Name it in the manifest, with a row at the top of `## Collections`: `| .substrate/adapters/<name>.md | adapter |`. An adapter with no row of its own never runs.
4. Run `python3 .substrate/substrate try <name>` until nothing fails, and commit what it writes with the adapter.

`check` starts none of its programs. It refuses an adapter whose files are not the ones in the last run that passed. Those are the typed file and what is in its folder, so keep all its code there. When code it takes from elsewhere changes, `check` asks for no new run. Substrate's job on GitHub, where the repository has it, runs `try` at each push.

- `name` is the file's name, and its folder's.
- `contract: 1` is the form of question and answer below.
- `keys`, optional, lists the environment variables its programs may read, such as `[TICKETS_TOKEN]`. Write their names here and never a key. Nothing is asked until each is set, but for a name that ends in `?`, as in `TICKETS_TOKEN?`, which a program gets where it is set and does without where it is not. A program sees these, `PATH`, `HOME`, the language settings and the usual proxy and certificate settings, and no other variable.
- `wait`, optional, is the seconds a program has. Left out, it is 30.
- `links`, optional, says which links lead to its things: a regular expression for the whole link, with one pair of brackets around the thing's id, such as `'https://tickets\.example/(T-\d+)'`. It is the only thing that says so. See "Links and waiting".
- `## Abilities` has one row per ability: `ability` (`list`, `get` or `changes`, and for agents `start`, `send` or `stop`), `of`, the types of things it is about with commas between them, `runs`, the command, and `note`, optional. The command runs from the adapter's folder, and no shell reads it. Give no row to an ability the system does not have. Where somebody will look for it, give it a row with an empty `runs`, and say in `note` why it cannot and what a person can do in its place.

### What a program is asked and what it prints

A program starts once for a question, which is one line of JSON on its standard input:

```
{"contract": 1, "ability": "list", "types": ["ticket"]}
{"contract": 1, "ability": "get", "ids": ["T-1", "T-2"]}
{"contract": 1, "ability": "changes", "since": "<a bookmark>"}
```

It prints one line of JSON for each thing it found, or for each change, and then one last line that says what the answer is:

```
{"id": "T-1", "type": "ticket", "state": "open", "version": "7", "changed": "2027-01-02T03:04:05Z", "link": "https://tickets.example/T-1", "text": "The door sticks."}
{"id": "T-1@7", "type": "edited", "subject": "T-1", "time": "2027-01-02T03:04:05Z"}
{"said": "all", "next": "<the bookmark to go on from>"}
```

- A thing needs `id` and `type`. Its `version` is another one each time it changes. What a type here has a field for goes into `fields`, as in `"fields": {"assignee": "Ada"}`. What else the system says goes into `extra`.
- When one of several ids has an answer of its own, print `{"id": "T-9", "said": "not there"}` for it, or `{"id": "T-9", "said": "not known", "why": "..."}`. So one that nobody may look at hides nothing about the others.
- A change needs `id`, `type` and `subject`, the id of the thing. Its `type` is `new`, `edited`, `gone`, or the system's own word for an edit. Its `id` holds the thing's id and version, so a change told twice is known as one. Where the system keeps no word of what is gone, end `changes` with `some`, and say so in `why`.
- `said` is one of these. All but the first two need a reason in `why`, for a person to act on.

| said | means |
|---|---|
| `all` | This is all there is. With no line before it, nothing is there |
| `not there` | For `get`: the system looked, and has none of them |
| `some` | A part of it came. `why` says what is missing |
| `not known` | The system did not answer, or not in a form the program knows. `"again": true` when it may later |
| `cannot` | The system has no way to tell |

Never print an empty `all` when the system did not answer. Whoever asked would take it that nothing is there.

### Saved answers

In a try, `SUBSTRATE_SAVED` names a folder, each key holds a made-up value, one that ends in `?` is not set, and the program reads in the folder what it would ask the system for. So save what the system itself said, cut short and with nothing private in it. Look for the variable first, since nothing keeps a program from the network in a try: one that does not look asks the real system. The folder `saved/` beside the programs has one folder for each moment:

| moment | What the system said |
|---|---|
| `before` | With three things in it or more |
| `after` | Later: one of them has another text or state, one is gone, one is as it was, and one is new |
| `empty` | When nothing matches |
| `part` | When only a part of the answer came, such as the first of two pages |

`## Saved` has one row for each thing in each moment: `moment`, `id`, `of`, its type, `text`, what it says, with any spacing, `state`, optional, and `note`, for you. Write these from the system and not from the program, since they are what its answers are held to. A moment that never happens gets no folder and a row with no `id`, whose `note` says why. Substrate makes a last moment itself, with nothing in the folder, for a system that does not answer.

### Links and waiting

An adapter with `links` and `get` lets a plan wait for a thing: a step's `Depends on:` line holds the link. `python3 .substrate/substrate hear` asks each such adapter once about every thing the files link to, and keeps what it said in `.substrate/heard/<name>.json`, which git ignores. Every other command reads that.

`## States` has one row for each state that ends a wait: `of`, the type, `state`, the word the program prints, and `means`:

| means | What a step that waits does |
|---|---|
| `done` | It may start |
| `given up` | It waits on, and the plan says that somebody has to look. A pull request closed with no merge is one |

A state in which a thing is still going gets no row. Each state here is the `state` of a thing in `## Saved`, so that a try shows that the program says that word. Print the link where a person opens the thing as its `link`, since a try checks that `links` reads the id back from it.

### A type whose things are in the system

A row of `## Collections` may name a system and what it calls a thing, in place of a folder: `| tickets:ticket | ticket |`. Each ticket is then a thing of the type `ticket`, with the states, links, rules, hooks and subscriptions of that type. The adapter keeps its own row, and its `list` or `get` is of `ticket`.

- The thing's status is the `state` the program prints, so the type's values are those words. Each other field of the type comes from `fields`, by the same name.
- A link field whose `target` is the type takes a ticket's id or its link. A ticket names another by its id, as in `"fields": {"blocked-by": ["T-2"]}`.
- `hear` lists the tickets and says what changed since it last did, for a system that cannot say so itself too. It asks by id about each ticket that a file links to and the list leaves out. So for a system with thousands, list what people work on.
- `check` knows only what `hear` last heard. A file that names a ticket nobody has asked about passes, and `check` says so in one line. Run `hear` first when a file or a ticket is new.
- A ticket that breaks its type fails no check, because whoever commits did not write it. `hear`, `changed` and `parts ticket` show it.

### Events

`hear --event FILE` says what an event would set off. It asks nobody and writes nothing down, so an event may be made up:

```
{"source": "tickets", "type": "edited", "subject": "T-1", "data": {"state": "closed", "before": {"state": "open"}}}
```

`source` is the adapter. `type` is `new`, `edited` or `gone`. `data` holds what the thing is now, in the names a program prints. What the event leaves out, `before` too, is as it was last heard. `hear --json` prints each change as an event in this form.

For a real event, add `--live`. Then `hear` asks the system about that one thing and writes down its answer. Nothing of Substrate's waits for events. Where a system sends them, let what receives them, such as a workflow, run `hear --event - --live`. It has to keep `.substrate/heard/` from one run to the next, because a change is what differs from that.

## A harness

The workflow library is written in Cursor's names, and its own Claude Code doc, `claude-code.md` among the library's harness docs, maps them in prose tables and asks a session to read it first. A harness's adapter holds the same answers as typed tables, so a renderer can apply them where the library names them and a rule can check them. A session that reads the render needs no harness doc.

- `harness` is the name a skip line gives, such as `Claude Code`.
- `skills`, optional, is the folder where the harness reads a project's skills, from the project's root: `.claude/skills` for Claude Code, `.cursor/skills` for Cursor and `.agents/skills` for Codex. A host renders each kind's skill there for each adapter its manifest targets (`scripts/substrate/kindskill.py`), and an adapter without it cannot be a host's target.
- `verbatim`, optional, lists globs of library paths the render copies as written, such as the library's harness docs, whose tables map names themselves.
- `## Capabilities` has one row per capability: `capability`, `has` (`yes` or `no`) and `skip`, the reason a skip line gives when the capability is absent. A row may add columns, such as the evidence for its answer.
- `## Names` has one row per library text: `library`, the exact text in the library, a name or a whole sentence, and `harness`, the text the harness reads in its place. An empty `harness` removes the text. A row may add `in`, the path in the library of the one file it applies to, where it wins over a row for the same text without one. A row may add `tier`, the one copy of the render it applies to: `plugin`, the copy a plugin ships, or `materialized`, the copy a host holds. There it wins over a row for the same text without one, so each copy can name what registers it, such as an agent a plugin scopes to its own name and one a host registers by its own. A cell holds the exact text, so a name that includes its backticks is written in a double fence, as ``` `` `Task` `` ```. A row may add other columns, such as its evidence.

### Its agents

`python3 .substrate/substrate agent` starts an agent, sends it a prompt, stops it and says how it is. It knows no harness by name, so a harness of your own needs only these programs, whose type in `of` is `agent`. Write them, save answers and name the adapter as "A system that holds things" says.

An agent is a thing, so `list` and `get` say how it is. Its `state` is `working`, `blocked`, which waits for a person, `done`, which waits for its next prompt, `stopped` or `failed`. Its `extra` holds the name it was started with, as in `"extra": {"as": "agent-1a2b3c4d"}`, because one whose start gave no answer is looked for by that.

`session`, optional, names the environment variable that tells a command in which session of the harness it was typed, as in `session: CREW_SESSION`. Each agent's `extra` then holds the value that the variable has in it, as in `"session": "7c5-01"`. So an agent that one of these starts is known as its own, and `agent stop` takes it along. Without `session`, a stop reaches what such an agent started only through the plan that `start --for` names.

The other three act. Each starts once, with one line:

```
{"contract": 1, "ability": "start", "as": "agent-1a2b3c4d", "at": "/home/ada/shop", "text": "Mend the lamp.", "file": "/home/ada/shop/.substrate/agents/agent-1a2b3c4d-x1.txt"}
{"contract": 1, "ability": "send", "id": "7c5", "at": "/home/ada/shop", "text": "Then the door.", "file": "/home/ada/shop/.substrate/agents/agent-1a2b3c4d-x2.txt"}
{"contract": 1, "ability": "stop", "id": "7c5", "at": "/home/ada/shop"}
```

`at` is the folder the agent works in, and `file` holds the same text. Give the harness the text on its standard input, or the path of the file. Never put the text on a command line, where every user of the machine can read it. Ask for no permission that an agent started there by hand would not have.

Print the agent as `get` does, with `folder` in its `extra` when the harness put its work in another folder than `at`. Then print a receipt:

```
{"id": "7c5", "type": "agent", "state": "working", "version": "4"}
{"said": "queued", "why": "It reads it when its turn ends"}
```

| said | means |
|---|---|
| `delivered` | The agent has it, or has stopped. Ask the harness how the agent is before you say so, since a command can end well and do nothing |
| `queued` | The harness took it, and does not say that the agent has it |
| `refused` | Nothing came of it for sure, such as for an agent that is not there |
| `cannot` | No program can do this. `do` says who can, such as an agent in the harness with a tool for it |
| `not known` | It may have arrived. This also stands for a program that fails or takes too long |

All but `delivered` need a reason in `why`. Never act a second time in one run, since an agent that is told twice may act twice.

In `## Saved`, the columns `send` and `stop` hold what the receipt for an agent says in that moment, for one agent at least. A start in `before` makes the agent that is new in `after`. A try acts on the saved answers alone, and `--live` starts, tells and stops nobody.

### In the manifest

A manifest names the harnesses its playbooks must run under in `targets`, a list of paths beside the manifest, as the Kinds table names kind files. A host's manifest names the same way each harness, beside Claude Code, whose folder gets a copy of each kind's skill. Claude Code's folder always gets one, so a host whose manifest names no target renders `.claude/skills/` alone. A host that targets Codex also gets the workflow library rendered for it, and a router beside those skills.

## Capabilities

A step needs a capability when its head matches the capability's pattern. The head is the bold text the step opens with, or else the first sentence of its first line. The head says what the step does, and the rest says how. "Delegate implementation to a subagent" inside a planning step is a how-detail, so the step still runs without subagents.

Measured on the 22 playbooks of workflow library 0.15.51, heads need subagents in 4 steps, multi-agent-workflows in 2 and scheduled-tasks in 1. The other patterns match no head there. The renderer reads the patterns from `scripts/substrate/harness.py`, and a contract test fails when this table differs from it.

| capability | a step needs it when its head matches | what it covers |
|---|---|---|
| subagents | `\b(?:[Dd]elegat\w*\|[Ss]pawn\w*\|subagents?)\b` | Start a delegate agent with its own context, and read its result. |
| worktree-isolation | `\bcloud agents?\b\|\b(?:own\|isolated\|separate) worktrees?\b\|\bacross worktrees\b` | Give a delegate its own checkout, so parallel writers never share files. |
| multi-agent-workflows | `\b[Ss]warm\b\|\bN parallel\b\|\*\*(?:swarm\|arena)\*\*` | Fan one task out to many agents and gather their results, as the swarm and arena skills do. |
| hooks | `\bhooks?\b` | Run a command at a harness event, such as before a tool call, and let it block the call. |
| model-selection | `\b(?:[Pp]ick\|[Cc]hoose\|[Ss]et) (?:the \|each \|a )?(?:\w+ )?model\b` | Choose the model and the reasoning effort of each agent. |
| scheduled-tasks | `/loop\b\|\bcron\b\|\bscheduled tasks?\b\|\bon a schedule\b` | Run a prompt again on an interval or at a time, such as a polling loop. |
| automations | `\broutines?\b\|\bupdate_state\b\|\bSendToUser\b\|\bAutomations\b` | Cursor Automations: routines that wake an agent on a schedule or a webhook. |
| review-bot | `\b(?:[Ss]tart\|[Ww]ait for\|[Cc]onfigure)\w* Bugbot\b` | A bot that reviews each pull request and is started, awaited or configured by the agent, such as Bugbot. |

## Render rules

The same rules hold for every harness.

1. A step is a top-level list item of the playbook's body. It runs to the next item or the next unindented line, so its indented lines belong to it. The lead, the closing paragraphs and the reply spec are never steps.
2. A step that needs a capability the adapter lacks becomes one line, `Skipped in <harness>: <head>. <reason>.`, after the step's own marker, so the numbering holds. The head drops its parentheticals. The reason is the first lacking capability's `skip`. The runner writes that line in its reply and goes on to the next step. It does not stop, ask or retry, as the library's own Claude Code doc says.
3. Every other line outside fenced code maps each library text to the harness's text, longest first, with the file's own rows over the rows for every file, then the tier's own rows over the rows for both. A render is written for one tier: `substrate render` writes the plugin's, and `materialize` the host's. The frontmatter's lines are mapped too, because a harness reads some of them itself, such as a registered agent's `model`. A mapping that leaves the frontmatter unreadable, or changes its `name`, by which a harness finds the file, fails the render.
4. A line the mapping empties is left out, and so is the blank line after it when it stood alone as a paragraph. That is how a line only the library's harness doc needs, such as its ask to read that doc, renders away.
5. Rules 3 and 4 apply to every markdown file of the library, whether a kind binds it or not, such as the guide or a skill's reference, but a file `verbatim` names. Every other file, such as a script or a JSON file, is data. A Names row whose `in` names such a file maps its text through the whole file, with only the rows for that one file, because rows for every file are written against prose, not code. The render copies every other such file byte for byte.

## The rules

`adapter-abilities` fails an adapter that reaches nothing or cannot work: neither table, an ability that is none of the above, a command that names no program in the adapter's folder, or a value above that does not read. `adapter-name-taken` fails one with the name of another, or of `files` or `git`, which are built in. `adapter-untried` fails one whose files are not those of its last run that passed. One that Substrate wrote, such as `github`, was tried before it shipped, so it needs a run only after an edit. `link-gone` fails a file that links to what its system said is not there, and no file for a link that nobody has asked about.

`capability-unhandled` fails an adapter when a step of a playbook beside it needs a capability that the adapter neither has nor says how to skip: no row, a `has` that is neither `yes` nor `no`, or `no` with an empty `skip`. A target adapter that passes renders every step of the host's playbooks, so no run meets a step it cannot read. The renderer refuses what the rule refuses.

`skills-unset` fails a target adapter that names no `skills` folder, in a host with a kind that lists triggers, since its harness would get no copy of that kind's skill. `kindskill.py` reports it, with `trigger-shared`, and define, materialize and upgrade refuse to render for such a target: each says why and writes nothing.

`name-unmatched` fails a target adapter's Names row when no instance it applies to holds its text outside fenced code, or when its `tier` is neither `plugin` nor `materialized`. Such a row maps nothing: it was copied wrong, or the library changed under it, and the text it was written for reaches the harness as the library wrote it. An adapter the manifest does not target renders nothing, so its rows are not checked.

## Fields

| name | type | required | source | pattern |
|---|---|---|---|---|
| name | string | yes | frontmatter | |
| description | string | yes | frontmatter | |
| harness | string | no | frontmatter | |
| verbatim | list | no | frontmatter | |
| skills | string | no | frontmatter | |
| contract | number | no | frontmatter | |
| keys | list | no | frontmatter | |
| wait | number | no | frontmatter | |
| links | string | no | frontmatter | |
| session | string | no | frontmatter | |
| capabilities | record | no | table | Capabilities |
| names | record | no | table | Names |
| abilities | record | no | table | Abilities |
| states | record | no | table | States |
| saved | record | no | table | Saved |
