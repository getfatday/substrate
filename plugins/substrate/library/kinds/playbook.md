---
name: playbook
description: An entry playbook. It names the outcome its runner owns and ends with what the reply must hold.
why: "Only habit held playbooks to their form, and one had no owner line and another did not say what to reply."
role: entry
triggers: [playbook]
rules: [field-required]
---

# Playbook

A playbook is the procedure an agent runs for one kind of task. The workflow library's playbooks carry no frontmatter (0 of 22), so their fields come from two body lines.

- The owner line is a bold sentence that opens with `You own` and says what the runner is accountable for (19 of 22).
- The reply spec is a bold `Reply:` label followed by what the final reply must hold (20 of 22).

Two of the three files without an owner line are deliberate, and each has its own kind. A procedure is called by other playbooks, so it owns no outcome and gives no reply. An overlay changes another playbook and reads what it lacks from the playbook it extends. The third, worktree-cleanup, is a real gap, and so is the missing reply spec in babysit. Both gaps are in workflow library 0.15.51, and the frozen snapshot keeps them, so a check of it still reports both pairs. Change records 0001 and 0002 closed them in the working copy, which reports none. The counts above are the snapshot's.

## Fields

| name | type | required | source | pattern |
|---|---|---|---|---|
| owner | string | yes | body | `^\*\*(You own .+?)\*\*` |
| reply | string | yes | body | `^\*\*Reply:\*\* (.+)$` |

## Scoped

| operation | runs | why |
|---|---|---|
| edit | skills/workflow/playbooks/authoring-a-skill.md | the same steps hold for a change, and a change of spelling takes only two of them |
