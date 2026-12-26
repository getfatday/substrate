# Edit a PR description

The fields, sections and their meaning are in `create.md` beside this file.

1. Add no frontmatter. `check` refuses any key.
2. Add no `##` heading the Sections table does not list.
3. Keep the sections in the order the table lists them.
4. Keep the body to 40 lines; move a long part to a file it links to.
5. `plan` is the link on a line that matches `^Plan: (\[[^\]]*\]\([^)<>\s]+\))`, to a `plan` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `plan`.
6. Run `python3 .substrate/substrate check --as pr-description <file>` and fix each line it prints.
