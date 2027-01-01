# Edit a skill

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep these fields in the frontmatter: `name`, `description`.
2. Run `python3 .substrate/substrate check --as skill <file>` and fix each line it prints.
3. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.
