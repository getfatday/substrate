---
name: bring-in
description: Bring in files that were written without Substrate, such as notes, exported pages or an old docs folder, as files of a kind this repository defines, with every line of them kept. Use for /bring-in, to turn existing documents into decision records or runbooks, or to fix the files that fail their checks after a kind was mapped or defined over them.
argument-hint: "[<file or folder> ...] [as <kind>]"
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep]
---

# Bring files into a kind

You turn files that already exist into files of a kind. You decide what each part of a file is, and the script moves the text, so nothing is retyped. It refuses to write a file that would lose a line of the original or fail a rule of its kind.

`scripts/run.py` is in this skill's folder. Run it from the root of the repository the files go into. That repository needs a `.substrate/manifest.md`: without one, offer `/substrate:map`, or `/substrate:define` for a single kind, and stop.

## Draft

1. Pick the kind from the manifest's Kinds table. When the user named none, read a file or two and choose the kind whose description and sections fit. When none fits, or the kind the user named would leave its main sections empty or hold text that does not answer them, say so before you draft, offer `/substrate:define`, and stop unless they told you to go ahead: a file can pass its checks and still be the wrong kind. Files of different kinds go in separate runs.
2. A Word file, a PDF, a web page or an export that is not text comes in as markdown. Convert it into a new file outside the repository first, and compare the two yourself, since the script only sees the markdown.
3. Run `python3 .substrate/substrate check` and keep the output for step 8. Then run the script and keep what it prints, in a scratch folder and not in the repository:

	```bash
	python3 <this skill's folder>/scripts/run.py --kind <kind> <file or folder>... > <draft>.json
	```

	With no file named, it takes the kind's own files that fail their checks, which is what mapping or defining a kind over old files leaves.
4. Read the kind's definition, whose path is in the manifest, and each file. Edit the entry of each file until its `todo` is answered:
	- `sections` holds the new file's sections in order. Each `heading` takes the file's text from its `line` to the next line another entry names. Rename a heading to the kind's section it answers, move an entry to change the order, add one to split the text at a line, or take one out so its text joins the section above it. The outline gives each heading's line. A heading that you rename stays in the text, one level down. A heading of the file's own that the kind does not list may stay as a section, unless the kind's rules include `sections-closed`. The text moves by whole lines, so a paragraph that answers two sections goes under the one it mostly answers.
	- `fields` holds what to add to the frontmatter. Take each value from the file. A date the file does not give may come from git, but the commit that first copied old files in dates the copy, not the work: say which date you used. A status is what the file shows is true now, not where a new file would start.
	- A required section with no lines of its own in the file gets a `text` instead of a `line`. Say there that the original has no such section, and name the section that touches on it, if one does. Never write the missing content yourself.
	- `to` is where the new file goes, by the naming rule in the kind's `create.md`, beside its definition.
	- Take out an entry whose file is not of this kind, or whose `todo` says it cannot be read, and name it in your report.
5. Run the script with `--apply <draft>.json --dry-run`, and fix each `refuse` line in the draft. Do not change an original to make it pass.

## Show it, then write it

6. Show the user one row per file: where it goes, the values you chose with what each is based on, and the sections you added because the file does not cover them. For more than ten files, show the three least certain in full and count the rest. End with "Reply yes to write them, or tell me what to change." When the user already told you to go ahead, skip the question.
7. Run the script with `--apply <draft>.json`. Exit 1 means some files were refused, and the rest were written.
8. Run `python3 .substrate/substrate check` and compare it with step 3. When the new file's folder holds an `index.md`, add each file to it, as the kind's `create.md` says.
9. Report what was written, what was refused and why, and each `link` line: a relative link that no longer leads anywhere from the new place. Fix those links when the user agrees. The `write` line names each value or text that was not in the original, which is why the file is marked `inferred: true`. Repeat those names, so a person can confirm it and take the mark off.

An original that moved to a new path is still where it was. Say so. Remove one only when the user says to, and only when git holds it or it was copied elsewhere.
