---
name: list-types
description: List the kinds of file this repository defines, where each one's files live, and whether each kind's skill is generated, stale, edited or missing. Use for /list-types, "what kinds do we have", or to see which kinds' skills need an upgrade.
argument-hint: "[--repo <path>]"
allowed-tools: [Read, Bash, Glob, Grep]
---

# List the kinds

You show every kind this repository defines, one row each. The run only reads: it writes nothing.

1. Read the arguments: `--repo <path>` for a repository other than the current folder. Find its root with `git -C <repo> rev-parse --show-toplevel`, or use the folder itself when it is not a git repository.
2. If `<root>/.substrate/manifest.md` does not exist, Substrate is not set up there. Say so in one line. If `<root>/.config/documents/types/` holds the document plugin's type definitions, show them in the table of step 4, one row per `<name>.md`: its `display` and `description` from its `## Identity`, its location from `.config/documents/root.md`, Skill `missing` and Status `disabled`, since Substrate defines no kind for it yet, and Custom logic `yes` when `<name>.skill.md` sits beside it. Say `/substrate:define <name>` turns one into a kind. Then stop.
3. Run the command from this skill's folder:

	```bash
	python3 <this skill's folder>/scripts/run.py list-types --root <root>
	```

	It prints a table, then a line that counts the kinds, the generated skills and the stale ones. It exits 2 when the manifest does not load, with the reason on stderr: show the reason and stop.
4. Show the table as it printed it. Then explain in plain words only what needs a person:
	- **Skill.** `generated` is current. `stale` means the kind or Substrate changed since the skill was written: `/substrate:upgrade` writes it again. `edited` means a person changed it, and upgrade keeps it. `missing` means the kind lists triggers and has no skill: upgrade writes one. `none` means the kind lists no triggers, so it has no skill. The state is the one upgrade gives, so the two never disagree.
	- **Features.** `C` the kind hosts children, `F` a section may move to its own file, `H` another kind hosts it, `L` it has a lifecycle.
	- **Custom logic.** The count of operations, hooks and subscriptions its logic file, `.substrate/kinds/<name>/logic.md`, declares.
	- **Status.** `disabled` means the kind does not load. Run `python3 .substrate/substrate check` and show the line it prints for the kind.
5. End with the count line. When a skill is stale or missing, offer `/substrate:upgrade`.
