---
name: resume-note
description: "The note a pause leaves for the next session: the goal, where the work stopped, what is done, what comes next, the key files and the gotchas."
rules: [field-type, field-unknown, section-required]
triggers: ["resume-note", "RESUME.md"]
---

# Resume note

Pause safely step 3 writes the note from `skills/workflow/templates/resume-note.md`, and session pickup reads it. Its six sections carry the seven parts pause safely names. It has no frontmatter and no lifecycle (D98): it is read once on pickup and replaced on the next pause, and git holds its history. No collection binds it (D89), so the compaction note in `/tmp` is checked by name as `RESUME.md` is.

No collection binds a file of this kind, so `check` alone reads none: `python3 .substrate/substrate check --as resume-note <file>` checks one, wherever it is. To work on one, read the operation beside this file:

- Create one: `resume-note/create.md`
- Edit one: `resume-note/edit.md`

## Sections

| heading | required |
|---|---|
| Goal | yes |
| Where the work stopped | yes |
| Done and verified | yes |
| Next steps | yes |
| Key files | yes |
| Gotchas | yes |
