# Edit a resume note

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep the frontmatter to these fields: `type`. `check` refuses any other key.
2. Keep every required section: Goal, Where the work stopped, Done and verified, Next steps, Key files, Gotchas. Rename or remove one only after you change the kind.
3. `plan` is the link on a line that matches `^Plan: (\[[^\]]*\]\([^)<>\s]+\))`, to a `plan` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `plan`.
4. Run `python3 .substrate/substrate check --as resume-note <file>` and fix each line it prints.
