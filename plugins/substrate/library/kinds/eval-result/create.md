Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/eval.md`, which writes this file. The steps below hold the file to its kind.

# Create a eval result

An eval's preregistration, frozen before the first run: the variants, tasks, cells, checks, exclusion rule and promote threshold.

1. Name the file: the operator's own folder for the eval, outside the repository and out of every candidate's sight. No collection binds it, so it may sit anywhere, outside the repository too.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   # Preregistration: <the variant under test>

   <Frozen before the first run. Log a later deviation as a new dated section at the end, and never edit the sections below.>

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
   ```

3. Run `python3 .substrate/substrate check --as eval-result <file>` and fix each line it prints.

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
