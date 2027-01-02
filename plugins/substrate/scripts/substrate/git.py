"""The adapter for what a repository's commits hold, and the only module that starts git.

A commit holds files, so an item here is a file as one commit has it, HEAD unless another is named. A bookmark is a
commit's id. What changed since one is each file that differs from it now, edits no commit holds yet included. Such an
edit is told again until a commit holds it, and as a new event each time the file is saved.

`check` asks what a file said before, since a status change is a difference between two versions of it. The files at
hand are the version after, and git has the one before in every clone. A file renamed since goes by its name now.

A caller with a git command of its own, such as a commit or a setting, runs it through run() or line().
"""
from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .adapter import Adapter, Answer, Event, Item, NoAnswer, Said
from .files import utc


REMOTE = re.compile(r"^(?!file:)(?:[\w+]+://[^/]+/|[^/:]+:)(?:.*/)?([^/]+/[^/]+?)(?:\.git)?/?$")  # the last two words of an address, such as git@github.com:ada/shop.git
NONE = "0" * 40  # git's word for no text, or one it has not stored


class GitError(NoAnswer):
    """Git refused a command, or this machine has no git. It reads as what git said."""


def run(root: Path, *args: str, stdin: bytes = b"", index: str | None = None) -> bytes:
    """What a git command prints. `index` is a file to use in place of the repository's own index."""
    env = {**os.environ, "GIT_INDEX_FILE": index} if index else None
    try:
        done = subprocess.run(["git", "-C", str(root), *args], input=stdin, capture_output=True, env=env)
    except FileNotFoundError:
        raise GitError("this machine has no `git` command") from None
    if done.returncode:
        raise GitError((done.stderr or done.stdout).decode("utf-8", "replace").strip() or f"git {args[0]} failed")
    return done.stdout


def line(root: Path, *args: str, refused: str | None = None, **how) -> str:
    """The same as text, without the space around it. `refused`, when given, is the answer to have when git refuses."""
    try:
        return run(root, *args, **how).decode("utf-8", "replace").strip()
    except GitError:
        if refused is None:
            raise
        return refused


def words(root: Path, *args: str) -> list[str]:
    """Each NUL-ended word it prints, for a command told `-z`."""
    return [w for w in run(root, *args).decode("utf-8", "replace").split("\0") if w]


