---
name: upgrade
description: Bring this repository's Substrate files up to the installed plugin. Use for /upgrade, when the plugin updated, to check for drift in generated skills, to regenerate stale skills, to migrate the schema, or to bring this repo up to date.
argument-hint: "[--dry-run] [--repo <path>]"
allowed-tools: [Read, Bash, Glob, Grep, AskUserQuestion]
---

# Upgrade

You bring what a repository took from Substrate, or from another plugin, up to the versions the plugin holds now. The run is read-mostly. It acts only after the user sees a plan, and it changes a hand-edited file only after a per-file answer with the diff shown.

The mechanics live in Substrate's upgrade command, which `scripts/run.py` in this skill's folder runs with nothing installed. It reads every stamped artifact in the repository, judges each against its source, and plans every change before it writes one. A second run changes nothing. You run the judgment loop: present the plan, ask, apply, and report.

## Setup

1. Read the arguments: `--dry-run`, and `--repo <path>` for a repository other than the current folder.
2. Find the repository root with `git -C <repo> rev-parse --show-toplevel`. Run `git -C <root> status --porcelain`. If it lists files, name the uncommitted and untracked ones to the user before anything else, since the upgrade writes beside them.
3. If `<root>/.substrate/manifest.md` does not exist, Substrate is not set up there. Say so in one line, and stop unless the user asks to set it up.

## Operation

1. **Scan.** Run the dry run and keep its output:

	```bash
	python3 <this skill's folder>/scripts/run.py upgrade <root> --dry-run
	```

	It prints one line per artifact that is not current, `<state> <path>: <what the run does>`, then `migrate schema N -> M` when the repository's own files need a migration, then `untracked`, `malformed`, `other`, `available` and `warning` lines, then the count of each state, then a diff of each migrated file and of each hand-edited artifact against what `--overwrite` would write. It exits 0, 1 on a conflict, and 2 when it cannot plan, with the reason on stderr.

2. **Another plugin's files.** An `other` line names an artifact from a plugin this run does not hold, such as one the repository took from another plugin. Find that plugin's root, the folder whose `.claude-plugin/plugin.json` has that `name`, under `~/.claude/plugins/` or where the user says. Rerun the scan with `--plugin <its root>` added, and pass it to every later run.

3. **Ahead.** An `ahead` artifact was written by a newer plugin than the one installed, and a manifest that is ahead holds a newer schema. Upgrade never downgrades, keeps each one as it is, and plans the rest. Name each to the user and tell them: install a newer Substrate, or detach the file to keep it as theirs.

4. **Plan.** Lead with the direct answer: "Plan would change N files" or "Nothing to do — N artifacts, all current." Then group the lines by action:

	```
	## Upgrade plan

	| Action                | Count | Files                                   |
	|-----------------------|-------|-----------------------------------------|
	| Install (available)   |   N   | templates/document-lint, …              |
	| Install (new)         |   N   | …                                       |
	| Regenerate (stale)    |   N   | …                                       |
	| Migrate (schema)      |   N   | .substrate/manifest.md, kinds …         |
	| Confirm (hand-edited) |   N   | … (each needs its own yes)              |
	| Orphan (ask)          |   N   | … (Detach, Delete or Skip each)         |
	| Ahead (kept)          |   N   | …                                       |
	| Detached (skipped)    |   N   | …                                       |
	| No change (current)   |   N   | (omitted unless the user asks)          |
	```

	An `available` line is a template the plugin offers that the repository has not taken. The same run installs it, so a fresh repository's first upgrade is mostly install rows. List `untracked`, `malformed` and `other` lines under it: upgrade reports them and never acts on them. With `--dry-run`, stop here, write nothing and ask nothing. Otherwise ask: "Apply this plan? (yes / show diffs / cancel)". On "show diffs", show the diffs from the scan, then ask again. In the same message, ask about each orphan as step 7 says, so none waits for a second turn.

5. **Apply.** On yes, run the same command without `--dry-run`, with each `available` template's path added after `<root>`, as `upgrade <root> templates/document-lint`. It migrates the repository's own files first, then writes each new and stale artifact, all at once or not at all. A conflict, a host file in the way of a new artifact, writes nothing: show the line and ask the user how to clear it.

6. **Hand-edited.** For each `hand-edited` artifact, show its unified diff from the scan, then ask with AskUserQuestion and three options:
	- **Overwrite**: take the plugin's version, losing the local edits the diff shows. Run `upgrade <root> --overwrite <path>`.
	- **Detach**: keep the local version and stop upgrading it. Run `upgrade <root> --detach <path>`.
	- **Skip**: leave it for now. The next upgrade asks again.

7. **Orphans.** An `orphan`'s source, or its kind, is gone, so the run keeps it and never deletes it unasked. For each one, give its line from the scan, then ask with AskUserQuestion, or in plain text when the session has none: "`<path>` is an orphan. Detach, Delete or Skip?" The three options:
	- **Detach**: keep it as the repository's own and stop upgrading it. Run `upgrade <root> --detach <path>`.
	- **Delete**: remove it. Run `git -C <root> rm -r -q <path>`, or `rm -r <root>/<path>` when git does not track it.
	- **Skip**: leave it for now. The next upgrade asks again.

8. **The pre-commit check.** Run `git -C <root> config --get core.hooksPath`. If it prints nothing, the pre-commit check is installed but not active. Ask the user: "Pre-commit check installed but not active: `core.hooksPath` isn't pointed at `.substrate/hooks`. Activate now? (Recommended)". On yes, run `git -C <root> config core.hooksPath .substrate/hooks`. If it names another folder, the repository runs its own hooks: leave it, and say the check runs there only if that folder's pre-commit calls `.substrate/hooks/pre-commit`.

9. **Re-scan.** Run the dry run again and report the final state: the count of each state before and after, the files changed, and anything deferred, such as a skipped hand-edit, an orphan or an untracked file.

## States

- `available`: the plugin offers a template the repository has not taken. Named in the apply run, it is installed.
- `new`: the plugin has an artifact the repository lacks. The run installs it.
- `current`: the repository holds what the plugin writes. Nothing to do.
- `stale`: an older version, or a kind's skill whose kind changed. The run regenerates it.
- `hand-edited`: the files no longer match their stamp. Confirm per file.
- `orphan`: its source or its kind is gone. Kept until the user answers Detach, Delete or Skip.
- `ahead`: newer than the installed plugin. Kept, never downgraded.
- `detached`: the repository owns it. Skipped for good.
- `removed`: an agent or the router that came with the workflow library, once the repository dropped the library. The run deletes it.
- `untracked`, `malformed`, `other`: reported, never acted on.

## Output discipline

- Never act on `--dry-run`.
- Never overwrite a hand-edited file without its own yes.
- Never delete an orphan without its own answer.
- Never downgrade an `ahead` artifact.
- Never change the user's git config without asking.
