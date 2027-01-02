"""Git's side of a host's runtime contract: the files a commit will hold, and turning the pre-commit check on.

`check --staged` checks what `git commit` is about to record, not the working tree: a file staged
broken and then fixed without staging is refused, and the reverse passes. staged() copies the
index's files into a temporary folder, and points git at the host's repository with a copy of its
index, so the status rule compares the index with HEAD and git writes nothing in the host.

The pre-commit hook (`.substrate/hooks/pre-commit`) runs only once `core.hooksPath` names its
folder, and git does not carry that setting in a clone. inactive() says so in one line, which
materialize prints when it ends, and the upgrade skill asks about it. Neither changes the user's
git config: when setting the path would turn the check on, the line tells the agent to ask the user
first, and gives the command to run on a yes:

    already ours          nothing to say
    another path set      the host's own hooks folder, such as husky's, at any config level: kept
    an active hook in     setting core.hooksPath would turn it off: kept
      .git/hooks
    otherwise             ask, then `git config core.hooksPath .substrate/hooks`, relative, so it
                          holds in every worktree of the clone

When the check stays off for a hooks folder the host chose, inactive() says so too, since CI then is
the only commit check. It stays quiet when the host's own pre-commit already runs
Substrate's.

materialize makes it so for a host whose core.hooksPath names a folder of its own inside the host
(merged()): it puts one line that runs Substrate's pre-commit right after that hook's shebang, and
keeps every line the host wrote. A hook that already runs Substrate's is left alone, so a re-run
changes nothing. A folder outside the host, such as `~/.githooks`, and `.git/hooks`, which git does
not version, are not the host's to change, so inactive() still names them.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

HOOKS = ".substrate/hooks"
PRE_COMMIT = f"{HOOKS}/pre-commit"
MARKER = "substrate/hooks/pre-commit"  # in a hook that runs Substrate's


class NotGit(Exception):
    """The folder is not inside a git work tree."""


def _git(root: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if check and result.returncode:
        raise NotGit(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout.strip() if result.returncode == 0 else ""


def changed(root: Path) -> set[str]:
    """The paths under the root, relative to it, that the index changes from HEAD: every staged one before the first commit."""
    if _git(root, "rev-parse", "--verify", "-q", "HEAD", check=False):
        out = _git(root, "diff", "--cached", "--name-only", "--no-renames", "--relative", "-z", "HEAD", "--")
    else:
        out = _git(root, "ls-files", "-z")
    return {p for p in out.split("\0") if p}


@contextmanager
def staged(root: Path) -> Iterator[Path]:
    """The root as the index holds it: a temporary copy of the index's files, with git pointed at
    the host's repository and a scratch copy of its index for as long as the block runs."""
    root = root.resolve()
    prefix = _git(root, "rev-parse", "--show-prefix")
    git_dir = Path(root, _git(root, "rev-parse", "--git-dir")).resolve()
    index = Path(root, _git(root, "rev-parse", "--git-path", "index")).resolve()  # honors GIT_INDEX_FILE, as in a hook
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
            _git(tree, "checkout-index", "--all", "--force", "-u")
            if scratch.is_file():
                os.utime(scratch, (late := time.time() + 60, late))
            yield tree / prefix
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def inactive(root: Path) -> str | None:
    """The line that says the pre-commit check is off in this clone and how to turn it on, or None when it is on. It changes nothing."""
    root = root.resolve()
    try:
        top = Path(_git(root, "rev-parse", "--show-toplevel")).resolve()
    except (NotGit, FileNotFoundError):
        return None
    ours = (root / HOOKS).resolve()
    if not (ours / "pre-commit").is_file():
        return None
    value = _git(root, "config", "--get", "core.hooksPath", check=False)
    if value:
        folder = (top / os.path.expanduser(value)).resolve()
        if folder == ours:
            return None
        where = f"core.hooksPath, `{value}`"
    else:
        folder = (root / _git(root, "rev-parse", "--git-common-dir")).resolve() / "hooks"
        active = sorted(p.name for p in folder.glob("*") if p.is_file() and not p.name.endswith(".sample") and os.access(p, os.X_OK)) if folder.is_dir() else []
        if not active:
            rel = os.path.relpath(ours, top)
            return (
                f"Substrate: the pre-commit check is installed but not active, since `core.hooksPath` is not set to `{rel}`. "
                f"Ask the user before you change their git config: \"Activate Substrate's pre-commit check now? (Recommended)\". "
                f"On yes, run `git config core.hooksPath {rel}`. Until then, run `python3 .substrate/substrate check` before each commit."
            )
        where = f"`{os.path.relpath(folder, top)}`, which holds {', '.join(f'`{n}`' for n in active)}"
    hook = folder / "pre-commit"
    if hook.is_file() and MARKER in hook.read_text(encoding="utf-8", errors="replace"):
        return None  # the host's own pre-commit runs Substrate's
    return (
        f"Substrate: git runs this clone's hooks from {where}, so Substrate's pre-commit check is off here. "
        f"Run `python3 .substrate/substrate check` before each commit, or call `{os.path.relpath(ours / 'pre-commit', top)}` from that folder's pre-commit."
    )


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
        top = Path(_git(root, "rev-parse", "--show-toplevel")).resolve()
    except (NotGit, FileNotFoundError):
        return None
    value = _git(root, "config", "--get", "core.hooksPath", check=False)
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
