# Edit a prompt

The fields, sections and their meaning are in `create.md` beside this file.

1. Run `python3 .substrate/substrate check --as prompt <file>` and fix each line it prints.
2. When agents tried the text as it now stands, run `python3 .substrate/substrate parts --tested "<where the runs are>" <file>`. After an edit that changes no meaning, run it with `--same "<why>"` instead. Record no test that did not run.
