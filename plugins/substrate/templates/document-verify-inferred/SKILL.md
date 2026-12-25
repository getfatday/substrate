---
name: document-verify-inferred
description: "Walk this repository's typed files that carry the inferred marker, which a scanner such as enrich sets when it fills a field by inference, and let the user confirm, correct or skip each one. Use for /document-verify-inferred, to review inferred markers, sign off on enrichment results one file at a time, clean up stale markers lint reports, or list which files still need verification."
argument-hint: "[--kind <kind>] [--path <glob>] [--batch]"
allowed-tools: [Read, Bash, Glob, Grep, AskUserQuestion]
---

# Verify inferred

`inferred: true` is a field every kind takes without declaring it. A scanner sets it when it fills a field by inference instead of from the user. It says that a person has not yet looked at the file. This skill walks every typed file that still carries it and asks the user about each one: Confirm the values and clear the marker, Correct a field and clear the marker, or Skip. It reads the kinds at run time, so no kind or field name is built in.

`scripts/inferred.py` in this skill's folder does the reading and the writing with the repository's own checker, so it binds files exactly as `check` does. Run it as `python3 <this skill's folder>/scripts/inferred.py -C <root> <op>`. Never edit a marked file by hand or with sed. The script changes only the one file it names and leaves every other byte as it was.

## Setup

1. Find the repository root with `git rev-parse --show-toplevel`, else use the current folder.
2. Run `queue`. If it exits 2 and says Substrate is not set up, tell the user in one line that this skill needs a repository with a Substrate manifest, `.substrate/manifest.md`, and kinds, which materialize and define set up. Then stop, and write nothing. On any other exit 2, show its `error:` line and stop.

## Inputs

All optional. Pass each to `queue` as it is.

- `--kind <kind>`: only files of one kind. `--type <kind>` means the same.
- `--path <glob>`: only one file, one folder (`changelog/`) or one glob (`changelog/*.md`).
- `--batch`: list the queue and ask nothing (see Batch).

## The queue

`queue [--kind K] [--path P]` prints JSON and writes nothing: `count`, and `files`, oldest first by the `created` field or else the file's mtime. Each file has `path`, `kind`, `title`, `created`, `age-days` and `candidates`. A candidate is a field that was likely inferred, since the marker does not record which one was. The script picks each link field with a value, then each field the file's `## History` section names, and when there are neither, every link field the kind takes. Each candidate has its `field`, `type`, current `value`, `why` it was picked, and `options`: an enum's values, the files a link may name, or none.

## Walk

Take the files in queue order, one at a time.

1. **Ask about one file.** Name its path first, then its kind and title, then each candidate field with its current value and why it was picked. Offer three answers: Confirm (the values are right), Correct (a value is wrong), Skip (leave it for later). Say that the user can stop at any point. Use AskUserQuestion when the session has it. Otherwise ask in chat, and end the turn there to wait for the answer.
2. **Apply the answer to that file only.** An answer is about the file the question named. A one-word answer such as "confirm" never covers the files still queued. Apply an answer to several files only when the user names them or says so, as in "confirm all of them".
   - **Confirm**: run `confirm <path>`.
   - **Correct**: ask which field to change, listing the candidates first and then the file's other fields its kind declares. Then ask for the new value. Offer the field's `options` when it has any, up to four, and accept free text otherwise. Run `correct <path> <field> <value>`, which writes the value in the quoting the old one used and clears the marker. An exit 2 means the kind refuses the value, and its message names the values the field accepts. Show why, offer those values, and ask again.
   - **Skip**: write nothing.
3. **After every 5 files, offer an early exit.** Ask whether to keep going or stop for now. Stop as soon as the user asks to. The walk keeps no state, so the next run picks up where this one stopped: a confirmed or corrected file no longer carries the marker.

Each write prints `{"path", "changed", "remaining"}`. `changed: false` means the file was already as asked, which is not an error.

## Batch

With `--batch`, run `queue` and ask nothing and write nothing. Print the queue as a table, oldest first:

```
## Inferred-marker queue

{count} files still carry `inferred: true`. Oldest first:

| File | Kind | Age (days) | Candidate fields |
|---|---|---|---|
```

## Summary

When the walk ends, because the queue is done or the user stopped, print the counts of this run:

```
## Verified

- Confirmed: {n}
- Corrected: {n}
- Skipped: {n}
- Remaining with `inferred: true`: {remaining from the last write, or the queue's count}
```

## Rules

- Never write without the user's answer for that file.
- Run it twice and nothing changes: a confirmed file has no marker left to clear.
- Confirming endorses the values. It does not mean they were wrong.
