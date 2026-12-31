---
name: define
description: Define a new kind of file for this repository, such as a decision record, runbook or PRD. Interviews the user for its fields, sections and status lifecycle, then generates the kind, its operations, its skill and its checks. Also regenerates a kind from its answers, and turns the document plugin's type definitions into kinds.
argument-hint: "[<name> | --regenerate <name> | init]"
---

# Define a kind

You interview the user about one kind of file, then run the generator. The generator writes the kind definition, the guidance an agent reads to create, edit or move one instance, the checks, and one small skill. The skill is the kind's command too: `/<name> create`, `/<name> status <file> <new-status>` and its other routes reach it by typing, and its description is the kind's triggers and nothing else, so a plain request such as "write me a PRD" finds the kind with no command, for a few always-on tokens.

## What the arguments ask

- A new name, or none: define a kind, from "Before the first question" on.
- A kind the manifest already registers, or `--regenerate <name>`: run the generator again on `.substrate/kinds/<name>/answers.json`, from step 2 of "Write the answers and run the generator". With no answers file, rebuild the answers from the kind's definition and its operations, show them, and write them first. Report what changed: the fields, sections, moves, hooks, children, facets and logic file the new kind has that the old one did not, and the reverse. A file a person edited is a `conflict`, and the run writes nothing: show the user both copies and ask which to keep. The generator never overwrites an edit it has not been shown.
- A type the document plugin defines, `.config/documents/types/<name>.md`, that the manifest does not register: generate the kind from that definition, as "From the document plugin's type" says. The definition is the user's answers, so there is no interview and no draft to confirm.
- A file of a kind came out wrong, or a person says what is wrong with the files a kind's skill writes: follow "Learn from a mistake".
- `migrate`, or a request to move every type the document plugin defines onto Substrate: follow "Migrate a document-plugin host".
- `init`: set Substrate up, as step 1 below does. If `.substrate/manifest.md` exists already, say Substrate is already set up there, and change nothing.

The user should spend a few minutes and answer mostly "yes". Propose, never quiz. Every question carries a draft the user can accept as it stands.

## Before the first question

1. Read `.substrate/manifest.md`. If it does not exist, Substrate is not set up in this repository, and a kind needs its manifest: say so in one line, run `python3 scripts/run.py materialize .` from this skill's folder, and continue. If `python3 scripts/run.py check` fails on the manifest with a fix that names upgrade, the repository holds an earlier Substrate's files: with their go-ahead, run `python3 scripts/run.py upgrade . --dry-run`, show them the plan, then run it without `--dry-run`, and continue.
2. Note the kinds the manifest registers, so you never propose a name that exists.
3. If the user named a folder or the files exist already, list them and read up to three. Draft from what they hold: their frontmatter keys, their `##` headings and their status values. Say what you found in one line.
4. If the user named a type the document plugin defines, follow "From the document plugin's type" instead of the interview.
5. If the `dream-team` plugin is installed (`/dream-team:consult` is listed), offer one consult once the name and description are set: "Want to consult the dream-team on this kind's fields, sections and lifecycle first?" On yes, ask it with 2 to 4 avatars suited to the kind, merge the answers into a draft, and ask "Accept all, Pick and choose, or Start from scratch?". Without the plugin, skip this silently. A consult that fails is reported in one line, and the interview goes on.

## From the document plugin's type

The plugin generates a type's skill from its definition at once, and so does this. Do it in this turn, without asking first, unless one of the stops below applies.

1. Read `.config/documents/types/<name>.md`, its `<name>.skill.md` if there is one, and `.config/documents/root.md`. Map each section to an answer as `references/from-the-document-plugin.md` says. The files go where the root's Document Types or a type's Collections put the type; with neither, in the plugin's fallback folder, named by the display name, such as `Runbook/*.md`. List no triggers: the name finds the kind.
2. Stop, write nothing, and ask, when:
	- the definition lacks a section the plugin requires: `## Identity`, `## Fields`, `## Sections` or `## Creation`. Name each missing section and offer to fill them in conversationally, through the interview's steps.
	- a `## Facets` row names a section that `## Sections` does not declare. Say the section is not declared, and that it must be before it can move to its own file.
	- `.claude/skills/<name>/SKILL.md` already exists and Substrate did not write it. Say it already exists, and ask whether to overwrite it or give the kind another name.
