Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/authoring-a-skill.md`, which writes this file. The steps below hold the file to its kind.

# Create a prompt

A prompt kept in a file, which a program or a person hands to an agent as its whole task.

1. Name the file: `prompts/<slug>.md` by default, or wherever the repository keeps its prompts. A host binds `prompts/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   <The job, and what to hand back.>
   ```

3. Run `python3 .substrate/substrate check --as prompt <file>` and fix each line it prints.
4. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.
