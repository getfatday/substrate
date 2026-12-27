# Glossary

One name for each thing the skills, playbooks, kinds and checks talk about. Write the term in the `term` column. A word in the `retired` column names the same thing another way, so it stays out of what Substrate ships. `tests/contract/test_vocabulary.py` fails when one comes back, and `evals/baseline/rename_vocabulary.py` rewrites the library to these terms.

A retired word is allowed in two places. One is inside a term of this table, as "brief" sits inside "state brief". The other is a skill's `description:` line from its "Use for" or "Use when" on, where the words are the ones a user types. A skill's name and a file's path keep their own spelling, such as `ketchup` and `eval-result`.

## Terms

| concept | term | kind | retired | note |
|---|---|---|---|---|
| plan | plan | `plan` | `migration plan` | figure-it-out's phase list is not a plan; it stays in its decision log (D88). Upgrade's dry run keeps the heading "Upgrade plan", which the document plugin's upgrade writes too. |
| pr-description | PR description | `pr-description` | | |
| decision-log | decision log | `decision-log` | `decision trail`, `audit trail`, `trail` | show-me-your-work's `decisions.tsv`. |
| attempt-log | attempt log | `attempt-log` | `decision.tsv` | hillclimb's `attempts.tsv`, one row per attempt. Its old name was one letter from `decisions.tsv`. |
| agent-record | agent record | `agent-record` | | autopilot's `agents.tsv`, one row each time an agent's state changes. |
| preregistration | preregistration | `eval-result` | | The kind is `eval-result` because the same file takes the result, in its `Result` section, once the runs are graded. |
| resume-note | resume note | `resume-note` | | `RESUME.md`, which pause-safely writes and session pickup reads. |
| kickoff | kickoff | | `brief` | The prompt that starts a subagent or another session. `worker.md` names it. |
| brief | state brief | | `capsule` | recall's reply. Its first section is the summary. |
| catch-up | catch-up | | | The `ketchup` skill's reply. The skill keeps its name. |
| action-item | action item | | `operator gates`, `review-gated` | A call only the user can make. |
| investigation | investigation | | | how, why and teach each write one. "Explanation" and "write-up" stay plain words. |
| diagnosis | diagnosis | | `reduced finding`, `smoking gun` | What the forensics playbooks hand back. Bug fix calls its cause the root cause. |
| blast-radius-report | blast-radius report | | | |
| benchmark | benchmark | | | |
| baseline | baseline | | | |
| done-predicate | done predicate | | `exit condition`, `stop predicate`, `pass predicate`, `definition of done` | A check that can fail, with a floor on attempts where a lucky early win could end the run. |
| verdict | verdict | | | Each skill keeps its own words, so the graders that read them still match. The table under Verdicts maps them. |
| finding | finding | | `issue one-liners` | "Flag" stays a verb, and the name of a `MUST KILL` flag. |
| swarm-report | swarm report | | | |
| synthesis-note | synthesis note | | | |
| rubric | rubric | | | |
| throughput-checkpoint | throughput checkpoint | | `checkpoint` | The four todo items a code playbook writes. A row in the decision log, a resume note and a check-in with the user are not checkpoints. |
| verification-skill | verification skill | `skill` | `control skill`, `verify skill` | A project skill that drives the app the way a user does. A formal verification skill runs a model checker or a prover instead. |
| feature-map | feature map | `feature-map` | | One file per feature in a verification skill's `features/` folder, and the README that lists them. The kind types each feature's file. |
| coverage-record | coverage record | | | |
| statechart-report | statechart report | | | |
| lesson | lesson | | `learnings` | What reflect, correct and no-prose turn into an edit. |
| rule-table | rule table | | | |
| skill | skill | `skill` | | |
| principle | principle | `principle` | | |
| playbook | playbook | `playbook` | | |
| kind | kind | | | |
| kinds-index | kinds index | | | `.substrate/index.md`. |
| routes-table | routing table | | | `routes.md`. |
| event | event | | | |
| change-record | change record | | | |
| decision-record | decision record | | | One answered question, distinct from a row of a decision log. |
| transcript | transcript | | | Session pickup reads the prior run: its transcript, its branch and its records. |
| models-rule | models rule | | | `~/.claude/rules/substrate-models.md`. A contract test keeps its name before D146 out. |
| prototype | prototype | | | |
| evidence | evidence | | | |
| lint-report | lint report | | | |

## Verdicts

Each skill below keeps the words it writes, since a grader or a user reads them. This table maps each to one of six verdicts: pass, pass with notes, fail, issues, blocked and inconclusive.

| skill | word | verdict |
|---|---|---|
| Shipping playbook | `PASS` | pass |
| Shipping playbook | `PASS+NOTES` | pass with notes |
| Shipping playbook | `FAIL` | fail |
| swarm | `PASS` | pass |
| swarm | `ISSUES` | issues |
| swarm | `BLOCKED` | blocked |
| figure-it-out | VERIFIED | pass |
| figure-it-out | NOT VERIFIED | fail |
| figure-it-out | INCONCLUSIVE | inconclusive |
| benchmark-checklist | faster | pass |
| benchmark-checklist | slower | fail |
| benchmark-checklist | no measurable difference | fail |
| benchmark-checklist | inconclusive | inconclusive |
| maintain-verification-skill | clean | pass |
| maintain-verification-skill | changed | pass with notes |
| maintain-verification-skill | blocked | blocked |
| maintain-formal-verification-skill | in sync | pass |
| maintain-formal-verification-skill | updated | pass with notes |
| maintain-formal-verification-skill | bug | issues |
| maintain-formal-verification-skill | blocked | blocked |
| Hillclimb playbook | kept | pass |
| Hillclimb playbook | reverted | fail |
| Eval playbook | promote | pass |
| Eval playbook | trim | pass with notes |
| Eval playbook | reject | fail |
