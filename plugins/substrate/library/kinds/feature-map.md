---
name: feature-map
description: "One user-facing feature of an app: what it does, how a user reaches it, how to drive it, and its traps."
why: "An agent that has never seen the app can use the feature and prove that it works."
rules: [field-type, field-unknown, section-required, section-order, sections-closed]
triggers: ["feature-map"]
---

# Feature map

A verification skill keeps one file per feature in its `features/` folder. `create-verification-skill` writes them, and `maintain-verification-skill` corrects them as the app changes. An agent that has never seen the app reads one to drive the feature and prove it works. The four sections are fixed, in this order, and no other `##` heading is allowed. The harness that drives the app goes in the text under `Driving it`, never in the heading, so the heading is the same in every file. No rule checks that the text names the harness, or that the commands work. The `README.md` beside the files is their index and not a file of this kind.

A host binds `.claude/skills/verify-*/features/*.md` to it by default (D151), and `python3 .substrate/substrate check --as feature-map <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `feature-map/create.md`
- Edit one: `feature-map/edit.md`

## Sections

| heading | required |
|---|---|
| Sub-features | yes |
| How to get to it (user POV) | yes |
| Driving it | yes |
| Gotchas | yes |
