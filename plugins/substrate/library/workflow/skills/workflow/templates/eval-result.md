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
