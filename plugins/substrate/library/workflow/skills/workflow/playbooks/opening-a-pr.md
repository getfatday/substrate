### Opening a PR

Invoked at the end of every other playbook.

Work from a git worktree off trunk, and keep unrelated work out of it. Rebase into small, landable commits. Run `/deslop` from `cursor-team-kit` over the diff before commit.

Title: `type(scope): subject`, naming a real symbol when one carries the change. Body: a one-minute briefing under 40 lines with these `##` headings in order, dropping empty ones: `## Why`, `## What changed`, `## Scope`, `## Tradeoffs` (only rejected alternatives a reviewer would otherwise ask about), `## Blast radius`, `## Verification`. Write the body from `templates/pr-description.md` to `docs/prs/<branch>.md` and pass it with `--body-file`, or as the PR tool's body. When a plan holds the PR, link it on the template's `Plan:` line by its GitHub URL, `https://github.com/<owner>/<repo>/blob/<default branch>/<path>`, since GitHub resolves no relative link in a PR body, and write `Description: [PR <id>](<the body's URL>)` in place of the `Description:` line of the plan's PR section. Otherwise drop the `Plan:` line. Where the repository has `.substrate/`, run `python3 .substrate/substrate check --as pr-description <body file>` from its root and fix each violation it reports. If it says `pr-description` is this host's own kind, it checked nothing and nothing needs fixing. If it exits 2, this host does not register `pr-description`: say so in the reply.

Stack follow-ups by base branch. Open PRs ready, through the run's PR tool with `draft: false`. Without one, use `gh pr create` without `--draft`, or `origin pr create --status open` when Origin's CLI resolves the repository. Opening a PR does not start a babysit.
