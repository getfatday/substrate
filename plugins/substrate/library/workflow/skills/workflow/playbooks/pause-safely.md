### Pause safely

**You own a clean stop. Leave a checkpoint a cold-start agent can resume from.** This is explicit only. On "keep going", "going to bed, keep going", or "don't stop", do not pause.

1. Stop at a safe boundary. Finish the current atomic step or back out of it. Start nothing new, and cancel any nested subagents.
2. Take no irreversible action to pause. No PR and no push unless you already had one out.
3. Write the resume note off-context, from `templates/resume-note.md`. Keep its headings and replace each `<...>`. Capture intent, what you were doing, progress and what's verified, current state, next steps, key files, and gotchas. Write it to `RESUME.md` at the repository root, where step 4 commits it. For the compaction trigger write it to a file like `/tmp/<slug>-resume.md` instead. If a show-me-your-work trail exists, point at it instead of duplicating it. Where the repository has `.substrate/`, run `python3 .substrate/substrate check --as resume-note <note path>` from its root and fix each violation it reports. If it says `resume-note` is this host's own kind, it checked nothing and nothing needs fixing. If it exits 2, this host does not register `resume-note`: say so in the reply.
4. Make the work durable. Commit uncommitted edits, every file and the note included, as one clear `wip:` commit on the current branch so nothing is lost, and never skip the hook. Where the repository has `.substrate/`, run `python3 .substrate/substrate check` first: a typed file it fails is committed too, and the commit body names the file and the rule it fails. If the tree is broken, say so in the commit body in one line.

**Reply:** where you are in the loop, what's on disk versus still in your head (paths, no diff dumps), the commits you made and whether the tree is clean, and the first action on resume. This is a pause, not a final report.