3. Warn and go on when a link or a child names a type with no definition: say that type is not defined yet, and that the link resolves once it is. Warn too when another type's files live in the same place. The plugin reads `mode: reverse` as `template`: say so.
4. With a `<name>.skill.md`, run `python3 scripts/run.py sidecar <name>` from the repository root. It writes the kind's logic file, line for line, so a line it names is the same line of the plugin's file. Exit 2 means the plugin's generator would refuse the file too: show its message as it printed it, which names the plugin's file, its line and its row, say nothing was written, and stop. Never repair, rename, merge or drop anything in the user's file yourself. A `warn` line names a heading that declares nothing, which the kind ignores: say so, and go on.
5. Write the answers and run the generator, from step 1 of "Write the answers and run the generator". If it refuses the logic file, delete the logic file step 4 wrote, so nothing is left, and name the plugin's file in your report.

## Migrate a document-plugin host

For every type at once, run `python3 scripts/run.py migrate --root .` from this skill's folder, after step 1 of "Before the first question" has set Substrate up. Do it in this turn, without asking first. It defines a kind for each type by the same table, names a type that a command reaches first `local-<name>` and rewrites the `type:` line of that type's files, replaces each skill the plugin generated with the kind's skill, keeps any other skill of the same name, and writes the report `.substrate/migration.md`. Each Collections row it writes says `typed`, so a kind's glob binds only the files whose `type:` names it, as the plugin checked them. A second run writes nothing.

Then report from `.substrate/migration.md`, in a few lines: how many kinds it defined, each rename with its file count, each skill it kept, each type it did not migrate with why, how many lines it could not read, and the keys a kind's files hold that its definition never names, with the most files first: offer to declare each as a field. Exit 1 means some types were not migrated: offer to fix each, one at a time, through "From the document plugin's type". Exit 2 means the host cannot be used, and nothing was written: show the message. Never edit the plugin's files to make a type migrate.

## The interview

Run the steps in order, one message each. Skip a step the user already answered. Fold steps together when the answers are short. If the request answers every step, or the user says to go ahead, skip to "Write it" without asking.

1. **What and where.** Propose a kebab-case name that no command reaches first: not a kind Substrate ships, such as `plan` or `command`, not one of Claude Code's built-in commands, such as `review`, and not one of Substrate's skills, such as `swarm`. For such a name, propose `local-<name>`, such as `local-plan`, and no other name unless the person asks for one. When the kind is Substrate's with more added, have it extend Substrate's, so it keeps every check and step and adds its own; otherwise it stands alone under `local-<name>`. Then propose the display name its titles use, such as `Meeting Note`, a one-line description of what one file holds, and the glob its files live under, such as `decisions/*.md`. Propose a naming rule, such as `decisions/NNNN-short-title.md`. When the files sit in folders named by a field, propose a path built from the fields instead, such as `runbooks/{category}/{name}.md` under the glob `runbooks/*/*.md`. Propose the triggers: the words and phrases a person uses for one file, drawn from the name and the description, such as `prd`, `requirements document` and `product requirements document` for a PRD. The name is always the first trigger, so list only the others. Each is a whole word or phrase without a comma. Leave out a word another kind lists or another skill's name: the check fails a trigger two of them share.
2. **Fields and sections.** Show two small tables and ask what to change. The fields are frontmatter keys, each with a type, whether it is required, and one line on what it holds. The sections are `##` headings, each required or optional, with one line on what goes under it. Start from the files you read, or from common practice for this kind. Propose a facet only for a long section: one that may move to its own file beside the instance, such as `./strategy.md`, as a file of another kind.
3. **Links and children.** Ask which kinds a file links to, and through which field: a `link` field names one, `links` many. The kinds that link to this one need nothing here: Substrate derives them. Ask whether each file hosts files of another kind beside it, such as `./stories/{title}.md`, and where those go.
4. **Status.** Ask whether the file has a status that changes over time. If it does, draw the lifecycle as arrows and name where a new file starts:

	```text
	(new) → proposed → accepted → superseded
	            └────→ rejected
	```

	Say which states are final. A status is a required `enum` field whose values are the states. Then ask whether a move needs a check first, such as "every required section holds text before review", or something done after it. Draft each as a hook: a `guard` with the message a refusal shows, an `action` with the skill it runs, or a `notify` that says whom to tell. `*` as the `from` reaches every move into a state.
	A start is each state that a new file may be written in. A record of something that has already happened starts where it stands, so a decision that was made may start at `accepted`. With one start, the skill writes that state every time.
