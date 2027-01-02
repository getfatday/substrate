---
name: command
description: A slash command. A thin router that hands the user's arguments to a skill.
why: "A command that hands over to a skill that is not there should fail before someone types it."
rules: [field-required, field-type, field-unknown, link-unresolved, frontmatter-yaml]
---

# Command

A slash command is a markdown file the user runs by typing its name. It is one sort of command, and `parts --words command` says what a command is in general. Measured on 2026-12-18, every command in getfatday/skills has `description` (16 of 16), and most have `argument-hint` (13 of 16) and `allowed-tools` (16 of 16). `name` is optional (11 of 16).

`argument-hint` is the text a harness shows after the command name, so it must be a string. A hint written as `[movies|shows|box-office]` without quotes reads as a one-item list in YAML, and fails `field-type`.

`routes-to` holds the skills the body hands off to, written as ``Route to `skills/<name>/SKILL.md` ``, as every document-plugin command does. Each must name an existing skill.

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| name | string | no | frontmatter | | |
| description | string | yes | frontmatter | | |
| argument-hint | string | no | frontmatter | | |
| allowed-tools | list | no | frontmatter | | |
| routes-to | links | no | body | `[Rr]oute to \x60skills/([\w-]+)/SKILL\.md\x60` | skill |
