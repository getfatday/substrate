---
name: procedure
description: A playbook other playbooks call. It owns no outcome and gives no reply, so neither line is required.
why: "The playbook that calls it owns the outcome and the reply, so it needs neither line."
extends: playbook
role: procedure
rules: [field-required]
---

# Procedure

A procedure is a playbook that runs as a step of other playbooks, such as opening a PR at the end of every task. The calling playbook owns the outcome and writes the reply, so a procedure needs neither line. It keeps both fields, so a procedure that does carry them still exposes them to the router.

Which playbooks call a procedure is derived from their links, never declared here, so it cannot go stale.

## Fields

| name | type | required | source | pattern |
|---|---|---|---|---|
| owner | string | no | body | `^\*\*(You own .+?)\*\*` |
| reply | string | no | body | `^\*\*Reply:\*\* (.+)$` |

## Overrides

| inherited | why |
|---|---|
| field owner | a procedure runs as a step of the playbooks that call it, so the calling playbook owns the outcome |
| field reply | the calling playbook writes the reply, so a procedure gives none |
