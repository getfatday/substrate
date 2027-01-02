"""Git's side of a host's runtime contract: the files a commit will hold, and turning the pre-commit check on.

`check --staged` checks what `git commit` is about to record, not the working tree: a file staged
broken and then fixed without staging is refused, and the reverse passes. staged() copies the
index's files into a temporary folder, and points git at the host's repository with a copy of its
index, so the status rule compares the index with HEAD and git writes nothing in the host.

The pre-commit hook (`.substrate/hooks/pre-commit`) runs only once git's own hooks folder calls it, or
`core.hooksPath` names its folder, and a clone brings neither. clone() says how one stands:

    on        git runs Substrate's check
    off       git runs no hook at all here, so the check can be turned on
    theirs    git runs hooks that somebody chose: a folder that core.hooksPath names at any level, such as
              husky's, or an active hook in `.git/hooks`. Kept as it is

turn_on() turns an `off` clone `on` with one file, SHIM in `.git/hooks`, as `substrate commit-check` does
for a person, a script such as npm's `prepare`, or the start of a session where the host took the
part `commit-check`. It sets no core.hooksPath: that would make `pre-commit install` refuse, and would turn
off each hook that lands in `.git/hooks` later. husky's own setting and `pre-commit install` still win over the file.

inactive() says in one line that the check is off and how to turn it on, which materialize prints
when it ends. It changes nothing, and the line tells the agent to ask the user first. When the check
stays off for hooks somebody chose, it says so too, since CI then is the only commit check.

materialize makes it so for a host whose core.hooksPath names a folder of its own inside the host
(merged()): it puts one line that runs Substrate's pre-commit right after that hook's shebang, and
keeps every line the host wrote. A hook that already runs Substrate's is left alone, so a re-run
changes nothing. A folder outside the host, such as `~/.githooks`, and `.git/hooks`, which git does
not version, are not the host's to change, so inactive() still names them.
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import git
from .git import GitError

HOOKS = ".substrate/hooks"
PRE_COMMIT = f"{HOOKS}/pre-commit"
MARKER = "substrate/hooks/pre-commit"  # in a hook that runs Substrate's
TURN_ON = "python3 .substrate/substrate commit-check"
# What turn_on() writes as `.git/hooks/pre-commit`. Every worktree of the clone runs it, each with the checker it holds.
SHIM = f"""#!/bin/sh
# Runs Substrate's check before each commit. `{TURN_ON}` wrote this file.
# To turn the check off in this clone, put `exit 0` above the next line. A file that is gone can come back.
[ ! -f {{hook}} ] || exec sh {{hook}}
"""


def changed(root: Path) -> set[str]:
    """The paths under the root, relative to it, that the index changes from HEAD: every staged one before the first commit."""
    born = git.line(root, "rev-parse", "--verify", "-q", "HEAD", refused="")
    return set(git.words(root, "diff", "--cached", "--name-only", "--no-renames", "--relative", "-z", "HEAD", "--") if born else git.words(root, "ls-files", "-z"))


@contextmanager
def staged(root: Path) -> Iterator[Path]:
    """The root as the index holds it: a temporary copy of the index's files, with git pointed at
    the host's repository and a scratch copy of its index for as long as the block runs."""
    root = root.resolve()
    prefix = git.line(root, "rev-parse", "--show-prefix")
    git_dir = Path(root, git.line(root, "rev-parse", "--git-dir")).resolve()
    index = Path(root, git.line(root, "rev-parse", "--git-path", "index")).resolve()  # honors GIT_INDEX_FILE, as in a hook
    saved = {k: os.environ.get(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    with tempfile.TemporaryDirectory(prefix="substrate-staged-") as tmp:
        tree = Path(tmp, "tree")
        tree.mkdir()
        scratch = Path(tmp, "index")
        if index.is_file():
            shutil.copyfile(index, scratch)
        os.environ.update(GIT_DIR=str(git_dir), GIT_WORK_TREE=str(tree), GIT_INDEX_FILE=str(scratch))
        try:
            # `-u` records each copy's times in the scratch index, and git trusts a time only when it is older than the
            # index, so later git calls need not read every file again. Nothing changes the copy after this.
            git.run(tree, "checkout-index", "--all", "--force", "-u")
            if scratch.is_file():
                os.utime(scratch, (late := time.time() + 60, late))
            yield tree / prefix
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


@dataclass(frozen=True)
class Clone:
    """How a clone stands to the check before a commit."""

    stands: str  # on, off or theirs
    hook: str  # Substrate's pre-commit, from the top of the work tree, where git runs a hook
    folder: Path  # the hooks folder git reads
    where: str = ""  # whose hooks git runs, when they are somebody's


def clone(root: Path) -> Clone | None:
    """How this clone stands, or None outside git or where the root holds no hook of Substrate's."""
    root = root.resolve()
    try:
        top = Path(git.line(root, "rev-parse", "--show-toplevel")).resolve()
    except GitError:
        return None
    ours = (root / HOOKS).resolve()
    if not (ours / "pre-commit").is_file():
        return None
    hook = os.path.relpath(ours / "pre-commit", top)
    value = git.line(root, "config", "--get", "core.hooksPath", refused="")
    if value:
        folder = (top / os.path.expanduser(value)).resolve()
        if folder == ours:
            return Clone("on", hook, folder)
        where = f"core.hooksPath, `{value}`"
    else:
        folder = (root / git.line(root, "rev-parse", "--git-common-dir")).resolve() / "hooks"
        active = sorted(p.name for p in folder.glob("*") if p.is_file() and not p.name.endswith(".sample") and os.access(p, os.X_OK)) if folder.is_dir() else []
        if not active:
            return Clone("off", hook, folder)
        where = f"`{os.path.relpath(folder, top)}`, which holds {', '.join(f'`{n}`' for n in active)}"
    own = folder / "pre-commit"
    if own.is_file() and MARKER in own.read_text(encoding="utf-8", errors="replace"):
        return Clone("on", hook, folder)  # the host's own pre-commit runs Substrate's
    return Clone("theirs", hook, folder, where)


def inactive(root: Path) -> str | None:
    """The line that says the pre-commit check is off in this clone and how to turn it on, or None when it is on. It changes nothing."""
    here = clone(root)
    if here is None or here.stands == "on":
        return None
    if here.stands == "off":
        return (
            "Substrate: the pre-commit check is installed but not active, since a clone brings no git hook. "
            "Ask the user before you turn it on: \"Activate Substrate's pre-commit check now? (Recommended)\". "
            f"On yes, run `{TURN_ON}`, which adds one file to this clone's `.git/hooks`. Until then, run `python3 .substrate/substrate check` before each commit."
        )
    return (
        f"Substrate: git runs this clone's hooks from {here.where}, so Substrate's pre-commit check is off here. "
        f"Run `python3 .substrate/substrate check` before each commit, or call `{here.hook}` from that folder's pre-commit."
    )


def turn_on(root: Path) -> bool:
    """Make git run the check in a clone where it runs no hook, and say whether this did it. A
    pre-commit that is there and not active was turned off by somebody, so it stays."""
    here = clone(root)
    if here is None or here.stands != "off":
        return False
    here.folder.mkdir(parents=True, exist_ok=True)
    try:
        file = os.open(here.folder / "pre-commit", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o777)  # less the umask, as git's own
    except FileExistsError:
        return False
    with os.fdopen(file, "w", encoding="utf-8", newline="\n") as f:
        f.write(SHIM.format(hook=shlex.quote(here.hook)))
    return True


def main(argv: list[str]) -> int:
    """`substrate commit-check`. What it did goes to stdout, which a session's start hands to the agent, and why it did
    nothing to stderr, which nobody sees there."""
    parser = argparse.ArgumentParser(prog="substrate commit-check", description="Run Substrate's check before each commit in this clone. A clone that has git hooks of its own stays as it is.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    root = parser.parse_args(argv).root
    if turn_on(root):
        print("Substrate's check now runs before each commit in this clone, from `.git/hooks/pre-commit`.")
    elif (here := clone(root)) and here.stands == "theirs":
        print(inactive(root), file=sys.stderr)
    return 0


def merged(root: Path) -> tuple[Path, str] | None:
    """The host's own pre-commit and its text with Substrate's check run first, or None to leave
    it: no git, no core.hooksPath, a folder that is Substrate's or outside root, no regular
    pre-commit there, or one that already runs Substrate's.

    The check's line goes right after the shebang, as the hook's first command, and `|| exit 1`
    refuses the commit when it does. git runs a hook from the top of the work tree, so the line
    names Substrate's hook from there.
    """
    root = root.resolve()
    try:
        top = Path(git.line(root, "rev-parse", "--show-toplevel")).resolve()
    except GitError:
        return None
    value = git.line(root, "config", "--get", "core.hooksPath", refused="")
    if not value:
        return None
    folder = (top / os.path.expanduser(value)).resolve()
    hook = folder / "pre-commit"
    if folder == (root / HOOKS).resolve() or not folder.is_relative_to(root) or hook.is_symlink() or not hook.is_file():
        return None
    try:
        text = hook.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None
    if MARKER in text:
        return None
    line = f"sh {shlex.quote(os.path.relpath(root / PRE_COMMIT, top))} || exit 1  # Substrate's check --staged, added by materialize\n"
    first, _, rest = text.partition("\n")
    return hook, (f"{first}\n{line}{rest}" if first.startswith("#!") else line + text)
