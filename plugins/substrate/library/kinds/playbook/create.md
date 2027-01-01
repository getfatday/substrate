Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/authoring-a-skill.md`, which writes this file. The steps below hold the file to its kind.

# Create a playbook

An entry playbook. It names the outcome its runner owns and ends with what the reply must hold.

1. Name the file: `docs/playbooks/<slug>.md` by default, or wherever the repository keeps its playbooks. A host binds `docs/playbooks/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   # <What the playbook is for>

   **You own <the outcome that whoever runs this answers for>.**

   1. <The first step.>

   **Reply:** <what the final reply must hold.>
   ```

3. Run `python3 .substrate/substrate check --as playbook <file>` and fix each line it prints.
4. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.

## Fields

| field | required | value |
|---|---|---|
| owner | yes | text, matching `^\*\*(You own .+?)\*\*` |
| reply | yes | text, matching `^\*\*Reply:\*\* (.+)$` |
