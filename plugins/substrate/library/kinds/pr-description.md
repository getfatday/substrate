---
name: pr-description
display: PR description
description: "A pull request's body: why, what changed, scope, tradeoffs, blast radius and verification, in that order, under 40 lines."
lines-max: 40
rules: [field-type, field-unknown, section-order, sections-closed, lines-max]
triggers: ["pr-description"]
---

# PR description

Opening a PR writes the body to the file `gh pr create --body-file` reads, and `worker.md` holds every PR to the same headings. Each section is optional and comes in the table's order, no other `##` heading is allowed, and the body runs at most 40 lines (D94). It has no frontmatter, which `--body-file` would post, and no lifecycle (D98): the forge holds draft, ready and merged. No collection binds it (D89).

No collection binds a file of this kind, so `check` alone reads none: `python3 .substrate/substrate check --as pr-description <file>` checks one, wherever it is. To work on one, read the operation beside this file:

- Create one: `pr-description/create.md`
- Edit one: `pr-description/edit.md`

## Sections

| heading | required |
|---|---|
| Why | no |
| What changed | no |
| Scope | no |
| Tradeoffs | no |
| Blast radius | no |
| Verification | no |
