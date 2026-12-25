---
name: eval-result
description: "An eval's preregistration, frozen before the first run: the variants, tasks, cells, checks, exclusion rule and promote threshold."
rules: [field-type, field-unknown, section-required]
triggers: ["eval-result"]
---

# Eval result

The Eval playbook's step 1 writes it from `skills/workflow/templates/eval-result.md`, in a folder no candidate sees. Its only rule is `section-required` (D95): written from the template, it catches a preregistration that drops a part. It has no lifecycle and no freeze rule (D94); the template's first line asks for a deviation as a new dated section at the end. No collection binds it (D89).

No collection binds a file of this kind, so `check` alone reads none: `python3 .substrate/substrate check --as eval-result <file>` checks one, wherever it is. To work on one, read the operation beside this file:

- Create one: `eval-result/create.md`
- Edit one: `eval-result/edit.md`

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
