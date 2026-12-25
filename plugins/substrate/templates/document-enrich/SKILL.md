---
name: document-enrich
description: Propose values for a kind's link fields and write the ones the user confirms. Use for /document-enrich, to backfill missing links such as a project or a parent, to repair links written as wikilinks or paths that check reports as unresolved, to apply a reviewed proposals file, or to list the links of a kind that name nothing.
argument-hint: "[scan] <kind> [--field <name>] | apply [<file>] | list-orphans <kind>"
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep]
---

# Enrich

A kind's link fields are its relationships: each names an instance of another kind by its id, the instance's `name` field or else its file's stem. You fill the ones that are missing and repair the ones that name nothing, through a proposals file the user reviews. Nothing is written until the user confirms a proposal.

The enricher is `scripts/enrich.py` in this skill's folder. It needs nothing installed. Every operation below takes the kind's name, or the proposals file, from the request. No kind or field name is built into this skill.

## Setup

1. Find the repository root with `git rev-parse --show-toplevel`, or use the current folder outside git.
2. Confirm `.substrate/manifest.md` exists at the root. If it does not, tell the user that Substrate is not set up here, so no kind is defined to enrich, and stop.
3. The kind must be one the manifest's Kinds table registers. If the user named none, list the registered kinds that declare a `link` or `links` field and ask which one.

## Operations

Route the request to one of three operations. With only a kind named, scan.

### scan: propose values

1. Run the enricher and keep what it prints:

	```bash
	mkdir -p <root>/.substrate/enrich
	python3 <this skill's folder>/scripts/enrich.py --root <root> --kind <kind> [--field <field>] > <root>/.substrate/enrich/<kind>-<YYYY-MM-DD>.yaml
	```

	Exit 2 means the run could not start: show its stderr line, such as a kind the manifest does not register, and stop. A `warning:` line on stderr names a setting in the kind's logic file that keeps its default. Show it.
2. Summarize the file: the number of proposals, and how many are `high`, `medium`, `low` and `none`. Show the strongest few as a table: file, field, proposed value or target to create, confidence.
3. If the kind declares no link field, say so: enrich has nothing to propose until the kind declares a `link` or `links` field with a `target`.
4. Tell the user how to go on: change `confirmed: false` to `true` on each proposal to apply, then ask for apply. The file stays in `.substrate/enrich/` for review.

Each proposal says what it is in `reason` and `confidence`. A missing value gets the best match among the target kind's instances (`fuzzy_match`), or, when nothing scores enough, a target to create, named from the file (`no_match`, confidence `none`). A value written as a wikilink or a path that names an existing instance is normalized to its id (`normalize_legacy_wikilink`, `high`). One that names nothing proposes creating that target (`low`). A value that already names an instance gets no proposal, so a second scan after apply proposes nothing new.

### apply: write the confirmed proposals

1. Take the file the user names, or else the newest file in `.substrate/enrich/`.
2. Run the enricher, with `--dry-run` first when the user wants to see the counts before anything is written:

	```bash
	python3 <this skill's folder>/scripts/enrich.py --root <root> --apply <file> [--dry-run]
	```

3. Report its last line: how many proposals were applied, skipped (not confirmed) and created. Exit 1 means some could not be applied. Show each `error:` line from stderr, such as an instance that no longer exists.
4. Every file apply touches carries `inferred: true`, and so does each target it creates, in the first state of its kind's lifecycle and where the manifest places that kind. If apply created a target, recommend running `python3 .substrate/substrate check` to fill its required fields.
5. **Follow-up.** Whatever apply reports, even 0 applied, recommend running `/document-verify-inferred --kind <kind>` so the user confirms each `inferred: true` value, now or once the proposals are confirmed and applied.

### list-orphans: links that name nothing

A pure read. It writes nothing and does not run the enricher.

1. Run Substrate's check on the repository: `python3 <root>/.substrate/substrate check --root <root>`.
2. Keep the `link-unresolved` lines for files of the kind, one per link field value that names no instance.
3. Report them as a table, or say that no link of the kind is orphaned:

	| File | Field | Names | Exists |
	|---|---|---|---|

	Offer a scan of the kind: it proposes a repair for each of them.

## Tuning a kind

The kind's owner tunes how the scan matches in the `## Enrichment` table of the kind's logic file, `.substrate/kinds/<kind>/logic.md` beside its definition. `references/enrichment.md` in this skill's folder holds the settings and worked examples. Without a logic file, or without the table, the defaults hold.
