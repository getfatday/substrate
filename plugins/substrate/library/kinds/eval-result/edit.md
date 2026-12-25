# Edit a eval result

The fields, sections and their meaning are in `create.md` beside this file.

1. Add no frontmatter. `check` refuses any key.
2. Keep every required section: Variants, Tasks, Cells, Deterministic checks, Exclusion rule, Promote threshold. Rename or remove one only after you change the kind.
3. Run `python3 .substrate/substrate check --as eval-result <file>` and fix each line it prints.
