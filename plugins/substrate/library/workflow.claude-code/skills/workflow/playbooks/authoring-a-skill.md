### Authoring or modifying a skill

**You own the skill's voice, and whether it changes what an agent does.**

This playbook is for every text that agents follow: a skill, a playbook, a principle, a rule in the project's instructions. "Skill" below means any of them. For an edit that changes no meaning, such as spelling or a moved link, run only steps 4 and 6.

1. Look for a check first, per the **encode-lessons-in-structure** principle skill. When a test, a type or a lint can catch the mistake, build it and show that it fails on the mistake. It needs no trial. The skill covers only what a check cannot catch. When nothing is left, go to step 6.
2. Watch an agent do the job without the skill. Give two fresh subagents a job the skill is for, each in its own copy of the repository. The prompt is what the user would type, and nothing else: no `worker.md` line, no mention of the skill or of what you look for. Read what they made, write down what went wrong, and remove the copies. What the user told you counts as a lead, not as a failure you saw. When nothing goes wrong, write no skill. Show the user the runs and ask for a case where it did go wrong.
3. Write the rest. When the kinds index, `.substrate/index.md`, lists a `skill` kind, start there: its `create.md` says what a skill in this repository holds and where it goes. Otherwise use the **skill-creator** skill (Anthropic's skill for authoring SKILL.md files, from the `anthropic-skills` plugin). When the session lists no `skill-creator`, write the skill to Claude Code's skill format yourself: a folder under `.claude/skills/` whose `SKILL.md` frontmatter holds `name` and a one-line `description`. Each line answers a failure from step 2 or holds a decision only the user could make. Cut every other line.
4. Validate the skill: frontmatter has `name` and `description`, referenced files exist, cross-skill links resolve. With a `skill` kind, `substrate check` on the file is that validation, and the step ends when it passes.
5. Give the same jobs to fresh subagents, with one line added: the path of the skill to follow. Read what they made, not what they say about it. A failure from step 2 that is still there means the line for it does not work, so change that line or take it out. After any change, run the jobs again. After two rounds, stop and say what still fails.
6. Run **Opening a PR**. The body says what went wrong before and what the runs did after.

When in doubt, delete. Keep only prose that changes a decision. Tell it to do the thing and skip the reason. Explain only when the rule is confusing without one. Match tone to scope. Point at structural sources (types, READMEs, config) per the **encode-lessons-in-structure** principle skill. Delegate to other skills by path. Don't restate. A workflow you keep hitting but isn't captured → propose a new skill.

**Reply:** what went wrong without the skill, what the runs did with it, key design decisions, validation notes.
