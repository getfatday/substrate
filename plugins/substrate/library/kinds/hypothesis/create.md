# Create a hypothesis

A claim nobody has proven yet, the test that could show it wrong, and the evidence so far.

1. Name the file: `docs/hypotheses/<slug>.md` by default, or wherever the repository keeps its hypotheses. A host binds `docs/hypotheses/*.md` to it by default, so `check`, the guard and lint see it there; elsewhere the last step checks it by name.
2. Write it from this template. Replace every `<...>` and keep the quotes around it. Add an optional field only when you have its value.

   ```markdown
   ---
   status: open
   ---

   # <Hypothesis>

   ## Claim

   <What you think is true, in words that could turn out wrong.>

   ## Test

   <What you will look at, the result that would support the claim, and the result that would refute it.>
   ```

3. If the file's folder holds an `index.md`, add `- [<title>](<file name>)` for it under `## Contents` in its folder's `index.md`.
4. Run `python3 .substrate/substrate check --as hypothesis <file>` and fix each line it prints.

## Fields

| field | required | value | holds |
|---|---|---|---|
| status | yes | one of `open`, `supported`, `refuted` | What the evidence says so far. Starts at `open`. Change it only through `transition.md`. |

## Sections

| section | required | holds |
|---|---|---|
| Claim | yes | What you think is true, in words that could turn out wrong. |
| Test | yes | What you will look at, the result that would support the claim, and the result that would refute it. |
| Evidence | no | What was seen, for the claim and against it, each with a link to where anyone can look. |
