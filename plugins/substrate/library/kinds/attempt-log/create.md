Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/hillclimb.md`, which writes this file. The steps below hold the file to its kind.

# Create an attempt log

A hillclimb's attempts, one row each: the hypothesis, the change, the metric before and after, the tests and the verdict.

1. Name the file: `attempts.tsv` in the work folder, gitignored. A host binds `**/attempts.tsv` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write its first row from this template, the header, exactly as it stands. Then write one row per record, one tab between cells, and no tab or line break inside a cell.

   ```tsv
   id	hypothesis	change	before	after	delta	tests	verdict	note
   ```

3. Run `python3 .substrate/substrate check --as attempt-log <file>` and fix each line it prints.

## Columns

| column | required | value | holds |
|---|---|---|---|
| id | yes | text | The attempt's id. |
| hypothesis | no | text | The mechanism the attempt tests. |
| change | no | text | What the attempt changed. |
| before | no | text | The metric before, from the frozen harness. |
| after | no | text | The metric after. |
| delta | no | text | The change in the metric. |
| tests | no | text | The regression gate's result. |
| verdict | yes | one of `kept`, `reverted`, `baseline` | Kept, reverted, or the baseline row. |
| note | no | text | Anything the next attempt should know. |
