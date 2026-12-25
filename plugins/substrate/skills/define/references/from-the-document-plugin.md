# From the document plugin's type definition to define's answers

The document plugin keeps a type at `.config/documents/types/<name>.md`, with headed lists, and its custom logic at `<name>.skill.md` beside it. Each section maps to one key of define's answers. Leave the plugin's files where they are: Substrate reads its own kind from then on.

| The plugin writes | The answers take |
|---|---|
| `## Identity`: `name`, `display`, `description` | `name`, `display`, `description` |
| `## Identity`: `schema-version`, `naming-convention` | nothing: the manifest records the schema. Say the convention in `naming`, such as "`meetings/my-meeting.md`, the title in kebab case" |
| `### Required` and `### Optional` under `## Fields`, as `` `field: type` `` lines | `fields`, each with `required` true under Required. `type: literal ...` is the discriminator: leave it out. `boolean` is `bool`, `enum(a, b)` is `enum` with `values`, and `list of ...` is `list` |
| `### Required` and `### Optional` under `## Sections`, as `- Heading: what goes there` | `sections`, with `about` from the text after the colon |
| `## Relationships`: `links-to: <type> via <field>` | a `link` field, or `links` for many, with `target` the type. A type with no kind yet is fine: the generator warns |
| `## Relationships`: `linked-from` | nothing: Substrate derives which kinds link to this one |
| `## Lifecycle`: the values and `a -> b` transitions | `lifecycle`: `start` holds the first value, and `moves` one row per transition. Add a required `enum` field `status` with the values when the fields lack it |
| `## Lifecycle Hooks`: `### Guards`, `### Actions`, `### Notifications` tables | `hooks`: a `guard` row per guard with its condition as `does` and its failure as `message`, or its `skill`; an `action` row with its `skill`; a `notify` row with `does`. A `* -> x` transition is `from` `*` |
| `## Creation`: `mode` and its phases | `mode`, and `phases` for `conversational`. `reverse` is read as `template` |
| `## Collections`: `\| Collection \| Type \| Key \| Path \|` | `children`: `name` the collection, `kind` the type, `path` the path |
| `## Facets`: `\| Section \| File \| Type \|` | the section's `file` and `kind` |
| where `.config/documents/root.md` or the root type's Collections put the type, such as `./changelog/{title}.md` | `files`: a glob that binds those files, such as `changelog/*.md`, with `path` when a field names the file, such as `{"glob": "changelog/*.md", "path": "changelog/{title}.md"}` |

## Forms a host writes beyond the schema

`python3 scripts/run.py migrate` reads these as well, as a host's definitions write them, and reports each line it cannot carry, with its file and line:

| The host writes | The answers take |
|---|---|
| `## Collection`, singular, with `location:` and `location-fallback:` paths | `files`: each path as a glob, with its `path` when every placeholder is a field. `filename` and `index` declare nothing more |
| `## Children` as `- <type>: <path from the root>` | `children`, with the path from the folder of the type's own files. A path outside that folder is reported |
| a note in parentheses, in a field's name or after `status-field:` | the name without the note |
| `links-to: any via <field>`, for a field whose files may be of any type | `target` `any`. The plugin never resolved a link, so a definition may name a catch-all type it never defines, such as `any-entity`: that one warns and resolves to nothing, so write `any` |
| a `link` or `links` field no `links-to` line gives a type | `string` or `list`, reported: the plugin's checker never resolved it either |
| `string or number`, or a type with no Substrate equal | `string`, reported |
| a transition written `a → b: when` | the same move |
| transitions with no `values:` line | `values` from the status field's enum, or else the states the transitions name |
| an optional status field with a lifecycle | a required one, reported, since a kind's lifecycle field is required |
| `mode: external` or another mode | `template`, reported |
| `\|` in descriptive text | `/`, since a table cell cannot hold `\|` |

A type whose name a command reaches first, as define refuses it, becomes `local-<name>`, and each of its files' `type:` lines says so. A `.claude/skills/<type>/` whose SKILL.md says `generated-by: document-define` is the plugin's output, and the kind's skill replaces it. Any other skill of that name is the owner's: the migration keeps it, and does not write a kind that would replace it.

## The logic file

`python3 scripts/run.py sidecar <name>` writes `<name>.skill.md` to `.substrate/kinds/<name>/logic.md`, keeping every line and renaming each heading:

| The plugin writes | The logic file takes |
|---|---|
| `### <op>` under `## Operations` | `## Operation: <op>`, with the same body |
| `### pre-<op>` and `### post-<op>` under `## Hooks` | `## Before: <op>` and `## After: <op>`. `update-status` is `transition`, and `store` is `create` |
| `## Subscriptions`, a table of `event`, `handler`, `condition` | the same table, under `## Subscriptions` |
| a hook that runs the plugin's `scripts/inherit-parent-fields.sh` with its flags | `python3 .substrate/substrate inherit` with the same flags, which prints the same lines |

Any other heading declares nothing: the command warns of it and writes the file. A file the plugin's generator refuses, such as one that names an unknown event, a hook not named `pre-<op>` or `post-<op>`, or an operation declared twice or one the kind already has, stops the command before it writes anything, and the message names the plugin's file, its line and its row. The generator then refuses a hook on an operation the kind lacks.