5. **Creation.** Say how a new file is written: from a `template`, the default, or `conversational`, by asking a few phases in order before the template is filled. Propose the phases for a conversational kind, each with what it asks.
6. **What goes wrong.** Ask for one file of this kind that let somebody down, and what was wrong with it. Each answer is a lesson, as "Learn from a mistake" says. With none, leave `lessons` out. Never make one up.
7. **Write it.** Show the whole draft in one compact message: the name, the triggers, the glob, both tables, the links and children, the lifecycle and the creation mode. End with "Reply yes to write it, or tell me what to change."

Keep each message under about 25 lines. Use tables and arrows, not paragraphs.

### Field types

| type | holds | example |
|---|---|---|
| string | one line of text | `title: "Use SQLite for the cache"` |
| enum | one of a fixed set of values | `status: proposed` |
| date | a day | `date: "2026-12-18"` |
| number | a whole number | `severity: 2` |
| bool | true or false | `blocking: true` |
| list | a list of text | `deciders: [ana, raj]` |
| link | the file name of another record, without `.md` | `superseded-by: "0004-use-postgres"` |
| links | a list of links | `related: ["0002-cache"]` |
| mapping | keys and their values, unchecked | `metadata: {owner: ops}` |

A link names a kind: this one or one the manifest registers. A field cannot be named `type` or any key YAML reads as a bool, such as `yes` or `on`.

A log a helper appends to, one record per row, is a tsv kind: `"format": "tsv"`, globs such as `logs/*.tsv`, and fields that are its columns in order, each a string, enum, date, number or bool. A column's `"pattern"` is a regex each cell must match, such as an ISO 8601 time. A tsv kind has no sections, children or lifecycle.

## Write the answers and run the generator

