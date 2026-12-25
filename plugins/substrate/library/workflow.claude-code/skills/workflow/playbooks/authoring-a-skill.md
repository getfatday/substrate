### Authoring or modifying a skill

**You own the skill's voice.**

1. When the kinds index, `.substrate/index.md`, lists a `skill` kind, start there: its `create.md` says what a skill in this repository holds and where it goes. Otherwise use the **skill-creator** skill (Anthropic's skill for authoring SKILL.md files, from the `anthropic-skills` plugin). When the session lists no `skill-creator`, write the skill to Claude Code's skill format yourself: a folder under `.claude/skills/` whose `SKILL.md` frontmatter holds `name` and a one-line `description`.
2. Validate the skill: frontmatter has `name` and `description`, referenced files exist, cross-skill links resolve. With a `skill` kind, `substrate check` on the file is that validation, and the step ends when it passes.
3. Test cases if structural. Skip if subjective.
4. Run **Opening a PR**.

When in doubt, delete. Keep only prose that changes a decision. Tell it to do the thing and skip the reason. Explain only when the rule is confusing without one. Match tone to scope. Point at structural sources (types, READMEs, config) per the **encode-lessons-in-structure** principle skill. Delegate to other skills by path. Don't restate. A workflow you keep hitting but isn't captured → propose a new skill.

**Reply:** summary of the skill, key design decisions, validation notes.
