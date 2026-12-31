---
name: automate-me
description: "Use for \"automate me\", \"automate team\", \"create/update/refresh my -mode skill\", \"turn/capture my preferences or working style into a skill\", or wanting agents to follow how the user or their team works. Drafts or revises a -mode skill for one person or a team via skill-creator + unslop, optionally pulling fresh evidence from recent transcripts and reviews."
disable-model-invocation: true
---

# Automate me

A guided flow for turning the working conventions of one person or a team into a skill agents will follow. The output is one `-mode` skill tailored to them (e.g. `jay-mode`, `payments-mode`).

This skill orchestrates three others: an inline mining pass (see step 1), the `skill-creator` skill (authoring, from the `anthropic-skills` plugin), and the **unslop** skill (prose discipline). It sequences them. It doesn't replace them.

## Whose habits

Settle this first. It's one person, the user, unless the request names a team ("automate team", "how we work"). The flow is the same for both. Only these words change meaning:

| Word | One person | A team |
|---|---|---|
| Members | the user | the people who work in this repository, as the request or its history names them |
| Handle | the user's first name or chosen identifier | the team's name |
| History | the user's own chats in this workspace | what each member left in the repository for the others to read: review comments, pull requests, commits, and a committed `-mode` skill. The user's own chats in this workspace count for the user |
| Slice | a stretch of time | one member |
| Approval | the user's yes, in chat | each member's, on the pull request |

Never read another member's chats or home folder, even when you can open them.

## Flow

### 0. Check for an existing skill

Look recursively for `.claude/skills/**/*-mode/SKILL.md` and `~/.claude/skills/*-mode/SKILL.md` matching the handle. Mode skills can live in a personal category directory (`.claude/skills/<handle>/`), not only at the top level. If one exists, confirm intent with `AskUserQuestion` (unless they already said "update my skill" or similar):

- Update the existing skill (default for repeat runs)
- Start fresh (rare, ask why before doing it)

Update mode changes the rest of the flow:
- Step 1 mines only history since the skill was last edited (`git log -1 --format=%cI <path>`).
- Step 2 asks what's changed or missing, not what to capture from zero.
- Step 4 edits the existing file in place. Preserve sections the user hasn't contradicted. Revise ones with new evidence. Add new sections only for genuinely new rules.

### 1. Mine their history

For chats, locate the active workspace's transcripts before fanning out. This workspace's transcripts are in its folder in `~/.claude/projects/`, named for the workspace path with each `/` and `.` changed to `-`. Use only that folder. Don't glob across `~/.claude/projects/*/`. That crosses workspace boundaries and reads private chats from unrelated projects.

Survey the recent history within that scope for recurring patterns. Run multiple parallel subagents across slices of history (e.g. last 2-4 weeks, split into 3 slices so each has enough material, or one slice for each member of a team). Pick each subagent's reasoning level for the job, per the Subagents section of the **workflow** skill. Each slice mining subagent reads only the history the parent points it to, looks for the signals below, and returns a short structured list of patterns it saw with evidence pointers. Default signals worth hunting:

- Response preferences (length, tone, format, "dumb it down" corrections)
- Delegation habits (subagents, models, specialized workflows, parallelism)
- Verification posture (what "done" means, unit tests vs live repro, reviewers)
- Code and prose discipline (style, principles cited, lint/format tools)
- Process conventions (worktrees, commits, PRs, review/merge tooling)
- Meta preferences (fixing skills mid-task, proposing new ones)

Cross-check across slices before elevating a signal. Patterns seen in 2+ slices are high-confidence. Lone signals are weak and usually get dropped. When slices contradict each other, one person's later slice wins. In a team nobody's wins: leave the rule out and keep the question for the pull request.

### 2. Ask the user directly

Mining misses intent that hasn't come up yet. Use the `AskUserQuestion` tool (structured multi-choice) rather than asking the user to type from scratch.

Shape: one or two questions with 4-6 options each, `allow_multiple: true` for category questions. Start broad ("Which areas matter most?"), then follow up on selected areas with specific options. After the structured rounds, one free-form chat question catches anything the options missed. In a team, the user answers for themselves, and the others answer on the pull request.

