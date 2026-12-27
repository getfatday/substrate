Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/multi-phase-plan.md`, which writes this file. The steps below hold the file to its kind.

# Create a goal

What an owner asked for as a bill of materials: each part, what it needs first, where it lands, and the proof that it got there.

1. Name the file: `docs/goals/<slug>.md` by default, or wherever the repository keeps its goals. A host binds `docs/goals/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   type: goal
   status: open
   ---

   # <The goal, in a few words>

   ## Parts

   <One row for each part the owner asked for, the costly and the vague ones too. Never leave one out, or call it later, on your own judgment.>

   | # | Part | Needs | Lands at | Proof |
   |---|---|---|---|---|
   | 1 | <one thing the owner asked for> | <numbers of parts that come first, a link, or `answer: <question>`; else empty> | <where it has to end up> | <a link to it there, once it is> |
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as goal <file>` and fix each line it prints.

## Fields

| field | required | value | holds |
|---|---|---|---|
| status | yes | one of `open`, `delivered` | Whether every part has landed. Starts at `open`. Change it only through `transition.md`. |

## Sections

| section | required | holds |
|---|---|---|
| Parts | yes | A table, a row for each part: `#`, `Part`, `Needs`, `Lands at` and `Proof`. |
