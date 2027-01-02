---
name: document-lint
description: Find and fix health problems in a repository whose files Substrate types. Covers files that drift from their kind, people named in plain text instead of linked, files no index lists, broken links, stale `inferred` markers, broken supersession links, files behind the ones they depend on and, on request, contradicting files. Use for /document-lint, a portfolio audit, lint, drift, broken links, orphaned docs, mistyped documents, inferred markers, supersession, contradictions, "check for problems" or "tidy up the docs".
user-invocable: true
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, AskUserQuestion]
---

# Document lint

You find and fix eight kinds of problem in a repository whose files Substrate types. Checks 1 to 5 are structural and run by default. Checks 6a, supersession, and 7, files behind their sources, run by default too. Check 6b, the contradiction sweep, runs only with `--semantic`.

This bundle ships two scripts, `scripts/supersession.py` and `scripts/contradiction-cluster.py`. Each runs Substrate's checker, `.substrate/substrate`, which materialize wrote at the repository's root, so neither needs Substrate installed. Run every command from the repository's root.

## Setup

1. Find the repository root with `git rev-parse --show-toplevel`.
2. Read `.substrate/manifest.md`. Its Collections table says which files are which kind, and its Kinds table where each kind is defined. If the file is missing, tell the user that the repository has no typed files yet, and that `/substrate:define` creates the first kind. Then stop, and write nothing.
3. Read each kind the manifest registers: its fields, which of them are `link` or `links` and to which kind, its required sections, and its lifecycle.
4. Find where people live: a kind whose files are people, such as `person`, and the folder its collection names, such as `People/`.
5. Run the checker once and keep its output. Checks 1, 4 and 7 read it.

```bash
python3 .substrate/substrate check
```

## Checks

Run checks 1 to 5, 6a and 7, then give one report. Fix as you go, except where a check says to ask. Ask before you retype a file (1c and 1d). Checks 4 and 5 only report unless the user agrees to a change. Checks 6a and 7 write only with `--fix`.

### Check 1: drift

A file drifts when it no longer matches its kind.

a. **Missing required sections.** `check` reports each as `section-required`. If the file is of its kind and only incomplete, add the section with a TODO line under it, such as `TODO: summarize the change.`
b. **Missing required fields.** `check` reports each as `field-required`. Report it, and fill it in when the file's own text gives the value.
c. **A better kind.** When a file misses its kind's sections, compare its sections and fields with the other kinds. If another kind fits better, say so with the evidence: "This file is a {current}, but it has {evidence}, which a {suggested} holds. Retype it?" Change the discriminator only after the user agrees, and then give the file the new kind's required fields.
d. **Untyped files that share a shape.** Several files no kind binds, with the same headings or the same fields, suggest a kind nobody has defined. Name the files and the shape they share, and suggest `/substrate:define` to make it a kind. Do not type them yourself.

### Check 2: unlinked people

A field that names a person links to that person's file, as a markdown link from the file's folder:

```yaml
owner: "[Lee](../People/lee.md)"
```

The people fields are `author`, `lead`, `owner`, `assignee`, `deciders`, `engineering_leader`, `manager` and `reports-to`. A field the kind declares as a `link` to the people kind holds the person's id instead, Substrate's own link form, and `check` resolves it, so leave it as it is.

For each plain-text value:

- **The person has a file.** Match the value against each person file's `name`, then its file name. Rewrite the value as a link with the right relative path.
- **The person has no file.** Write a short person file in the people folder, named from the person's likely user id, such as `ana.md`, with the name and anything the repository says about them. Add it to the people folder's `index.md`. Then link it.
- **Several names in one value**, such as `owner: Lee, Ana`: split them, resolve each, and write the field as a YAML list of links.

### Check 3: orphaned files

A typed file that no `index.md` lists is invisible to someone browsing the folders.

1. Take every typed file, outside `.substrate/`, `.claude/`, `scripts/` and `docs/`.
2. Collect the links in every `index.md`.
3. A typed file no index links to is orphaned.

If its folder has an `index.md`, add the file to it, in that index's own format. If the folder has none, write one: a title, a line on what the folder holds, a list or table of its files, and a count. When a collection glob such as `changelog/*.md` binds the new index and the manifest's `ignore` list does not name it, first add `<folder>/index.md` to the manifest's `ignore` list, as define does for the indexes it writes. Otherwise `check` reads the index as a file of the kind, and the guard refuses it. If the file is in the wrong folder for its kind, suggest the folder its kind's collection names.

### Check 4: links

Every field a kind declares as `link` or `links` must name an existing file of the target kind. `check` reports a value that names none as `link-unresolved`. The reserved fields every kind takes, `supersedes`, `superseded-by`, `contradiction-with` and `depends-on`, may name any file: check 6a reads the first two, and check 7 the last.

A link names an instance by its id, which is its `name` field or else its file name. A wikilink `[[path]]` from the root and a markdown link from the file's folder name a file too.

For a broken link, report the file, the field and the value. Offer three ways out: find the intended file by its name or title and write its id, let the user give the right one, or empty the field and set `inferred: true` so `/document-verify-inferred` asks about it later. A repository that uses aliases can make a link look broken when it is not, so treat each one as a candidate and confirm it with the user before you rewrite it.

### Check 5: stale inferred markers

`inferred: true` says that a script or a model filled in some of the file, and a person has not confirmed it yet.

1. Find each typed file whose frontmatter holds `inferred: true`.
2. Take its age from `created:` or `date:` in its frontmatter, else from the date of the commit that added it, else from its modification time.
3. A marker older than 30 days is stale. Group the stale files by kind.

Never remove a marker yourself. Recommend `/document-verify-inferred`, or `/document-verify-inferred --type <kind>` for one kind at a time, which walks the files one by one.

