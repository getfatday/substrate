Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/authoring-a-skill.md`, which writes this file. The steps below hold the file to its kind.

# Create an agent

A subagent persona. It names its model, its tools and the skills it reads before any work.

1. Name the file: `.claude/agents/<name>.md`, with the `name` from its frontmatter. A host binds `.claude/agents/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   name: "<name>"
   description: "<description>"
   ---

   # <Agent>
   ```

3. Run `python3 .substrate/substrate check --as agent <file>` and fix each line it prints.
4. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.

## Fields

| field | required | value |
|---|---|---|
| name | yes | text |
| description | yes | text |
| is_background | no | true or false |
| tools | no | a list |
| skills | no | a list of skill records |
| reads | no | a skill, matching `Read the \x60([\w-]+)\x60 skill's \x60SKILL\.md\x60` |