1. Write the answers to `.substrate/kinds/<name>/answers.json`. Keep the file: to change the kind later, edit it and run the generator again.

	```json
	{
	  "name": "decision-record",
	  "description": "A decision the team made or is weighing, with its context and what follows from it.",
	  "purpose": "Optional. A short paragraph for the kind's page.",
	  "files": ["decisions/*.md"],
  "triggers": ["adr", "architecture decision record"],
	  "naming": "`decisions/NNNN-short-title.md`, numbered one past the highest record",
	  "fields": [
	    {"name": "title", "type": "string", "required": true, "about": "The decision, in a few words."},
	    {"name": "status", "type": "enum", "required": true, "values": ["proposed", "accepted", "rejected", "superseded"], "about": "Where the decision stands."},
	    {"name": "superseded-by", "type": "link", "target": "decision-record", "about": "The record that replaces this one."}
	  ],
	  "sections": [
	    {"heading": "Context", "required": true, "about": "Why a decision is needed now."},
	    {"heading": "Alternatives", "about": "The options we did not take."}
	  ],
	  "lessons": [
	    {"do": "Give the reason each other option lost.", "scar": "Nobody knew why SQLite lost, so a new colleague proposed it again.", "try": "Record the decision from notes/cache.md.", "ask": "Does it say why each other option lost?"}
	  ],
	  "lifecycle": {
	    "start": ["proposed", "accepted"],
	    "moves": [
	      {"from": "proposed", "to": "accepted", "when": "The deciders agreed."},
	      {"from": "proposed", "to": "rejected", "when": "The deciders said no."},
	      {"from": "accepted", "to": "superseded", "when": "Set superseded-by to the newer record."}
	    ]
	  }
	}
	```

	`display` sets how titles name the kind, such as `"Meeting Note"`; without it they read the name in words. `"extends": "plan"` makes the kind an extension of a kind the host registers: it keeps that kind's checks and steps, gets no steps of its own, and its fields and sections are only what it adds. The script refuses a new kind whose name a command reaches first, and names `local-<name>` in its message. A glob in `files` may be `{"glob": "runbooks/*/*.md", "path": "runbooks/{category}/{name}.md"}`, the path a new file takes from its fields, in place of `naming`. A kind with a lifecycle may add `"hooks": [{"from": "proposed", "to": "accepted", "hook": "guard", "does": "every required section holds text", "message": "Fill in every section first."}]`. A kind that hosts other kinds' files beside each instance adds `"children": [{"name": "notes", "kind": "note", "path": "./notes/{title}.md"}]`, and a section that may move to its own file adds `"file": "./evidence.md"` and its `"kind"`. A kind written by asking adds `"mode": "conversational"` and `"phases": [{"phase": "context", "asks": "Why is a decision needed now?"}]`. An operation that runs a different playbook or principle from the one that writes the file adds `"scoped": [{"operation": "transition to accepted", "runs": "skills/principle-prove-it-works/SKILL.md", "why": "the evidence is checked first"}]`: the operation's first word is one of the kind's operations or the routes `store`, `list`, `get` and `validate`, and `runs` is a path from the repository's root or its library copy, or a skill's bare name. A hook's `skill` is found the same way. A file a playbook writes wherever its run puts it, outside the repository too, takes no `files`: no collection binds it, `naming` says where it goes by default, and its operations check one with `check --as <name> <file>`. `"template": "skills/workflow/templates/plan.md"` makes a file the create template, found as `writer` is. A kind whose files a playbook writes adds `"writer": "skills/workflow/playbooks/multi-phase-plan.md"`, the playbook's path from the repository's root or its library copy: the create operation names it once, as its first line, where the repository finds it. `"lines-max": 40` caps a file's body at 40 lines, and `"rules": ["section-order", "sections-closed"]` holds a file's sections to the table's order and to no other `##` heading. `library/kinds/kind.md` describes each.

	`"good"` is one line on what a good file lets its reader do. `lessons` holds the rules that mistakes earned. The create and edit operations show `good` and each `do`. `scar`, `try` and `ask` stay in the answers.

	Leave out `lifecycle` when the file has no status. Leave out `triggers` and the name alone finds the kind. `required` defaults to false. Every text value is one line without `|`. `files` lists every glob of the kind, each once; the generator adds the ones the manifest lacks to its Collections, in that order. It adds a row for each child's path too, from the folder the kind's files sit in, so a file created there is checked, and writes an `index.md` with an empty `## Contents` section in each folder a glob names, unless one is there; with `"index": false` it writes none, for a folder that a program reads whole or that many branches add files to at once; the manifest's `ignore` list keeps that index from being checked as a file of the kind.
2. Run `python3 scripts/run.py define .substrate/kinds/<name>/answers.json` from the repository root. `scripts/run.py` is in this skill's folder.
3. Show the user the generator's output as it printed it. Then explain each line in plain words:
	- `write` lines name the files it wrote. The run writes another kind's skill again when the new kind links to that kind or hosts it, since that skill lists what consumes it.
	- `warn` lines name what the run wrote that does nothing yet: a link or a child that names a kind the host does not define, which resolves once that kind is defined, or a heading of the logic file that declares nothing. Offer to define the missing kind next.
	- `keep` lines name another kind's skill that a person edited, so the run left it. `/substrate:upgrade` shows what it would write. `conflict` lines name a file it refused to replace, because a person edited it or Substrate did not write it. Nothing was written, so ask the user which copy to keep.
	- A `check` violation in an existing file means the new kind binds that file and the file does not fit yet. Offer to fix the file, or to change the kind.
	- A `trigger-shared` violation names a trigger that two kinds list, or that is another skill's name, so a request that uses it could reach either. Offer to drop it from one kind's `triggers` and run the generator again.
	- A `note` line for the new kind's collection means no file of the kind exists yet. The check passes, and the note goes away with the first file. Say so in one line. Do not write a placeholder, or a first file the user has not asked for.
	- Exit 2 means an answer cannot make a kind, or its logic file says something the kind cannot hold. The message names the key, or the file and its row. Nothing was written. Fix it and run the generator again.
