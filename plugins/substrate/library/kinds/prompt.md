---
name: prompt
description: A prompt kept in a file, which a program or a person hands to an agent as its whole task.
why: "A change to it shows in review, and it can be tried before it is used."
rules: [frontmatter-yaml]
triggers: [prompt]
---

# Prompt

A prompt is a text that starts an agent's work: the kickoff of a subagent, or what a script sends. It sits in a file of its own, so a change to it shows in review and can be tried before it is used.

It requires no field and no heading. What hands it over sends the file as it stands, so each line in it is one the agent reads. A host may give its prompts frontmatter for the tool that runs them, so the kind refuses no key.

## Scoped

| operation | runs | why |
|---|---|---|
| edit | skills/workflow/playbooks/authoring-a-skill.md | the same steps hold for a change, and a change of spelling takes only two of them |
