---
name: overlay
description: A playbook that changes another. What it lacks it reads from the playbook it extends.
why: "A playbook that only changes another leaves out lines that every playbook must have, and means to."
extends: playbook
role: overlay
rules: [link-unresolved]
---

# Overlay

An overlay is a short playbook that reruns another with changes, such as autopilot-stack, which runs the autopilot-full playbook but stops before merge. Its first line names the base, as `Run the <name> playbook`. Any field the overlay leaves out, such as the owner line, is read from the base, so the overlay passes exactly when the base does.

`extends` must name an existing playbook. When the base is gone, the overlay fails `link-unresolved`, and every field it would have read from the base fails `field-required`.

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| extends | link | yes | body | `^Run the ([\w-]+) playbook` | playbook |
