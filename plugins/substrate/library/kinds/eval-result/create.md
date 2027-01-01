Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/eval.md`, which writes this file. The steps below hold the file to its kind.

# Create an eval result

An eval's preregistration, frozen before the first run: the variants, tasks, cells, checks, exclusion rule and promote threshold. Its result is added after the runs.

1. Name the file: `docs/evals/<slug>.md` by default, a folder no candidate's working folder holds, or the operator's own folder outside the repository. A host binds `docs/evals/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   type: eval-result
   ---

   # Preregistration: <the variant under test>

   <Frozen before the first run. After it, add only `## Result` and a dated section at the end for each deviation, and never edit the other sections.>

   Plan: [<the plan's title>](https://github.com/<owner>/<repo>/blob/<default branch>/<the plan's path>) <Drop this line when no plan holds the eval.>

   ## Variants

   <The variant and the unmodified control arm, each by file and hash.>

   ## Tasks

   <Each task with its organic prompt. Add the negative-control task when the edit could over-trigger or bloat unrelated work, and the ablation for a multi-part edit.>

   ## Cells

   <The `(task, model)` cells, identical for both arms, and the trials per cell.>

   ## Deterministic checks

   <Each behavioral check, how it runs, and what passes.>

   ## Rubric

   <Three to six criteria, only for subjective dimensions a judge must score. Write "None: the checks decide." when no judge runs.>

   ## Exclusion rule

   <Which runs are dropped and why, fixed now.>

   ## Promote threshold

   <The result that promotes, trims or rejects the variant, and the gap inside noise that reads as inconclusive.>

   ## Result

   <Leave this section out until the runs are graded. Then give the date, each arm's totals over all assigned runs, what the checks and the judge said, and the recommendation: promote, trim, reject or inconclusive.>
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as eval-result <file>` and fix each line it prints.

## Fields

| field | required | value | holds |
|---|---|---|---|
| plan | no | a plan, matching `^Plan: (\[[^\]]*\]\([^)<>\s]+\))` | The plan the file follows: the link on its `Plan:` line, by the plan's GitHub URL or its path. |

## Sections

| section | required | holds |
|---|---|---|
| Variants | yes | The variant and the unmodified control arm, each by file and hash. |
| Tasks | yes | Each task with its organic prompt. |
| Cells | yes | The task and model cells, and the trials per cell. |
| Deterministic checks | yes | Each behavioral check, how it runs, and what passes. |
| Rubric | no | The criteria a judge scores, only for subjective dimensions. |
| Exclusion rule | yes | Which runs are dropped and why. |
| Promote threshold | yes | The result that promotes, trims or rejects the variant. |
| Result | no | Added after the runs: the date, each arm's totals over all assigned runs, what the checks and the judge said, and the recommendation. Left out until then. |
