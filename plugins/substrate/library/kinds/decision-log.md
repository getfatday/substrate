---
name: decision-log
description: "A run's decisions, one row each: when, the phase, what was decided, why, the evidence and the result."
why: "A person who was away can check each decision and what it rested on."
format: tsv
rules: [field-required, field-type, field-unknown]
triggers: ["decision-log", "decisions.tsv"]
---

# Decision log

show-me-your-work keeps the log, and its helper `scripts/log.sh` appends each row, stamping `ts` and writing the header on first use. figure-it-out's phase list lives in one too (D88), and so does a statechart bug path replayed against the code (D86). The log is append-only by the skill's own rule, which no kind rule checks (D94), and a `start` row opens each run's stretch, which the skill's audit checks. A repeated header row is skipped (D93). It stays out of git by default, and `check` reads the working tree, so a gitignored log is checked too.

A host binds `**/decisions.tsv` to it by default (D151), and `python3 .substrate/substrate check --as decision-log <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `decision-log/create.md`
- Edit one: `decision-log/edit.md`

## Fields

Each row is a column of the file, in order, and the file's first row names them exactly.

| name | type | required | pattern |
|---|---|---|---|
| ts | string | yes | [0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z |
| phase | string | yes | |
| decision | string | yes | |
| why | string | yes | |
| evidence | string | yes | |
| result | string | yes | |

## Scoped

| operation | runs | why |
|---|---|---|
| validate | skills/show-me-your-work/SKILL.md under "Audit the log against the transcript" | no rule can tell which run wrote a row, so the audit checks each run's stretch |
