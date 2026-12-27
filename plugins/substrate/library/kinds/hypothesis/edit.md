# Edit a hypothesis

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep the frontmatter to these fields: `status`. `check` refuses any other key.
2. Keep every required section: Claim, Test. Rename or remove one only after you change the kind.
3. Leave `status` alone. To change it, follow `transition.md` beside this file.
4. Run `python3 .substrate/substrate check --as hypothesis <file>` and fix each line it prints.