def stream(root: Path, *args: str) -> Iterator[str]:
    """The same as they come, for output too long to wait for. Git stops once the caller does, and an error ends it early."""
    with subprocess.Popen(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as git:
        rest = b""
        try:
            while chunk := git.stdout.read1(1 << 16):
                *whole, rest = (rest + chunk).split(b"\0")
                yield from (w.decode("utf-8", "replace") for w in whole)
            if rest:
                yield rest.decode("utf-8", "replace")
        finally:
            git.kill()


@dataclass(frozen=True)
class Diff:
    """One file of a diff that git wrote in its raw form with `-z`."""

    status: str  # A, M, D or T, or R or C and how alike the two are
    path: str
    old: str  # where a renamed or copied file sat, and its own path for every other
    before: str  # the id of its text on each side, all zeros where that side has none or git has not stored it
    after: str


def diffs(found: Iterable[str]) -> Iterator[Diff]:
    found = iter(found)
    for facts in found:
        *_, before, after, status = facts.split()
        old = next(found)
        yield Diff(status, next(found) if status[0] in "RC" else old, old, before, after)


def shallow(root: Path) -> frozenset[str]:
    """The commits a shallow clone ends at, which git reads as if each had written every file it holds."""
    file = root / line(root, "rev-parse", "--git-path", "shallow")
    return frozenset(file.read_text(encoding="utf-8").split()) if file.is_file() else frozenset()


def names(root: Path) -> frozenset[str]:
    """What this repository is called where its remotes are, as `owner/name` in small letters. A remote that is a folder gives no name."""
    urls = line(root, "config", "--get-regexp", r"^remote\..*\.url$", refused="").splitlines()
    found = (REMOTE.search(u.partition(" ")[2].lower()) for u in urls)
    return frozenset(m[1] for m in found if m)


def joining(root: Path) -> bool:
    """Whether the next commit takes in another branch, by a merge or as one squashed commit, and so many commits' changes."""
    return any((root / file).is_file() for file in line(root, "rev-parse", "--git-path", "MERGE_HEAD", "--git-path", "SQUASH_MSG", refused="").split("\n"))


def blobs(root: Path, specs: Sequence[str]) -> list[tuple[str, str] | None]:
    """The id and the text of each `REV:PATH`, and None where there is no such file. `REV:./PATH` starts at `root`."""
    asked = [s for s in specs if "\n" not in s]
    out = run(root, "cat-file", "--batch", stdin="".join(f"{s}\n" for s in asked).encode()) if asked else b""
    found: dict[str, tuple[str, str] | None] = {}
    pos = 0
    for spec in asked:
        end = out.index(b"\n", pos)
        header = out[pos:end].split()
        pos = end + 1
        if header[-1] in (b"missing", b"ambiguous") or len(header) != 3:
            found[spec] = None
            continue
        size = int(header[2])
        found[spec] = (header[0].decode(), out[pos : pos + size].decode("utf-8", "replace")) if header[1] == b"blob" else None
        pos += size + 1
    for spec in specs:
        if spec not in found:  # a path with a line break, which the batch cannot carry
            try:
                found[spec] = (line(root, "rev-parse", spec), run(root, "show", spec).decode("utf-8", "replace"))
            except GitError:
                found[spec] = None
    return [found[s] for s in specs]


@contextmanager
def reader(root: Path) -> Iterator[Callable[[str], str | None]]:
    """Gives the text of one `REV:PATH` at a time, or None, from one git that stays open. For a caller that learns what to
    ask next from the last answer. Any other asks blobs()."""
    with subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as git:
        def read(spec: str) -> str | None:
            git.stdin.write(f"{spec}\n".encode())
            git.stdin.flush()
            header = git.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                return None
            return git.stdout.read(int(header[2]) + 1)[:-1].decode("utf-8", "replace")

        yield read


class Git(Adapter):
    name = "git"

    def __init__(self, root: Path, rev: str = "HEAD") -> None:
        self.root, self.rev = root, rev

    def commit(self) -> str:
        """The id of the commit `rev` names now. Raises GitError when it names none."""
        found = line(self.root, "rev-parse", "--verify", "--quiet", f"{self.rev}^{{commit}}", refused="")
        if not found:
            run(self.root, "rev-parse")  # says so itself when this is no repository
            raise GitError(f"fatal: bad revision '{self.rev}'")
        return found

    def list(self, *types: str) -> Answer[Item]:
        """Every file under the root with one of these endings."""
        try:
            commit = self.commit()
            found = [row.split("\t", 1) for row in words(self.root, "ls-tree", "-r", "-z", commit)]
        except GitError as e:
            return Answer(Said.NOT_KNOWN, why=str(e))
        return Answer(Said.ALL, tuple(Item(path, PurePosixPath(path).suffix, version=facts.split()[2]) for facts, path in found if path.endswith(types)), next=commit)

    def get(self, *ids: str) -> dict[str, Answer[Item]]:
        if not ids:
            return {}
        try:
            commit = self.commit()
            was = {d.path: d.old for d in self._since(commit) if d.status[0] == "R"}
            found = blobs(self.root, [f"{commit}:./{was.get(i, i)}" for i in ids])
        except GitError as e:
            return dict.fromkeys(ids, Answer(Said.NOT_KNOWN, why=str(e)))
        return {i: Answer(Said.ALL, (Item(i, PurePosixPath(i).suffix, version=blob[0], text=blob[1], extra={"was": was[i]} if i in was else {}),)) if blob else Answer(Said.NOT_THERE)
                for i, blob in zip(ids, found)}

    def changes(self, since: str) -> Answer[Event]:
        try:
            told = {d.path: d for d in self._since(Git(self.root, since).commit())}
            for path in words(self.root, "ls-files", "--others", "--exclude-standard", "-z"):  # git does not track it yet
                told.setdefault(path, Diff("A", path, path, NONE, NONE))
            tip = Git(self.root).commit()
        except GitError as e:
            return Answer(Said.NOT_KNOWN, why=str(e))
        return Answer(Said.ALL, tuple(self._event(told[path]) for path in sorted(told)), next=tip)

    def _since(self, commit: str) -> Iterator[Diff]:
        """Each file under the root that git tracks and that differs from the one in the commit."""
        return diffs(words(self.root, "diff", "--no-ext-diff", "--raw", "--no-abbrev", "-M", "-z", "--relative", commit, "--"))

    def _event(self, d: Diff) -> Event:
        file = self.root / d.path
        saved = file.stat() if file.is_file() else None
        type = "gone" if saved is None else "new" if d.status == "A" else "moved" if d.status[0] == "R" else "edited"
        stored = saved is None or d.after.strip("0")
        return Event(f"{d.path}@{d.before}..{d.after if stored else saved.st_mtime_ns}", self.name, type, d.path,
                     "" if stored else utc(saved.st_mtime), {"was": d.old} if type == "moved" else {})

