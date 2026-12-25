# Edit a resume note

The fields, sections and their meaning are in `create.md` beside this file.

1. Add no frontmatter. `check` refuses any key.
2. Keep every required section: Goal, Where the work stopped, Done and verified, Next steps, Key files, Gotchas. Rename or remove one only after you change the kind.
3. Run `python3 .substrate/substrate check --as resume-note <file>` and fix each line it prints.