Don't dump 20 questions.

### 3. Cluster findings

Group the combined signals into sections. Common ones (use only what applies):

- **Response style**: length, tone, format.
- **Autonomy**: how much to do without asking, MCP tool use.
- **Understand first**: which skills to reach for when scoping or investigating a change.
- **Subagents**: default, parallelism, model-to-task, specialized workflows.
- **Prose / code discipline**: principles, lint tools, style guides.
- **Review and verify**: repro posture, verification skills, live-testing tools.
- **Process**: git worktrees, commits, PRs, review/merge tooling.
- **Skills**: skill-authoring habits, fix-the-skill-first, proposing new skills.

The **workflow** skill shows the shape. Read it for granularity. Don't copy its content. The user's rules are not the same as workflow's.

### 4. Draft the skill

Use the `skill-creator` skill to author the skill. When the session lists no `skill-creator`, write the SKILL.md yourself to Claude Code's skill format: `name` and a one-line `description` in its frontmatter. Placement:

- Path: preserve an existing mode skill's category. For a new mode, use `.claude/skills/<handle>/<handle>-mode/SKILL.md` when the repo has an established personal category for that handle. Otherwise default to `.claude/skills/<handle>-mode/SKILL.md` in the project (or `~/.claude/skills/<handle>-mode/` if the user prefers a personal skill). A team's skill always goes in the project.
- Frontmatter `description`: trigger on the handle + `/<handle>-mode` + "work in their style", not on generic keywords like "write code" or "review PR".
- Frontmatter formatting: follow Claude Code's skill frontmatter rules. Keep `description` as one YAML scalar. Quote it or use `description: >-` with indented continuation lines when punctuation or wrapping requires it.
- Frontmatter `disable-model-invocation: true` by default. Opt out only if the user explicitly wants their mode to apply on every turn.

### 5. Iterate on prose

Apply the **unslop** skill and `skill-creator`'s writing guidelines to every line. Read **unslop** at `../unslop/SKILL.md` from this file, since the `Skill` tool refuses it.

Show the draft to the user and take feedback. Expect multiple iterations. Cut ruthlessly. A mode skill is not a manual.

### 6. Land it

Work in a worktree off main. Commit and open a PR. Don't push to main directly. Once the PR is open, settle the worktree, per **Settle each copy** in `../workflow/SKILL.md`.

For a team, the pull request lists each rule with the members who showed it and where, then each question they disagree on. Point to a chat without quoting it. Ask every member for a review, and leave the pull request open until each has approved.

## Guardrails

- **Don't overfit to one conversation.** A preference stated once and contradicted another time is noise. Require multiple instances before codifying it.
- **Don't be clever.** Restating other skills' contents, inventing metaphors, or writing "poetic" prose for an agent reader is cost without benefit. Keep it operational.
- **Reference, don't inline.** Other skills the user relies on should appear as path references, not pasted excerpts. Same for any principle docs they maintain elsewhere.
- **Keep sections minimal.** Only add a section if the user has a specific, non-default rule there. "Communicate clearly" is not a section. "Short paragraphs. Tables when comparing options. Bullets only when items are genuinely parallel." is.
- **Name conventions generic.** Use "the user" or "the human" in imperatives, not the author's first name.
- **Don't force symmetry.** If a user has no process rules worth writing down, skip the Process section entirely.

## Evaluation

A `-mode` skill is subjective output. A `skill-creator`-style test/iterate benchmark loop isn't useful here. Vibe-check with the user: does it read like them? Did it miss anything? Then ship.

Run a description-optimization loop only if the skill's trigger accuracy turns out to be a problem in practice.

## When not to use

- User wants a task-specific skill (not working conventions): `skill-creator` alone, or a SKILL.md written to Claude Code's skill format when the session lists none, no mining required.
- User wants to capture one narrow workflow (e.g. "how I write commit messages"). That's a regular skill, not a mode skill.

