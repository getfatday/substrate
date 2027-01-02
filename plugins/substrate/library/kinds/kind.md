---
name: kind
description: "A kind definition: identity in flat frontmatter, schema in body tables."
why: "A file can be checked only against something that says what its sort of file must hold."
rules: [field-required, field-type, field-unknown, link-unresolved]
---

# Kind

A kind is a type of file. Its definition gives the kind's identity in frontmatter and its schema in two body tables, `## Fields` and `## Sections`. A manifest registers each kind by name and binds files to it by path.

The validator defines this kind itself, in `scripts/substrate/model.py`, so no manifest registers it. This file describes that definition, and a contract test fails when the two differ.

A kind lists the rule ids it enforces in `rules`. A kind with no rules checks nothing, so it fails to load. So does a kind that marks a field required without `field-required`, or a section required without `section-required`.

A kind that `extends` another starts from its parent's fields, sections, bundle, rules and lifecycle, and its own same-named fields and sections replace the parent's. `role` sets how a playbook-like kind reads its fields. An overlay reads what it lacks from the instance its `extends` field names.

A kind with `triggers` is found from a plain request. Each trigger is a word or phrase a person uses for one file of the kind, such as `prd` or `requirements document`, the kind's name first. Such a kind gets a skill of its own, `.claude/skills/<name>/SKILL.md`, whose description is its triggers and nothing else, and `check` fails a trigger that two kinds share (`trigger-shared`).

A kind with a status has a lifecycle: a `## Lifecycle` table with one row per allowed move, `from` and `to`. A row with an empty `from` is a start, where a new instance may begin. The states are the values of a required enum field, `status` unless `status-field` names another, and every one must be reachable from a start. A kind with a lifecycle lists `status-transition`, which holds each commit to one row for a file. Between two commits further apart, as with `check --base`, and in a commit that takes in a branch, it allows a chain of rows.

A kind may say which schema it is written in with `schema-version`, as define writes it. The number must be the host's, the one its manifest records, and upgrade moves both together. A kind without the line is read in its manifest's schema.

Every kind takes seven fields without declaring them, which the tools that scan and lint a host set: `inferred`, a bool that says a field was filled by inference until a person confirms the file; `supersedes` and `superseded-by`, a link each, to the file this one replaces and to the file that replaces it; `supersedes-propagated`, a bool that says the back-link is written; `contradiction-with`, one link or a list, to files that state the opposite; `depends-on`, one link or a list, to the files this one is written from; and `checked-at`, the commit those files were at when this one was last found to still hold. Their links are not resolved, since lint reports one that dangles, and `check` notes a `depends-on` that names nothing. `check` also notes each file that is behind one it depends on, read from git history, and each file that waits for one of those (`behind.py`). A kind that declares one of these names keeps its own field.

A link field is a relationship. Its `target` is the kind it links to, and a `link` holds one while `links` holds many. Which kinds link to a kind is derived from their fields, never declared, so it cannot go stale. A link, or a child, may name a kind the host does not define yet: the kind loads, `check` notes it, and a value resolves to nothing until that kind exists.

A link may say that a change is passed along it. With `follows` at `yes` in its row, `changed` and a commit name the file that holds the link when the file it names changes, and say to read it again. They say it once, at the change. `depends-on` is such a link by its name and needs no mark. It says more, that the file is written from what it names, so `check` keeps calling the file behind until it changes or its `checked-at` is set. Once the file has a `checked-at`, only a change to that line counts, since an edit may be a mended typo. A file that can hold no frontmatter has no such line, so there any edit counts.

A file that cannot hold its link, such as a translation, can have it read from where it sits. With `path` as its `source`, a link's `pattern` is two paths, such as `docs/{lang}/{page} -> docs/en/{page}`. Each `{name}` takes as little of the file's path as fits, and the second path, filled with the same names, is the file that the link names. A file whose path the pattern does not read, or that it pairs with itself, has no such link. When `required` is `yes`, `check` refuses a file whose pair is not there.

`mode` says how a new instance is written. `template`, the default, writes it from the kind's create template. `conversational` asks each row of a `## Phases` table (`phase`, `asks`) in order, then writes the template. A `reverse` mode is accepted and read as `template`.

A kind with a lifecycle may hang hooks on its moves in a `## Hooks` table, one row per hook: `from`, `to`, `hook`, and `does`, `skill` and `message` as the hook needs. A `guard` is judged before the move and refuses it with its `message`, or by the `skill` it names. An `action` runs its `skill` after the move, and the move stands if it fails. A `notify` row says whom to tell, and never blocks. `from` may be `*`, any state, and a hook on the exact move replaces the `*` ones of the same hook. Hooks run in the order the table lists them, a kind's own before the ones it inherits through `extends`. A `skill` cell's first token is the path of the file that does the work, such as a principle's `SKILL.md`, and its other words are its arguments. `check` finds the path from the host's root, then from the host's library copy, `.substrate/library/workflow.claude-code/`, and reports `link-unresolved` when neither holds it. A first token with no `/` names a skill, as the document plugin names one, such as `peer-review check`: `.claude/skills/<name>/SKILL.md` in the host, then `skills/<name>/SKILL.md` in the library copy. A host with no library copy gets a note instead.

