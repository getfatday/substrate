---
name: principle
description: One rule and the moment it applies. A principle is a hidden skill, so it extends skill.
why: "One name stands for one whole rule that the agent has read, so a few words steer the work."
extends: skill
triggers: [principle]
rules: [link-unresolved, frontmatter-yaml]
---

# Principle

A principle is one rule an agent applies when its trigger fires. In the workflow library 0.15.51 each of the 24 principles is a skill folder named `principle-<title>`. Its description opens with the trigger ("Apply when ..."), and it is hidden from the model (`disable-model-invocation: true` on 24 of 24). No principle has an H2 section, so the kind requires none.

The group a principle belongs to lives in the router's index, not in the principle, so it is not a field here.

`cites` holds the skills a principle names in its body, in either form the library uses: a relative link to a sibling's `SKILL.md`, or a skill name in bold followed by the word skill. Each must name a skill or a principle. A principle copied into a host without the skill it cites fails `link-unresolved`.

## Fields

| name | type | source | pattern | target |
|---|---|---|---|---|
| cites | links | body | `(?:\]\(\.\./\|\*\*)([\w-]+)(?:/SKILL\.md\)\|\*\* skill\b)` | skill |
