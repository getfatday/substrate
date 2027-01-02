---
name: agent-record
description: "The agents a run started, one row each time an agent's state changes: its id, its task, its state and how long to wait before it counts as stuck."
why: "The session that started the agents can die, and they must still be found from outside it."
format: tsv
rules: [field-required, field-type, field-unknown]
triggers: ["agent-record", "agents.tsv"]
---

# Agent record

Autopilot keeps the record in the root agent's store, beside its decision log, and whoever starts an agent adds its row. A parent can die, so the root reads the file to find each agent, and the hourly audit counts one as stuck when it shows nothing new past its `stuck-after`. Several agents write to one file, so a change of state is a new row and the last row for an id is the current one. A row that `check` refuses is corrected in place. No rule checks that order, or that every agent has a row. It stays out of git by default, and `check` reads the working tree, so a gitignored record is checked too.

A host binds `**/agents.tsv` to it by default (D151), and `python3 .substrate/substrate check --as agent-record <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `agent-record/create.md`
- Edit one: `agent-record/edit.md`

## Fields

Each row is a column of the file, in order, and the file's first row names them exactly.

| name | type | required | pattern | values |
|---|---|---|---|---|
| id | string | yes | | |
| task | string | yes | | |
| state | enum | yes | | running, waiting, done, replaced, stopped |
| stuck-after | string | yes | [1-9][0-9]*[mh] | |
