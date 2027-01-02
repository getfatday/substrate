# Edit a plan

The fields, sections and their meaning are in `create.md` beside this file.

1. Keep the frontmatter to these fields: `type`, `status`, `approved-by`, `approved-on`, `supersedes`, `superseded-by`. `check` refuses any other key.
2. Keep every required section: What changes, Landing order and dependencies, What stays unproven. Rename or remove one only after you change the kind.
3. Give each `## PR <id>` section a `Depends on:` line, with `trunk` when it waits for none. Name only PRs that have a `## PR <id>` section, and let no PR wait for itself through others. When one waits for something outside the plan, such as a pull request in another repository, put the link to it there.
4. Keep every `## PR <id>` section once the plan is approved. Let `python3 .substrate/substrate plan` write the `Held by:`, `Left:` and `Landed:` lines, and write `Dropped: "<the owner's words>"` by hand when the owner takes a PR out.
5. `goal` is the link on a line that matches `^Goal: (\[[^\]]*\]\([^)<>\s]+\))`, to a `goal` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `goal`.
6. `prs` is each link on a line that matches `^Description: (\[[^\]]*\]\([^)<>\s]+\))`, to a `pr-description` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `pr-description`.
7. `eval` is the link on a line that matches `^Eval: (\[[^\]]*\]\([^)<>\s]+\))`, to a `eval-result` file by its GitHub URL or its path. When you move or rename that file, change the link. `check` reports a link that names no `eval-result`.
8. `supersedes` names a plan by its file name, without `.md`. A name that matches no file is reported by `check`.
9. `superseded-by` names a plan by its file name, without `.md`. A name that matches no file is reported by `check`.
10. Leave `status` alone. To change it, follow `transition.md` beside this file.
11. Run `python3 .substrate/substrate check --as plan <file>` and fix each line it prints.
