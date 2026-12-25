---
name: codex
description: How OpenAI's Codex would run the workflow library, from Codex's public docs. Documented, not run, and the library's manifest does not target it.
harness: Codex
skills: .agents/skills
---

# Codex

This adapter starts as the Cursor one did: a capability table built from Codex's public docs, fetched on 2026-12-20. Each `developers.openai.com/codex/...` page now redirects to `learn.chatgpt.com/docs/...`, and the rows cite the page the redirect lands on. A capability is `yes` only where the docs say a Codex CLI session has it. Where only the ChatGPT desktop app or the web has it, the row says `no` for a CLI session and names the app's feature as the equivalent.

No Codex session ran. Every row is the docs' word, marked "documented, not run". The library's manifest does not name this adapter in `targets`, so the library renders nothing for Codex, and its Names table is empty: Codex's names for the library's Cursor names, such as `.agents/skills/` for `.cursor/skills/` and `AGENTS.md` for `.cursor/rules/`, become rows when a Codex session can run them. A host's manifest may target it all the same: each kind's skill then gets a copy in `.agents/skills/`, the folder Codex's docs say it reads a project's skills from (decision D102), since a kind's skill names no harness tool.

A row that says `yes` still gives a skip line, as the other adapters' rows do, so a render with `--without` can show a session with that capability off.

## Capabilities

| capability | has | skip | evidence | source | fetched | checked |
|---|---|---|---|---|---|---|
| subagents | yes | This session cannot start subagents, so do the step's work here and review it as a separate pass | A subagent is "a delegated agent that Codex starts to handle a specific task". A custom agent is a TOML file in `.codex/agents/` or `~/.codex/agents/` with `name`, `description` and `developer_instructions`, and the user asks for one directly or a skill's instructions request it. | https://learn.chatgpt.com/docs/agent-configuration/subagents | 2026-12-20 | documented, not run |
| worktree-isolation | no | This session cannot give a worker its own worktree, so give each worker files no other worker writes | "Subagents inherit your current sandbox policy", and the subagents page names no worktree per subagent. The desktop app runs a whole chat in a managed Git worktree, and the CLI's `/worktree` "start[s] or continue[s] a chat in a managed Git worktree", one chat per worktree. | https://learn.chatgpt.com/docs/agent-configuration/subagents, https://learn.chatgpt.com/docs/environments/git-worktrees.md and https://learn.chatgpt.com/docs/developer-commands.md?surface=cli | 2026-12-20 | documented, not run |
| multi-agent-workflows | yes | This session cannot fan out agents, so run the lanes one at a time and keep each lane's result apart | "Ask for subagents or parallel agent work directly." `agents.max_concurrent_threads_per_session` caps the threads open at once, and Codex "waits until all requested results are available, then returns a consolidated response". | https://learn.chatgpt.com/docs/agent-configuration/subagents | 2026-12-20 | documented, not run |
| hooks | yes | This session runs no hooks, so run by hand the check the hook would run | `hooks.json` in `~/.codex/` or a trusted project's `.codex/`, or `[hooks]` in `config.toml`, on events such as `SessionStart`, `PreToolUse` and `PostToolUse`. A `PreToolUse` hook blocks with exit code 2 and its reason on stderr, or with `permissionDecision: "deny"`. A hook runs only once it is trusted in `/hooks`. | https://learn.chatgpt.com/docs/hooks | 2026-12-20 | documented, not run |
| model-selection | yes | This session runs every agent on its own model, so leave `model` unset | A custom agent file sets `model` and `model_reasoning_effort`, and "the value in the file takes precedence". With neither set, "the subagent inherits the parent agent's model and reasoning effort". | https://learn.chatgpt.com/docs/agent-configuration/subagents | 2026-12-20 | documented, not run |
| scheduled-tasks | no | This session cannot schedule a prompt, so check again by hand at each point the step names | "Codex CLI doesn't provide the Scheduled management interface." Scheduled tasks run from the ChatGPT desktop app, in the project folder or a background worktree, and from the web, and the slash commands list no `/loop`. | https://learn.chatgpt.com/docs/automations.md and https://learn.chatgpt.com/docs/developer-commands.md?surface=cli | 2026-12-20 | documented, not run |
| automations | no | This session cannot schedule a prompt or wake on an event, so leave a placeholder for anything a later step needs from this one, such as a URL or a key, and name it here | A scheduled task can also run "when a supported Gmail, Slack, or GitHub event occurs", on ChatGPT web and mobile only, "not the desktop app, CLI, or IDE extension". | https://learn.chatgpt.com/docs/automations.md | 2026-12-20 | documented, not run |
| review-bot | yes | This session cannot reach a review bot, so triage its comments on the PR as ordinary review threads | Codex Code Review reviews a GitHub pull request on `@codex review`, with review rules in `AGENTS.md`, and `/review` or `codex review` reviews the working tree. | https://learn.chatgpt.com/docs/third-party/github.md and https://learn.chatgpt.com/docs/developer-commands.md?surface=cli | 2026-12-20 | documented, not run |

## Equivalents

Each Cursor-only feature the library names, and what Codex's docs offer in its place. None was run.

| feature | equivalent | source | checked |
|---|---|---|---|
| Automations, routines and `SendToUser` | scheduled tasks in the ChatGPT desktop app or the web, and their GitHub, Slack and Gmail event triggers on the web; none in the CLI | https://learn.chatgpt.com/docs/automations.md | documented, not run |
| Bugbot | Codex Code Review on a GitHub pull request (`@codex review`), and `/review` on the working tree | https://learn.chatgpt.com/docs/third-party/github.md | documented, not run |
| `/deslop` from `cursor-team-kit` | no bundled cleanup skill is documented; `/review` reviews the working tree, and a skill in `.agents/skills/` can hold the pass | https://learn.chatgpt.com/docs/developer-commands.md?surface=cli and https://learn.chatgpt.com/docs/build-skills.md | documented, not run |
| `control-ui` and `control-cli` | no bundled skill is documented; a skill in `.agents/skills/` can drive Playwright | https://learn.chatgpt.com/docs/build-skills.md | documented, not run |
| `create-skill` | the bundled `skill-creator` skill, run as `$skill-creator`, "Bundled with Codex by OpenAI" and enabled by default | https://learn.chatgpt.com/docs/build-skills.md | documented, not run |
| Cursor cloud agents | Codex Cloud tasks, which run "in ChatGPT's hosted environment", and a chat in a managed worktree (`/worktree`) | https://learn.chatgpt.com/docs/cloud.md and https://learn.chatgpt.com/docs/environments/git-worktrees.md | documented, not run |
| Custom Modes and `.mdc` rules | `AGENTS.md`, in `~/.codex/` and in the repository, where "files closer to the working directory take precedence" | https://learn.chatgpt.com/docs/customization/overview | documented, not run |
| `.cursor/skills/` | `.agents/skills/` in the repository, `~/.agents/skills/` for the user | https://learn.chatgpt.com/docs/build-skills.md | documented, not run |

## Names

None yet. The library's manifest does not target this adapter, so the library renders nothing for Codex. A kind's skill needs no row: it reaches `.agents/skills/` as written.