A `## Scoped` table, with columns `operation`, `runs` and `why`, holds a row only for an operation that runs a different playbook or principle from the one that writes the kind's file, such as a move to `done` that runs a principle of its own. The operation's first word is an operation of the kind or one of the routes `store`, `list`, `get` and `validate`, and its other words narrow it. `runs` is found by path as a hook's `skill` is. The create operation names the playbook that writes the kind's file, when one does, once, as its first line, so it needs no row. The kind's skill says, for each row, "Before `<operation>`, follow `<path>`". A kind's own row replaces the one of the same operation it inherits through `extends`.

A kind that extends another keeps every check and every step it inherits, and may add its own. To change what it inherits, such as making a required field optional, it names the change in an `## Overrides` table, with columns `inherited` and `why`, one row per change: `field <name>`, `section <heading>`, `lifecycle` or `lines-max` of the kind it extends. `check` notes each row, and a kind that loosens its base where no row says so, or names something its base does not hold, fails to load (D129).

A kind may host files of other kinds beside each instance. A `## Children` table lists them: a `name`, the `kind`, and the `path` from the hosting file's folder, such as `./stories/{story-id}.md`, where each `{field}` is a field of that kind. A Sections row with a `file` and a `kind` is a facet: the section may move to that file beside the instance, and a required facet section is present when either holds it. Where one kind is both a facet and a child, the facet's file is its place. A manifest's Collections row may add a `path` too, where a new file of the kind goes, built from its fields, such as `runbooks/{category}/{name}.md` under the glob `runbooks/*/*.md`. Every file the path can name must be one the glob binds.

A kind may have a logic file, `<name>/logic.md` beside its definition, which its owner writes and define never does. Each `##` heading in it declares one item. `Operation: <name>` adds an operation, with its instructions under the heading. `Before: <operation>` and `After: <operation>` add instructions before or after that operation's steps, in file order. A `Subscriptions` table (`event`, `handler`, `condition`) names the events the kind listens for, and an `Enrichment` table (`setting`, `value`) tunes how enrich proposes its links. Any other heading declares nothing: `check` notes it and reads on. The define skill's `references/example/` holds a worked example: a kind and its logic file.

`format` says what the kind's files are written in. `markdown`, the default, reads `.md` files. `tsv` reads `.tsv` files, such as a log a helper appends to: each `## Fields` row is a column, in order, and the file's first row must name them exactly. Each later row is one record, and a row with another cell count fails `table-invalid`. TSV has no quoting, so a tab inside a cell splits it. A later row that repeats the header is skipped, since a log helper can write it again. A tsv kind's fields leave `source` empty or write `column`, each holds a string, enum, date, number or bool, and a `pattern`, when given, is a regex each cell must match whole, such as an ISO 8601 time. `field-required` fails an empty cell in a required column and `field-type` a cell of the wrong type or pattern. A tsv kind has no sections, children or lifecycle. A collection binds only files its kind can read, and one whose glob matches only files of the other format gets a note that says so.

A kind may say why it exists with `why`, one sentence, such as what went wrong without it. `parts --words`, which calls a kind a type, prints it beside the description, and prints that it is not written down for a kind that has none.

A kind may say how a title names it with `display`, such as `Meeting Note`. Without it, a title reads the name in words, `Meeting note`.

Three rules hold a file to its `## Sections` table as a whole. `section-order` fails a file whose listed sections come out of the table's order, and skips a heading the table does not list. `sections-closed` fails each H2 the table does not list, so a file holds no section the kind does not name. It matches a heading exactly, as `section-required` does, so `Blast Radius` is not the section `Blast radius`, and the hint names the listed spelling. `lines-max` fails a file whose body runs past the kind's `lines-max`, a whole number of lines. It counts from the body's first non-blank line to its last, fenced code included, and leaves out the frontmatter and the stamp. A kind that lists `lines-max` sets the number, and one that sets the number lists the rule, or it fails to load.

## Fields

| name | type | required | source | pattern | target | values | default |
|---|---|---|---|---|---|---|---|
| name | string | yes | frontmatter | | | | |
| description | string | yes | frontmatter | | | | |
| why | string | no | frontmatter | | | | |
| display | string | no | frontmatter | | | | |
| extends | link | no | frontmatter | | kind | | |
| role | enum | no | frontmatter | | | entry, procedure, overlay | |
| visible | bool | no | frontmatter | | | | false |
| rules | list | yes | frontmatter | | | | |
| bundle | list | no | frontmatter | | | | |
| status-field | string | no | frontmatter | | | | |
| triggers | list | no | frontmatter | | | | |
| schema-version | number | no | frontmatter | | | | |
| mode | enum | no | frontmatter | | | template, conversational, reverse | "template" |
| format | enum | no | frontmatter | | | markdown, tsv | "markdown" |
| lines-max | number | no | frontmatter | | | | |
| fields | record | no | table | Fields | | | |
| sections | record | no | table | Sections | | | |
| lifecycle | record | no | table | Lifecycle | | | |
| hooks | record | no | table | Hooks | | | |
| children | record | no | table | Children | | | |
| phases | record | no | table | Phases | | | |
| scoped | record | no | table | Scoped | | | |
| overrides | record | no | table | Overrides | | | |
