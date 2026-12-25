---
name: changelog-entry
description: "One user-facing change, written up for the changelog."
schema-version: 5
mode: template
rules: [field-required, field-type, field-unknown, section-required, status-transition]
triggers: ["changelog-entry", "release note"]
---

# Changelog entry

A worked example of a kind and its logic file. Copy both into `.substrate/kinds/` and register the kind in the manifest to try it. Each entry is one change a user can see, written while the change is fresh and published to the project's changelog once it is reviewed.

## Fields

| name | type | required | values |
|---|---|---|---|
| title | string | yes | |
| status | enum | yes | draft, reviewed, published |
| created | date | yes | |
| change | enum | no | added, changed, fixed, deprecated, removed, security |

## Sections

| heading | required |
|---|---|
| Summary | yes |
| Details | no |

## Lifecycle

| from | to |
|---|---|
| | draft |
| draft | reviewed |
| reviewed | published |
| reviewed | draft |
