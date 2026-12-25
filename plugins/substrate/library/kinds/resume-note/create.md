Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/pause-safely.md`, which writes this file. The steps below hold the file to its kind.

# Create a resume note

The note a pause leaves for the next session: the goal, where the work stopped, what is done, what comes next, the key files and the gotchas.

1. Name the file: `RESUME.md` at the repository's root, or `/tmp/<slug>-resume.md` for the note a compaction leaves. No collection binds it, so it may sit anywhere, outside the repository too.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   # Resume: <the work, in a few words>

   ## Goal

   <The intent: what the work is for and what done looks like.>

   ## Where the work stopped

   <What you were doing at the pause, and the current state: the branch, the last commit, and what is half done.>

   ## Done and verified

   <The progress so far, and for each part the check that proved it. Name what is done but not yet verified.>

   ## Next steps

   <The first action on resume, then the rest in order.>

   ## Key files

   <Each file that matters and what it holds. When a show-me-your-work trail exists, point at it here instead of repeating it.>

   ## Gotchas

   <What would trip a cold start: a failing test, a decision still open, a trap in the code. Write "None found." when there is none.>
   ```

3. Run `python3 .substrate/substrate check --as resume-note <file>` and fix each line it prints.

## Sections

| section | required | holds |
|---|---|---|
| Goal | yes | What the work is for, and what done looks like. |
| Where the work stopped | yes | The state at the pause: the branch, the last commit, what is half done. |
| Done and verified | yes | The progress so far, each part with the check that proved it. |
| Next steps | yes | The first action on resume, then the rest in order. |
| Key files | yes | Each file that matters and what it holds. |
| Gotchas | yes | What would trip a cold start. |
