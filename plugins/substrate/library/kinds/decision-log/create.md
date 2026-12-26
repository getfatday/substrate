Follow `.substrate/library/workflow.claude-code/skills/show-me-your-work/SKILL.md`, which writes this file. The steps below hold the file to its kind.

# Create a decision log

A run's decision trail, one row per decision: when, the phase, what was decided, why, the evidence and the result.

1. Name the file: `decisions.tsv` in the work folder, or `.audit/<task-slug>.tsv` when several efforts run at once, kept out of git. A host binds `**/decisions.tsv` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write its first row from this template, the header, exactly as it stands. Then write one row per record, one tab between cells, and no tab or line break inside a cell.

   ```tsv
   ts	phase	decision	why	evidence	result
   ```

3. Run `python3 .substrate/substrate check --as decision-log <file>` and fix each line it prints.

## Columns

| column | required | value | holds |
|---|---|---|---|
| ts | yes | text, matching `[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z` | When, in ISO 8601 UTC, as the helper stamps it. |
| phase | yes | text | The phase or workstream; `start` opens a run's stretch. |
| decision | yes | text | What was chosen or done, one line. |
| why | yes | text | The reason in plain words. |
| evidence | yes | text | A pointer that proves it: a commit, a PR, a file and line, or an artifact path. |
| result | yes | text | The outcome or the predicate's state. |
