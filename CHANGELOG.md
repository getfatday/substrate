# Changelog

What changed for people who use Substrate, newest first. Run `/substrate:upgrade` in a repository that uses Substrate to bring its files up to date.

## 0.10.3

### Fixed

- **`/ketchup` has its handwritten text again.** The generated text did as well in tests, but the handwritten skills are what we measure generated ones against, so they stay. You have nothing to do.

## 0.10.2

### Fixed

- **`/ketchup` has a new text.** It still catches you up and lists each decision that waits on you. In tests beside the old text it did as well, with replies about as long. It is the first skill whose text is generated from the event model.

## 0.10.1

### Fixed

- **A broken symbolic link no longer stops `check`.** `check` crashed on a link to a missing file, so it checked nothing. Now it checks every other file. When a collection covers the link, one line names it, and the check still passes. The other commands that read your files, such as `/substrate:define` and `/substrate:map`, no longer crash on it either.

## 0.10.0

### New

- **Every change is released as soon as it is ready.** Each version now has its own tag, a [GitHub release](https://github.com/getfatday/substrate/releases) and an entry in `CHANGELOG.md` that says what changed for you. Before, changes waited for a daily release and had no notes.
