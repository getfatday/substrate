---
name: operate
description: Route a task to the workflow library's playbook for it, such as a bug fix, a feature, a refactoring, an investigation or a plan, then run that playbook's steps. Use for /operate, or to start a task the library has a playbook for.
disable-model-invocation: true
---

# Operate

You route the task to one entry of the workflow library, then run that entry. The entry's file is the procedure, so follow its text, not what you remember of it.

The library is rendered for Claude Code: its names are Claude Code's, and a step Claude Code cannot run is one line that says so. A repository that materialized the library holds its own copy, `.substrate/library/workflow.claude-code/` at the repository's root, and that copy wins. Otherwise the library is `../../library/workflow.claude-code/` from this skill's folder. Its routing table is `routes.md` in that folder. It lists every playbook, skill and principle with when to pick it, its path from that folder, and what calls it.

1. Read the routing table, then the skill it names as the playbooks' home. That skill's sections other than Playbooks are the library's rules. They hold for the whole task and its reply, as they do under the library's own router.
2. Pick one entry from the table alone. The table holds each entry's trigger, so do not open files to compare them.
	- Pick the playbook whose `when` fits the task.
	- When the work is large, cross-cutting or unattended, or no playbook fits, pick the skill whose `when` fits it instead.
3. Open the entry's file.
4. Copy the entry's steps into the todo list as the Playbooks section of the playbooks' home says, and run them in order, under those rules.
5. When a step or a rule names a playbook, skill or principle, find its row by name and read its file then. A principle also applies whenever its `when` fires: read its file in full before you apply it.
