---
name: eval-result
description: "An eval's preregistration, frozen before the first run: the variants, tasks, cells, checks, exclusion rule and promote threshold. Its result is added after the runs."
why: "The rules are set before the first run, so nobody can fit them to the result, and the result outlives the chat."
rules: [field-type, field-unknown, section-required, link-unresolved]
triggers: ["eval-result"]
---

# Eval result

The Eval playbook's step 1 writes it from `skills/workflow/templates/eval-result.md`, in a folder no candidate sees. Its only rule is `section-required` (D95): written from the template, it catches a preregistration that drops a part. It has no lifecycle and no freeze rule (D94); the template's first line asks for a deviation as a new dated section at the end. The playbook's step 8 adds the optional `Result` section after the runs (D167), so a file without one is an eval with no result yet. The template's `type: eval-result` line names the kind wherever the file sits. A preregistration a plan holds names it on a `Plan:` line. A link names its file by its GitHub URL, which a PR body posted to the forge needs, or by its path, and `check` reports one whose file was moved, renamed or deleted (D152).

A host binds `docs/evals/*.md` to it by default (D151), and `python3 .substrate/substrate check --as eval-result <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `eval-result/create.md`
- Edit one: `eval-result/edit.md`

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| plan | link | no | body | ^Plan: (\[[^\]]*\]\([^)<>\s]+\)) | plan |

## Sections

| heading | required |
|---|---|
| Variants | yes |
| Tasks | yes |
| Cells | yes |
| Deterministic checks | yes |
| Rubric | no |
| Exclusion rule | yes |
| Promote threshold | yes |
| Result | no |
