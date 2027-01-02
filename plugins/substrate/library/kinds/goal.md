---
name: goal
description: "What an owner asked for as a bill of materials: each part, what it needs first, where it lands, and the proof that it got there."
why: "No part of what the owner asked for is left out without a word."
rules: [field-required, field-type, field-unknown, section-required, goal-delivered, status-transition]
triggers: ["goal"]
---

# Goal

A goal lists every part its owner asked for, numbered, and a number is never used again. `Needs` holds what comes first: the numbers of other parts, a link to a step or file, or `answer: <question>` for a person. Words may change freely. `check` reports a part that went missing since the last commit, one that needs a number no part has, parts that need each other, and a goal marked delivered while a part has no link that proves it landed. A part the owner drops keeps its row, with `dropped: "<their words>"` in `Proof`.

A host binds `docs/goals/*.md` to it by default (D151), and `python3 .substrate/substrate check --as goal <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `goal/create.md`
- Edit one: `goal/edit.md`
- Change its status: `goal/transition.md`

## Fields

| name | type | required | values |
|---|---|---|---|
| status | enum | yes | open, delivered |

## Sections

| heading | required |
|---|---|
| Parts | yes |

## Lifecycle

`status` moves only along these rows. A row with no `from` is where a new goal starts.

| from | to |
|---|---|
| | open |
| open | delivered |
| delivered | open |
