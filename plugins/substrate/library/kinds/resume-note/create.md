Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/pause-safely.md`, which writes this file. The steps below hold the file to its kind.

# Create a resume note

The note a pause leaves for the next session: the goal, where the work stopped, what is done, what comes next, the key files and the gotchas.

1. Name the file: `RESUME.md` at the repository's root, or `/tmp/<slug>-resume.md` for the note a compaction leaves. A host binds `RESUME.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   type: resume-note
   ---

   # Resume: <the work, in a few words>

   Plan: [<the plan's title>](https://github.com/<owner>/<repo>/blob/<default branch>/<the plan's path>) <Drop this line when no plan holds the work.>

   ## Goal

   <The intent: what the work is for and what done looks like.>

   ## Where the work stopped

   <What you were doing at the pause, and the current state: the branch, the last commit, and what is half done.>

   ## Done and verified

   <The progress so far, and for each part the check that proved it. Name what is done but not yet verified.>

   ## Next steps

   <The first action on resume, then the rest in order.>

   ## Key files

   <Each file that matters and what it holds. When a show-me-your-work decision log exists, point at it here instead of repeating it.>

   ## Gotchas

   <What would trip a cold start: a failing test, a decision still open, a trap in the code. Write "None found." when there is none.>
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as resume-note <file>` and fix each line it prints.

## Fields

| field | required | value | holds |
|---|---|---|---|
| plan | no | a plan, matching `^Plan: (\[[^\]]*\]\([^)<>\s]+\))` | The plan the file follows: the link on its `Plan:` line, by the plan's GitHub URL or its path. |

## Sections

| section | required | holds |
|---|---|---|
| Goal | yes | What the work is for, and what done looks like. |
| Where the work stopped | yes | The state at the pause: the branch, the last commit, what is half done. |
| Done and verified | yes | The progress so far, each part with the check that proved it. |
| Next steps | yes | The first action on resume, then the rest in order. |
| Key files | yes | Each file that matters and what it holds. |
| Gotchas | yes | What would trip a cold start. |
