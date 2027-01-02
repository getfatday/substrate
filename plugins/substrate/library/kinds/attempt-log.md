---
name: attempt-log
description: "A hillclimb's attempts, one row each: the hypothesis, the change, the metric before and after, the tests and the verdict."
why: "An attempt has a number before it and after it, which a log of decisions has no place for."
format: tsv
rules: [field-required, field-type, field-unknown]
triggers: ["attempt-log", "attempts.tsv"]
---

# Attempt log

Hillclimb step 3 keeps the log, one row per attempt, and reads it before each one. Its columns are hillclimb's own, with no `ts`, so it is a kind of its own beside `decision-log` (D87). It is gitignored, and `check` reads the working tree, so the log is checked though git never holds it.

A host binds `**/attempts.tsv` to it by default (D151), and `python3 .substrate/substrate check --as attempt-log <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `attempt-log/create.md`
- Edit one: `attempt-log/edit.md`

## Fields

Each row is a column of the file, in order, and the file's first row names them exactly.

| name | type | required | values |
|---|---|---|---|
| id | string | yes | |
| hypothesis | string | no | |
| change | string | no | |
| before | string | no | |
| after | string | no | |
| delta | string | no | |
| tests | string | no | |
| verdict | enum | yes | kept, reverted, baseline |
| note | string | no | |

## Scoped

| operation | runs | why |
|---|---|---|
| validate | skills/principle-explain-the-number/SKILL.md | before, after and delta are numbers a verdict trusts |
