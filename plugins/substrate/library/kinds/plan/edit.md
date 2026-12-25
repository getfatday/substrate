# Edit a plan

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep the frontmatter to these fields: `status`, `approved-by`, `approved-on`. `check` refuses any other key.
2. Keep every required section: What changes, Landing order and dependencies, What stays unproven. Rename or remove one only after you change the kind.
3. Leave `status` alone. To change it, follow `transition.md` beside this file.
4. Run `python3 .substrate/substrate check --as plan <file>` and fix each line it prints.
