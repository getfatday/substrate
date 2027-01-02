---
name: resume-note
description: "The note a pause leaves for the next session: the goal, where the work stopped, what is done, what comes next, the key files and the gotchas."
why: "A session that knows nothing of the work must be able to pick it up."
rules: [field-type, field-unknown, section-required, link-unresolved]
triggers: ["resume-note", "RESUME.md"]
---

# Resume note

Pause safely step 3 writes the note from `skills/workflow/templates/resume-note.md`, and session pickup reads it. Its six sections carry the seven parts pause safely names. Its frontmatter is the `type: resume-note` line alone, and it has no lifecycle (D98): it is read once on pickup and replaced on the next pause, and git holds its history. The compaction note in `/tmp` is checked by name. A note on work a plan holds names it on a `Plan:` line. A link names its file by its GitHub URL, which a PR body posted to the forge needs, or by its path, and `check` reports one whose file was moved, renamed or deleted (D152).

A host binds `RESUME.md` to it by default (D151), and `python3 .substrate/substrate check --as resume-note <file>` checks one wherever it is. To work on one, read the operation beside this file:

- Create one: `resume-note/create.md`
- Edit one: `resume-note/edit.md`

## Fields

| name | type | required | source | pattern | target |
|---|---|---|---|---|---|
| plan | link | no | body | ^Plan: (\[[^\]]*\]\([^)<>\s]+\)) | plan |

## Sections

| heading | required |
|---|---|
| Goal | yes |
| Where the work stopped | yes |
| Done and verified | yes |
| Next steps | yes |
| Key files | yes |
| Gotchas | yes |
