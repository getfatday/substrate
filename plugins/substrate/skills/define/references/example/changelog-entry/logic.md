# Changelog entry logic

## Operation: publish

**Inputs:** the entry's file.

**Steps:**

1. Read the entry. Confirm its status is `reviewed`.
2. Add its Summary to the project's `CHANGELOG.md`, under the heading for the next release.
3. Move the entry to `published` through the transition operation, and set nothing else.
4. Say which line of `CHANGELOG.md` it wrote.

**Output:** the changed `CHANGELOG.md` and the entry's path.

## Before: transition

Before a move to `published`, confirm the Summary section holds text. If it is empty, change nothing and say: "Cannot publish: the Summary is empty."

## After: create

Add a row for the new entry, with its title, change and status, to the `## Pending` table of `changelog/index.md`.
