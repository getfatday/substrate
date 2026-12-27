# Edit a feature map

The fields, sections and their meaning are in `create.md` beside this file.

1. Add no frontmatter. `check` refuses any key.
2. Keep every required section: Sub-features, How to get to it (user POV), Driving it, Gotchas. Rename or remove one only after you change the kind.
3. Add no `##` heading the Sections table does not list.
4. Keep the sections in the order the table lists them.
5. Run `python3 .substrate/substrate check --as feature-map <file>` and fix each line it prints.
