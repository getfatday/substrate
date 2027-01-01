# Edit an attempt log

The columns and their meaning are in `create.md` beside this file.

1. Keep the first row as it stands: `id`, `hypothesis`, `change`, `before`, `after`, `delta`, `tests`, `verdict`, `note`, one tab between them. `check` refuses a header that differs.
2. Add a record as a new row at the end, a cell for each column, one tab between cells, and no tab or line break inside a cell. Change an earlier row only when the kind's own rules allow it.
3. Fill every required column: `id`, `verdict`.
4. Run `python3 .substrate/substrate check --as attempt-log <file>` and fix each line it prints.
