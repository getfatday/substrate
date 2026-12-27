Follow `.substrate/library/workflow.claude-code/skills/create-verification-skill/SKILL.md`, which writes this file. The steps below hold the file to its kind.

# Create a feature map

One user-facing feature of an app: what it does, how a user reaches it, how to drive it, and its traps.

1. Name the file: `features/<feature>.md` in the verification skill's folder, such as `.claude/skills/verify-<app>/features/search.md`, listed in the `README.md` beside it. A host binds `.claude/skills/verify-*/features/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value. Add no `##` heading the Sections table does not list. Keep the sections in the order the table lists them.

   ```markdown
   # <Feature map>

   ## Sub-features

   <A short id for each behavior, with one line on what it does.>

   ## How to get to it (user POV)

   <Every way a user reaches the feature.>

   ## Driving it

   <The harness, named on the first line, such as `Harness: control-notes`. Then the preconditions, and each user action with its exact command and the result to see.>

   ## Gotchas

   <The traps that waste a verification run or make it prove nothing.>
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as feature-map <file>` and fix each line it prints.

## Sections

| section | required | holds |
|---|---|---|
| Sub-features | yes | A short id for each behavior, with one line on what it does. |
| How to get to it (user POV) | yes | Every way a user reaches the feature. |
| Driving it | yes | The harness, named on the first line, such as `Harness: control-notes`. Then the preconditions, and each user action with its exact command and the result to see. |
| Gotchas | yes | The traps that waste a verification run or make it prove nothing. |
