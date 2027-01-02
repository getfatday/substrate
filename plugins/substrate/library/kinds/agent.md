---
name: agent
description: A subagent persona. It names its model, its tools and the skills it reads before any work.
why: "An agent told to read a skill that is not there starts without its instructions."
rules: [field-required, field-type, link-unresolved, frontmatter-yaml]
triggers: [agent, subagent]
---

# Agent

An agent is a markdown file a harness loads as a subagent. Every agent measured on 2026-12-18 has `name` and `description` (2 of 2 in the workflow library 0.15.51, 2 of 2 in getfatday/skills).

The other fields are the ones those agents use. `model` and `is_background` set how the harness runs it. `tools` limits what it may call. The skills it must read first come in two forms, both links to a skill.

- `skills` lists them in frontmatter (both getfatday/skills agents).
- `reads` is a body line that opens with ``Read the `<name>` skill's `SKILL.md` `` (one workflow-library agent).

An agent whose first read does not resolve starts without the instructions it depends on, so both fail `link-unresolved`.

An agent may hold keys the kind does not declare, so the kind does not list `field-unknown`. The owner chose this on 2026-12-18, after the kind failed 35 of 229 agents in github/awesome-copilot at b90a917 on harness keys it did not declare: `user-invocable` in 21, `argument-hint` in 20, `disable-model-invocation` in 13 and `mode` in 12.

`model` is one of those undeclared keys, because real agents write it two ways. In awesome-copilot at b90a917, 86 of 229 agents set it: 81 name one model and 5 list several, which its own guide to custom agents describes as a fallback list tried in order. A field has one type, so declaring either form would fail the other.

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| name | string | yes | frontmatter | | |
| description | string | yes | frontmatter | | |
| is_background | bool | no | frontmatter | | |
| tools | list | no | frontmatter | | |
| skills | links | no | frontmatter | | skill |
| reads | link | no | body | `Read the \x60([\w-]+)\x60 skill's \x60SKILL\.md\x60` | skill |

## Scoped

| operation | runs | why |
|---|---|---|
| edit | skills/workflow/playbooks/authoring-a-skill.md | the same steps hold for a change, and a change of spelling takes only two of them |
