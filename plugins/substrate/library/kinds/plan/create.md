Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/multi-phase-plan.md`, which writes this file. The steps below hold the file to its kind.

# Create a plan

A multi-phase plan: what changes, its PRs in landing order with their boxes, and what stays unproven.

1. Name the file: `docs/plans/<slug>.md` by default, or wherever the repository keeps its plans. A host binds `docs/plans/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value. Give each `## PR <id>` section a `Depends on:` line, with `trunk` when it waits for none. Name only PRs that have a `## PR <id>` section, and let no PR wait for itself through others. When one waits for something outside the plan, such as a pull request in another repository, put the link to it there.

   ```markdown
   ---
   type: plan
   status: draft
   ---

   # <The change, in a few words>

   Goal: <the link to the goal this plan serves. Drop this line when it serves none.>

   ## What changes

   <What the plan changes and why, in a few sentences. Name what stays as it is.>

   ## Landing order and dependencies

   <The PR ids in landing order. Say which PRs are independent and branch from trunk, which wait for which, and the files each may touch. Name every part of the goal by its number, as `#1`: the PR that moves it, or what must be known before a PR can.>

   Eval: <the link to the preregistration of the eval that gates a PR, which the Eval playbook writes. Drop this line when no eval gates one.>

   ## PR <id>: <subject>

   - [ ] Depends on: <the PR ids it waits for, the link to each thing it waits for outside this plan, or trunk>
   - [ ] Files: <the files it may touch>
   - [ ] Change: <the one change it builds>
   - [ ] Result: <what you see once it lands>
   - [ ] Unit: <the tests it adds and what each asserts>
   - [ ] Live: <the real surface it drives, a concrete scenario and the done predicate>
   - [ ] Perf: <the metric, the probe, the trunk baseline measured first, and the number that fails>

   Delivers: <the number of each part of the goal that is there once this PR has merged, with a `#` before it. The run writes that part's proof from this line. Drop it when this PR completes no part.>

   Description: <the link to the PR's description, which Opening a PR writes when the PR opens>

   <Write one such section per PR, in landing order. Say in its Change box when the PR changes an interaction and waits for the operator's review before merge.>

   ## What stays unproven

   <What no box above proves, and why.>
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as plan <file>` and fix each line it prints.

## Fields

| field | required | value | holds |
|---|---|---|---|
| status | yes | one of `draft`, `approved`, `in-progress`, `done` | Where the plan stands. Starts at `draft`. Change it only through `transition.md`. |
| approved-by | no | text | Who gave the go to execute it. |
| approved-on | no | a date, YYYY-MM-DD | The day of the go. |
| goal | no | a goal, matching `^Goal: (\[[^\]]*\]\([^)<>\s]+\))` | The goal this plan serves: the link on the `Goal:` line. |
| prs | no | a list of pr-description records, matching `^Description: (\[[^\]]*\]\([^)<>\s]+\))` | Each PR's description: the link on the `Description:` line of its PR section, which Opening a PR writes. |
| eval | no | a eval-result, matching `^Eval: (\[[^\]]*\]\([^)<>\s]+\))` | The preregistration of the eval that gates a PR: the link on the `Eval:` line. |
| supersedes | no | a plan | The plan this one replaces, as a wikilink from the root. |
| superseded-by | no | a plan | The plan that replaces this one, as a wikilink from the root. |

## Sections

| section | required | holds |
|---|---|---|
| What changes | yes | What the plan changes and why, and what stays as it is. |
| Landing order and dependencies | yes | The PR ids in landing order, which branch from trunk, which wait for which. |
| What stays unproven | yes | What no box proves, and why. |
