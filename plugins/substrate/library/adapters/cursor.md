---
name: cursor
description: How Cursor runs the workflow library. The library is written in Cursor's names, so the adapter maps none, and Cursor's docs give it every capability the playbooks' steps need.
harness: Cursor
skills: .cursor/skills
---

# Cursor

The workflow library is written for Cursor, in Cursor's names, so this adapter maps no name, and the render of each file is the file. Each capability below comes from Cursor's public docs, fetched on 2026-12-18. Each `cursor.com/docs/<page>` URL now redirects to `docs.grok.com/build/agents-window/<page>`, where the product is called Grok Build. Its Agents Window, the editor surface those redirects lead to, keeps the library's names: the `.cursor/` folders, the `Task` tool, a subagent's `is_background` field and the `/loop` skill.

No Cursor session ran. Every row is the docs' word, marked "documented, not run". `docs/research/adapter.md` says what that leaves unproven.

Substrate offers this integration and has not yet implemented it (D148 in `docs/parity/decisions.md`): its install says so, and no test claims a Cursor session runs the render. Three of the library's Cursor-only terms are Claude Code's since D149: a separate session for a Project worker, Claude Code's plan mode for Cursor's Plan Mode, and no clause on Cursor's built-in babysit skill. This adapter maps none of them back. The Grok Bot that make-bot-ui wakes stays in the library for this integration (D150), untested.

A row that says `yes` still gives a skip line, as the Claude Code adapter's rows do, so a render with `--without` can show a session with that capability off.

## Capabilities

| capability | has | skip | evidence | source | fetched | checked |
|---|---|---|---|---|---|---|
| subagents | yes | This session cannot start subagents, so do the step's work here and review it as a separate pass | "Subagents are specialized AI assistants that Grok Build's agent can delegate tasks to", each in its own context window. A custom subagent is a file in `.cursor/agents/` with `name`, `description`, `model`, `readonly` and `is_background` fields. | https://docs.grok.com/build/agents-window/subagents, from https://cursor.com/docs/subagents | 2026-12-18 | documented, not run |
| worktree-isolation | yes | This session cannot give a worker its own worktree, so give each worker files no other worker writes | Asked for isolation, "each subagent runs in its own copy of the project": a Git worktree on the same machine, or a cloud subagent on its own VM and branch. A whole agent can run in a worktree, set up by `.cursor/worktrees.json`. | https://docs.grok.com/build/agents-window/subagents and https://docs.grok.com/build/agents-window/configuration/worktrees | 2026-12-18 | documented, not run |
| multi-agent-workflows | yes | This session cannot fan out agents, so run the lanes one at a time and keep each lane's result apart | "Agent sends multiple Task tool calls in a single message, so subagents run simultaneously." `/multitask` runs async subagents in parallel. | https://docs.grok.com/build/agents-window/subagents and https://docs.grok.com/build/agents-window/help/ai-features/multi-agent | 2026-12-18 | documented, not run |
| hooks | yes | This session runs no hooks, so run by hand the check the hook would run | `.cursor/hooks.json` runs scripts on events such as `preToolUse` and `beforeShellExecution`, and exit code 2 blocks the action. | https://docs.grok.com/build/agents-window/hooks | 2026-12-18 | documented, not run |
| model-selection | yes | This session runs every agent on its own model, so leave `model` unset | A subagent's `model` is `inherit` or a model ID, with options such as `claude-opus-5[effort=high]`, and "the parent agent can name a model when it launches a subagent". | https://docs.grok.com/build/agents-window/subagents | 2026-12-18 | documented, not run |
| scheduled-tasks | yes | This session cannot schedule a prompt, so check again by hand at each point the step names | The built-in `/loop` skill "runs a prompt or skill repeatedly at a specified interval". | https://docs.grok.com/build/agents-window/skills and https://docs.grok.com/build/agents-window/agent/overview | 2026-12-18 | documented, not run |
| automations | yes | This session cannot create Cursor Automations, so leave a placeholder for anything a later step needs from this one, such as a URL or a key, and name it here | "Grok Build Automations run cloud agents in the background, either on a schedule or in response to events", and the built-in `/automate` skill creates one. | https://docs.grok.com/build/agents-window/cloud-agent/automations and https://docs.grok.com/build/agents-window/skills | 2026-12-18 | documented, not run |
| review-bot | yes | This session cannot reach Bugbot, so triage its comments on the PR as ordinary review threads | Bugbot "reviews pull requests and identifies bugs", runs on each PR update or on a `bugbot run` comment, and is configured in Automations. | https://docs.grok.com/build/agents-window/bugbot | 2026-12-18 | documented, not run |

## Abilities

None yet. Each row says what stands in the way, from Cursor's public docs, fetched on 2027-01-02. Nobody ran it for this.

| ability | of | runs | note |
|---|---|---|---|
| start | agent | | On this machine `grok -p` runs an agent until it ends, and no command leaves one running. Cursor's cloud API starts agents on Cursor's machines, with a key of its own. It is not tried here, so it is not offered |
| send | agent | | No command gives a prompt to an agent that runs on this machine. `grok -r SESSION -p` goes on with one that has ended. Cursor's cloud API can send to a cloud agent, and is not tried here |
| stop | agent | | No command stops an agent that runs on this machine. Cursor's cloud API can cancel the run of a cloud agent, and is not tried here |
| get | agent | | No command says how an agent on this machine is. Cursor's cloud API says it of a cloud agent, and is not tried here |

## Names

None. The library's text is the text Cursor reads.
