Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/autopilot-full.md`, which writes this file. The steps below hold the file to its kind.

# Create an agent record

The agents a run started, one row each time an agent's state changes: its id, its task, its state and how long to wait before it counts as stuck.

1. Name the file: `agents.tsv` in the root agent's store, beside its decision log, kept out of git. A host binds `**/agents.tsv` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write its first row from this template, the header, exactly as it stands. Then write one row per record, one tab between cells, and no tab or line break inside a cell.

   ```tsv
   id	task	state	stuck-after
   ```

3. Run `python3 .substrate/substrate check --as agent-record <file>` and fix each line it prints.

## Columns

| column | required | value | holds |
|---|---|---|---|
| id | yes | text | The agent's id, the one a message or a stop takes. |
| task | yes | text | What the agent was started to do, one line, with its PR or branch. |
| state | yes | one of `running`, `waiting`, `done`, `replaced`, `stopped` | Running, waiting on the root or the operator, done, replaced after it got stuck, or stopped by the operator. The word alone: a note goes in `task`. |
| stuck-after | yes | text, matching `[1-9][0-9]*[mh]` | How long it may show nothing new before it counts as stuck, in minutes or hours, such as `30m`. Take it from past runs of its kind, or guess. An agent that is done or stopped keeps its last one. |
