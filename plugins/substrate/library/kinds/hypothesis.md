---
name: hypothesis
description: "A claim nobody has proven yet, the test that could show it wrong, and the evidence so far."
why: "Without one, work treats a claim as settled with nothing to show for it."
rules: [field-required, field-type, field-unknown, section-required, status-transition, evidence-linked]
triggers: ["hypothesis"]
---

# Hypothesis

A hypothesis states one claim, and the results that would support it or refute it, written before anyone looks for them. It stays `open` until the evidence settles it. `check` reports one marked `supported` or `refuted` whose `Evidence` section links nothing. It cannot tell whether the evidence is any good: a reader judges that.

A host binds `docs/hypotheses/*.md` to it by default (D151), and `python3 .substrate/substrate check --as hypothesis <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `hypothesis/create.md`
- Edit one: `hypothesis/edit.md`
- Change its status: `hypothesis/transition.md`

## Fields

| name | type | required | values |
|---|---|---|---|
| status | enum | yes | open, supported, refuted |

## Sections

| heading | required |
|---|---|
| Claim | yes |
| Test | yes |
| Evidence | no |

## Lifecycle

`status` moves only along these rows. A row with no `from` is where a new hypothesis starts.

| from | to |
|---|---|
| | open |
| open | supported |
| open | refuted |
| supported | open |
| refuted | open |
