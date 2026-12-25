Follow `.substrate/library/workflow.claude-code/skills/workflow/playbooks/opening-a-pr.md`, which writes this file. The steps below hold the file to its kind.

# Create a PR description

A pull request's body: why, what changed, scope, tradeoffs, blast radius and verification, in that order, under 40 lines.

1. Name the file: the file `gh pr create --body-file` reads, wherever the run puts it. No collection binds it, so it may sit anywhere, outside the repository too.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value. Add no `##` heading the Sections table does not list. Keep the sections in the order the table lists them. Keep the body to 40 lines; move a long part to a file it links to.

   ```markdown
   <Keep a section only when it has something to say, in this order, and keep the body under 40 lines.>

   ## Why

   <Why the change is needed, in a sentence or two.>

   ## What changed

   <What the change does, one line per part.>

   ## Scope

   <What the change leaves as it is.>

   ## Tradeoffs

   <Only the rejected alternatives a reviewer would otherwise ask about.>

   ## Blast radius

   <What else the change can break, and who would see it.>

   ## Verification

   <What you ran, and what it showed.>
   ```

3. Run `python3 .substrate/substrate check --as pr-description <file>` and fix each line it prints.

## Sections

| section | required | holds |
|---|---|---|
| Why | no | Why the change is needed. |
| What changed | no | What the change does. |
| Scope | no | What it leaves as it is. |
| Tradeoffs | no | Only the rejected alternatives a reviewer would ask about. |
| Blast radius | no | What else it can break. |
| Verification | no | What was run, and what it showed. |
