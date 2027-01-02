---
name: pr-description
display: PR description
description: "A pull request's body: why, what changed, scope, tradeoffs, blast radius and verification, in that order, under 40 lines."
why: "Every pull request then reads in the same order, and its text can be checked before it is posted."
lines-max: 40
rules: [field-type, field-unknown, section-order, sections-closed, lines-max, link-unresolved]
triggers: ["pr-description"]
---

# PR description

Opening a PR writes the body to the file `gh pr create --body-file` reads, and `worker.md` holds every PR to the same headings. Each section is optional and comes in the table's order, no other `##` heading is allowed, and the body runs at most 40 lines (D94). It has no frontmatter, which `--body-file` would post, and no lifecycle (D98): the forge holds draft, ready and merged. A body a plan holds names it on a `Plan:` line under `## Why`. A link names its file by its GitHub URL, which a PR body posted to the forge needs, or by its path, and `check` reports one whose file was moved, renamed or deleted (D152).

A host binds `docs/prs/*.md` to it by default (D151), and `python3 .substrate/substrate check --as pr-description <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `pr-description/create.md`
- Edit one: `pr-description/edit.md`

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| plan | link | no | body | ^Plan: (\[[^\]]*\]\([^)<>\s]+\)) | plan |

## Sections

| heading | required |
|---|---|
| Why | no |
| What changed | no |
| Scope | no |
| Tradeoffs | no |
| Blast radius | no |
| Verification | no |
