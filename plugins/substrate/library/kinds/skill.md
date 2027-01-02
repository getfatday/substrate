---
name: skill
description: A skill folder. Its SKILL.md names the skill and when it runs, and the folder holds every file the body names.
why: "A skill that agents always see costs tokens in every session, and a file it names may not be in its folder."
bundle: [scripts, references]
visible: true
triggers: [skill]
rules: [field-required, field-type, bundle-path-unresolved, frontmatter-yaml]
---

# Skill

A skill is a folder whose entry file is `SKILL.md`. Measured on 2026-12-18, every skill in the workflow library 0.15.51 (60 of 60), getfatday/skills (58 of 58) and the document plugin 0.16.1 (7 of 7) has `name` and `description` in frontmatter, so both are required.

The other fields are the triggers and visibility keys these repositories use.

- `disable-model-invocation: true` hides the skill from the model. A hidden skill runs only when something reads it by path or the user types its command. 59 of 60 workflow-library skills are hidden. A skill without it is listed in every session, so the kind is `visible` and the manifest's `budget` counts it.
- `user-invocable` says whether the user can type the skill as a command (38 of 58 in getfatday/skills).
- `paths` is a path trigger: the skill applies when the agent touches a matching file (1 of 60, the TypeScript rules).
- `icon` and `color` style the skill in a harness menu (1 of 60).

A skill may hold keys the kind does not declare, so the kind does not list `field-unknown`. The owner chose this on 2026-12-18, after the kind failed 49 of 496 skills in github/awesome-copilot at b90a917 on keys it did not declare: `license` in 28, `compatibility` in 17 and `argument-hint` in 11. The first two are Agent Skills keys, and the third a harness key. The cost is that a misspelled `disable-model-invocation` passes, and leaves a skill visible.

`allowed-tools`, which limits the tools the skill may use, is one of those undeclared keys, because real skills write it two ways. The Agent Skills format writes one space-separated string, and awesome-copilot's contributor checklist asks for that form. 5 of the 12 awesome-copilot skills that set the key write one string. The other 7, and 24 of 24 in getfatday/skills, write a YAML list. A field has one type, so declaring either form would fail the other.

The bundle is `scripts/` and `references/` beside `SKILL.md`. Each path the body names through one of them must resolve inside the folder. The document plugin's templates are copied into a host without its plugin-only skills, and three of them name references that are not in their own bundle.

## Fields

| name | type | required |
|---|---|---|
| name | string | yes |
| description | string | yes |
| disable-model-invocation | bool | no |
| user-invocable | bool | no |
| paths | list | no |
| icon | string | no |
| color | string | no |

## Scoped

| operation | runs | why |
|---|---|---|
| edit | skills/workflow/playbooks/authoring-a-skill.md | the same steps hold for a change, and a change of spelling takes only two of them |
