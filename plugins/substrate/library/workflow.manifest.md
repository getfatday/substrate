---
schema-version: 5
ignore: ["skills/statechart/scripts/test/**"]
targets: [adapters/claude-code.md, adapters/codex.md, adapters/cursor.md]
---

# Workflow library, working copy

This manifest checks the working copy beside it, `workflow/`, against the library kinds. The working copy started as a byte-for-byte copy of the frozen snapshot `upstream/0.15.51/`, and it is the only copy a library change may edit. Every difference from the snapshot names a change record in `changes/`. Run it from the repository root.

```sh
python3 -m scripts.substrate.cli check --root library/workflow --manifest library/workflow.manifest.md
```

Its collections and kinds match the snapshot's manifest, so the two copies are checked by the same rules. It adds the prompt kind for `worker.md`, which every agent is told to read first, the adapter kind, the four workflow kinds whose templates name them with a `type:` line, so each template is checked as a file of its kind (D151), and three targets in `adapters/`, for Claude Code, Codex and Cursor, so the check also fails when a playbook step needs a capability that one of them lacks and gives no skip line for. `substrate render` writes a folder beside this file for each target. The plugin ships the Claude Code folder only, since Claude Code loads it. Git ignores the other two: `docs/research/adapter.md` says why for Cursor's, and a host that targets Codex gets its own render from materialize. It must report exactly the pairs in `tests/contract/expected/workflow-library-working-copy.tsv`. That file started as the snapshot's pairs, which stay pinned in `tests/contract/expected/workflow-library-0.15.51.tsv`, and a recorded change that fixes a pair drops its line. `evals/baseline/gate.py` runs this check with the identity check, and `docs/research/baseline.md` explains both.

## Collections

| glob | kind |
|---|---|
| skills/*/playbooks/opening-a-pr.md | procedure |
| skills/*/playbooks/autopilot-stack.md | overlay |
| skills/*/playbooks/*.md | playbook |
| skills/principle-*/SKILL.md | principle |
| skills/*/SKILL.md | skill |
| agents/*.md | agent |
| skills/workflow/worker.md | prompt |

## Kinds

| name | path |
|---|---|
| skill | kinds/skill.md |
| principle | kinds/principle.md |
| playbook | kinds/playbook.md |
| procedure | kinds/procedure.md |
| overlay | kinds/overlay.md |
| agent | kinds/agent.md |
| prompt | kinds/prompt.md |
| command | kinds/command.md |
| adapter | kinds/adapter.md |
| goal | kinds/goal.md |
| plan | kinds/plan.md |
| eval-result | kinds/eval-result.md |
| resume-note | kinds/resume-note.md |

## One-off skills

The library's skills open from the router or by their command. This is the one that opens by itself.

| skill | why |
|---|---|
| setup-models | It writes a rule file for the harness, which is no file of a type. |

## One-off skills

| skill | why |
|---|---|
| setup-models | It sets up the models for a person's whole machine, so no file in a repository can be of its type. |
