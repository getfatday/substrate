---
name: plan
description: "A multi-phase plan: what changes, its PRs in landing order with their boxes, and what stays unproven."
why: "A later session reads from it what was approved and what is still to do."
rules: [field-required, field-type, field-unknown, section-required, depends-on, goal-covered, link-unresolved, status-transition, approval-signed, steps-kept]
triggers: ["plan"]
---

# Plan

A plan is the file multi-phase-plan step 3 writes from `skills/workflow/templates/plan.md` before any PR starts. Each PR is a `## PR <id>: <subject>` section of boxes: Depends on, Files, Change, Result, Unit, Live and Perf. Session pickup reads its `status` and its unchecked boxes as the work still pending. The template's `type: plan` line names the kind wherever the file sits, so `check`, the guard, lint and events see it outside the default folder too. figure-it-out's phase list is not a plan; it stays in its decision log (D88). The status only moves forward (D98): a plan that changes after its go is a new plan file. Each PR section names the PRs it waits for on a `Depends on:` line, and `check` reports one that is not in the plan and PRs that wait for each other. A link on that line, such as one to a pull request in another repository, is waited for too. `python3 .substrate/substrate hear` asks whether it is done, and `plan next` shows the answer. A line under a PR's boxes says how far it got, and `python3 .substrate/substrate plan` writes the first three: `Held by:` names who works on it (`claim`), `Left:` the branch where somebody stopped and why (`release`), and `Landed:` where it arrived (`land`). `Dropped:` quotes the owner's words that took the PR out, and is written by hand. `steps-kept` reports a PR section that is gone after the go, and a plan set to `done` while a PR has not landed or is not dropped. `Delivers: #2` in a PR section says that part 2 of the goal is there once that PR has landed. `python3 .substrate/substrate plan done <plan>` looks up that each PR has landed, sets `status: done`, and writes the proof of each such part into the goal. `check` also reports a plan that leaves `draft` with no `approved-by` or `approved-on`. Each PR section names its description on a `Description:` line, and the eval that gates a PR is named on an `Eval:` line. A link names its file by its GitHub URL, which a PR body posted to the forge needs, or by its path, and `check` reports one whose file was moved, renamed or deleted (D152).

A host binds `docs/plans/*.md` to it by default (D151), and `python3 .substrate/substrate check --as plan <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `plan/create.md`
- Edit one: `plan/edit.md`
- Change its status: `plan/transition.md`

## Fields

| name | type | required | source | pattern | target | values |
|---|---|---|---|---|---|---|
| status | enum | yes | | | | draft, approved, in-progress, done |
| approved-by | string | no | | | | |
| approved-on | date | no | | | | |
| goal | link | no | body | ^Goal: (\[[^\]]*\]\([^)<>\s]+\)) | goal | |
| prs | links | no | body | ^Description: (\[[^\]]*\]\([^)<>\s]+\)) | pr-description | |
| eval | link | no | body | ^Eval: (\[[^\]]*\]\([^)<>\s]+\)) | eval-result | |
| supersedes | link | no | | | plan | |
| superseded-by | link | no | | | plan | |

## Sections

| heading | required |
|---|---|
| What changes | yes |
| Landing order and dependencies | yes |
| What stays unproven | yes |

## Lifecycle

`status` moves only along these rows. A row with no `from` is where a new plan starts.

| from | to |
|---|---|
| | draft |
| draft | approved |
| approved | in-progress |
| in-progress | done |

## Hooks

| from | to | hook | does | skill | message |
|---|---|---|---|---|---|
| draft | approved | guard | `approved-by` and `approved-on` are set | | Execution starts on the operator's explicit go: set approved-by and approved-on first. |
| in-progress | done | guard | every PR has landed, or is dropped | skills/principle-prove-it-works/SKILL.md | |

## Scoped

| operation | runs | why |
|---|---|---|
| transition to done | skills/principle-sequence-verifiable-units/SKILL.md | each PR ends in a check before the plan is done |
