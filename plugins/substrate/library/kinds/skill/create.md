Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/authoring-a-skill.md`, which writes this file. The steps below hold the file to its kind.

# Create a skill

A skill folder. Its SKILL.md names the skill and when it runs, and the folder holds every file the body names.

1. Name the file: `.claude/skills/<name>/SKILL.md`, with the `name` from its frontmatter. A host binds `.claude/skills/*/SKILL.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   name: "<name>"
   description: "<description>"
   ---

   # <Skill>
   ```

3. Run `python3 .substrate/substrate check --as skill <file>` and fix each line it prints.
4. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.

## Fields

| field | required | value |
|---|---|---|
| name | yes | text |
| description | yes | text |
| disable-model-invocation | no | true or false |
| user-invocable | no | true or false |
| paths | no | a list |
| icon | no | text |
| color | no | text |