### Check 6a: supersession

A file that replaces another names it in `supersedes`, and the replaced file names its successor in `superseded-by`. Run the scan, with `--type <kind>` to keep to one kind:

```bash
python3 .claude/skills/document-lint/scripts/supersession.py scan --portfolio .
```

It reports `missing-back-link` (a file supersedes another that does not name it back), `missing-forward` (the reverse), `orphan-forward` and `orphan-back-link` (a link names no file), and `cycle` (supersedes leads back to where it started), or `# clean`.

Without `--fix`, the violations go into the report and nothing is written. With `--fix` (`/document-lint --supersession --fix`), run:

```bash
python3 .claude/skills/document-lint/scripts/supersession.py fix --portfolio .
```

For each missing-back-link and missing-forward pair it writes the missing half, as the other file's id, and `supersedes-propagated: true` on the successor. It sets the replaced file's status to `superseded` only when its kind's lifecycle has that state and reaches it from the file's state. It refuses cycles, orphans, and a pair whose missing half would overwrite a link to another file, and its JSON counts them under `refused` and names each refused file, with the reason, under `refusals`. A second run writes nothing. Report each refused file as needing a person, with its reason: break the cycle, or restore or clear the link.

### Check 6b: contradictions

Two related files can state facts that cannot both be true, while each passes every other check. This sweep runs only with `--semantic`.

Group the files that may be related:

```bash
python3 .claude/skills/document-lint/scripts/contradiction-cluster.py --portfolio .
```

Then:

1. Read the clusters. Add `--type <kind>` to keep to one kind, and `--min-shared N` to need more shared links. It calls no model and writes nothing. Two files are related when the link fields their kinds declare share at least 3 targets, or their `tags`, `topics` or `categories` share an entry, and related files join one cluster. It prints JSON: `stats` (`total_docs_scanned`, `total_clusters`, `estimated_total_tokens`, `truncated`) and `clusters` (`id`, `docs`, `types`, `shared_links`, `shared_topics`, `score`, `estimated_tokens`, `truncated`).
2. **With `--dry-run`**, stop here. Report the cluster count and the estimated tokens from `stats`. Judge nothing, and write nothing.
3. **Otherwise**, judge each cluster with the prompt in `references/contradiction-prompt.md`, which also sets its time limit and how to check what comes back. Skip a cluster whose `estimated_tokens` is over 20,000.
4. For each contradicting pair, add the other file's id to `contradiction-with` on both files, as a list, and set `inferred: true` on both. The marker is required: without it `/document-verify-inferred` never shows the pair to a person.

Never resolve a contradiction yourself. Report how many files gained a `contradiction-with`, and suggest `/document-verify-inferred`. Run `--dry-run` before any live sweep, and if it reports more than 20 clusters, suggest narrowing it with `--type` or `--min-shared 4` first.

### Check 7: files behind their sources

A file names the files it is written from in `depends-on`, one link or a list. `check` prints a note for each file that is `behind` one of them: that file changed, in whatever session, and this one has not changed since. Once a file has a `checked-at`, only a new one counts, so a typo mended there settles nothing. A file that `depends on` one that is behind waits for it.

Without `--fix`, the notes go into the report and nothing is written. With `--fix` (`/document-lint --behind --fix`):

1. Take a file whose note says it is `behind` one it depends on, never one that waits. A note about a file made from others names its own step and is no part of this check.
2. Read what changed, with the `git diff` command the note gives, then the whole file that is behind.
3. If the change makes something in the file wrong or incomplete, correct that and nothing else. If the right text is a choice the source does not settle, ask the user. Then set `checked-at` as the note says: always in a file that has one, and in any other only when the file still holds as it is.
4. Commit that file, when the user lets you commit. Then run `check` again, since the files that waited for it may now be behind.
5. Stop when no note says that a file is `behind` one it depends on, and report each file you changed and each that still held.

Add `depends-on` to a file only when the user says what it is written from.

## Report

After the checks and the fixes, report in this shape, leaving out a table with no rows:

```
## Document lint results

### Fixed
- {n} people links written ({m} new person files)
- {n} orphaned files added to an index
- {n} missing sections stubbed with a TODO
- {n} broken links repaired

### Needs Review
- {n} files that may be the wrong kind
- {n} groups of untyped files that suggest a new kind
- {n} links still broken
- {n} files with `inferred: true` older than 30 days

### Drift
| File | Kind | Better kind | Evidence |

### New kind candidates
| Shape | Files | Examples |

### Broken links
| File | Field | Value | What to do |

### Stale inferred markers
| File | Kind | Age (days) | What to do |

### Supersession
| File | Violation | Detail | What to do |

### Behind their sources
| File | Depends on | What changed there | What to do |

### Contradictions (with --semantic)
| Cluster | Files | Pairs flagged | Estimated tokens |
```

## Scope

By default, lint the whole repository with checks 1 to 5, 6a and 7. A path, such as `/document-lint notes/`, keeps every check to that folder, and the scripts' findings to the files under it. A flag runs one check:

- `--drift`: check 1
- `--people`: check 2
- `--orphans`: check 3
- `--wikilinks`: check 4
- `--inferred`: check 5
- `--supersession`: check 6a, with `--fix` to write the missing halves
- `--behind`: check 7, with `--fix` to bring each file up to date
- `--semantic`: check 6b, with `--dry-run` to count clusters and tokens and judge nothing

`--type <kind>` keeps any of them to one kind, and passes through to both scripts.

Every check reads the kinds at run time, so it works for any kind the repository defines. The supersession and contradiction checks read `supersedes`, `superseded-by`, `supersedes-propagated`, `contradiction-with` and `inferred`, the reserved fields every kind takes without declaring them.
