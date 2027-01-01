# Edit an agent

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep these fields in the frontmatter: `name`, `description`.
2. `skills` names skill records by their file names, without `.md`. A name that matches no file is reported by `check`.
3. Where a line names a skill in the form the Fields table of the kind gives for `reads`, name one that exists. `check` reports one that does not.
4. Run `python3 .substrate/substrate check --as agent <file>` and fix each line it prints.
5. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.