4. Host the kind under the root document, as "The root document" says.
5. Report what it generated, in this shape:

	```text
	## Generated: <display> kind
	Kind: .substrate/kinds/<name>.md
	Operations: .substrate/kinds/<name>/create.md, edit.md, ...
	Skill and command: .claude/skills/<name>/SKILL.md (/<name> create, /<name> list, ...)
	Location: <the glob or path its files take>
	Logic file: <N operations, M hooks, K subscriptions> | none
	```

	Then offer to create the first file with `/<name> create`. To create it, follow `.substrate/kinds/<name>/create.md`, then run the check that file names.

## Learn from a mistake

A kind's operations are generated, so an edit to them is lost or becomes a conflict. The repair goes into `.substrate/kinds/<name>/answers.json`.

1. Read the file that went wrong, the request behind it, and `create.md`. Find what let the mistake through: a wrong start, a missing field or section, an `about` that misleads, or nothing at all.
2. Fix the cause where the answers hold it. A field, a start or a check beats a sentence. When only a sentence can help, add a lesson: `do`, the rule in one or two sentences, `scar`, what went wrong this time, `try`, a request that brings the mistake out, and `ask`, a question on the file whose yes means that the rule held. A mistake that a lesson already covers changes that lesson and adds none. Word `good` and `do` as `references/how-a-rule-reads.md` says.
3. Run the generator. Commit nothing yet, since the next step compares with the last commit.
4. Run `python3 scripts/run.py try <name>` from the repository root. It prints what it would run and about what it costs, and calls nothing. Show the user the price, and add `--yes` once they agree. Each run is a Claude Code session in a copy of the repository, once with the skill as last committed and once as it is now, for every lesson with a test.
5. Read what the runs left, in the folder that the last line names. Do not go by the counts alone.
	- Broken before and held now: the repair works.
	- Held before too: the request does not bring the mistake out. Make it harder, once. If it still holds, say that you could not repeat the mistake, and ask whether to keep the lesson.
	- Broken now: change the lesson or its cause, not the question.
	- An older lesson that does worse now: the change harmed it, so fix that first.
6. Report the mistake, what changed in the answers, and the counts before and now with the number of runs. A few runs are a sign and no proof.

Without the `claude` command, give `try` to a fresh agent in a copy of the repository instead, before and after the generator runs, and answer `ask` on the file it writes.

Take a lesson out when its `try` passes without it.

## The root document

The document plugin hosts every type under one root document: the file `root-location` names in `.config/documents/root.md`, or else an `index.md` at the repository root whose frontmatter has a `type:`. With neither, the manifest is the host's root, and this step writes nothing.

When no row of the manifest's Collections binds the root document, define its kind in the same turn, without asking. Generate it from `.config/documents/types/<type>.md` when the plugin defines that type, as "From the document plugin's type" says. If that definition makes the route stop, such as for a missing section, do not ask in this step: say what stopped it in one line, offer to fill it in, and leave the root document unbound. When the plugin does not define the type, name the kind by the file's `type:`, with `files` that one path, its frontmatter keys other than `type` as fields and its `##` headings as sections. Then the root kind hosts the new kind: add a child named after the new kind's files, with its kind and the path a new file takes from the root document's folder, such as `./changelog/{title}.md`, and run the generator on the root kind's answers. Skip the child when the user placed the new kind under another kind, which hosts it instead. Say in one line that the root document now has a kind, and which.

## Logic of its own

An operation the kind needs beyond create, edit and transition, or instructions before or after one of those, go in the kind's logic file, `.substrate/kinds/<name>/logic.md`. The owner writes it and the generator never touches it, so it survives every regeneration. Each `##` heading declares one item: `## Operation: publish` with its steps under it, `## Before: transition` or `## After: create` with what to do, a `## Subscriptions` table (`event`, `handler`, `condition`) and an `## Enrichment` table (`setting`, `value`). `check` fails a logic file that names an operation the kind lacks, and notes a heading it does not read. Each operation becomes a route of the kind's command, `/<name> <operation>`, and so does a subscription handler that names no route or operation, as a stub until the logic file gives it steps. The kind's skill copies each `Before:` and `After:` body under `## Operation hooks`, as the operation's pre-hook and post-hook, and its subscriptions under `## Subscriptions`. To fill a new file's fields from its parent, an `## After: create` hook runs `python3 .substrate/substrate inherit` (`--help` gives its flags) and puts what it prints into the frontmatter. `references/example/changelog-entry.md` and `references/example/changelog-entry/logic.md` are a worked example.
