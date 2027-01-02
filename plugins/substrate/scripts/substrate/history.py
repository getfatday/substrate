"""The previous version of each file: its text at a git revision, HEAD unless `check --base` names one.

A status change is a difference between two versions of a file, so `status-transition` needs
the version before. The working tree is the version after, as for every other rule. Git
supplies the version before, because every host keeps its history there and the edits worth
refusing are the ones since the last commit. A file that git sees renamed since the revision
is read under its old name. A file git does not know at the revision is new.

The files at the revision tell a new kind from one that had files (bind.unmatched).
"""
from __future__ import annotations

import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path


class NoBase(Exception):
    """The root is not inside a git work tree, or the revision names no commit."""


@dataclass(frozen=True)
class Base:
    rev: str  # the revision as the user named it, such as HEAD or origin/main
    texts: Mapping[str, str | None]  # path relative to the root -> its text at rev, None when new since


def _git(root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], input=stdin, capture_output=True)
    if result.returncode:
        raise NoBase(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout


def readable(root: Path, rev: str) -> str:
    """The root's path in its work tree, once git has read rev there as a commit. Raises NoBase when it cannot."""
    prefix = _git(root, "rev-parse", "--show-prefix").decode().strip()
    _git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    return prefix


def commit(root: Path, rev: str) -> str:
    """The id of the commit rev names. Raises NoBase when git cannot read it."""
    return _git(root, "rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()


def boundary(root: Path) -> frozenset[str]:
    """The commits a shallow clone ends at, which git reads as if each had written every file it holds."""
    file = root / _git(root, "rev-parse", "--git-path", "shallow").decode().strip()
    return frozenset(file.read_text(encoding="utf-8").split()) if file.is_file() else frozenset()


def renames(root: Path, rev: str) -> dict[str, str]:
    """New path -> old path for each file git sees renamed between rev and the working tree."""
    out = _git(root, "diff", "--no-ext-diff", "--name-status", "-M", "-z", "--relative", rev, "--").decode()
    fields = out.split("\0")
    found, i = {}, 0
    while i < len(fields) - 1:
        status = fields[i]
        if status.startswith(("R", "C")):
            found[fields[i + 2]] = fields[i + 1]
            i += 3
        else:
            i += 2
    return found


def differ(root: Path, rev: str) -> list[str]:
    """Each path under the root that differs between rev and the working tree, files git does not track yet included."""
    readable(root, rev)
    tracked = _git(root, "diff", "--no-ext-diff", "--name-only", "--no-renames", "-z", "--relative", rev, "--")
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted({p for p in (tracked + new).decode("utf-8", errors="replace").split("\0") if p})


def files(root: Path, rev: str) -> list[str]:
    """The path of every file under the root at rev, relative to the root. Raises NoBase when git cannot read rev."""
    out = _git(root.resolve(), "ls-tree", "-r", "-z", "--name-only", rev).decode("utf-8", errors="replace")
    return [p for p in out.split("\0") if p]


def at(root: Path, rev: str, paths: Iterable[str]) -> Base:
    """Each path's text at rev. Raises NoBase when git cannot read rev from the root."""
    root = root.resolve()
    prefix = readable(root, rev)
    moved = renames(root, rev)
    paths = list(paths)
    query = "".join(f"{rev}:{prefix}{moved.get(p, p)}\n" for p in paths).encode()
    out = _git(root, "cat-file", "--batch", stdin=query) if paths else b""
    texts: dict[str, str | None] = {}
    pos = 0
    for p in paths:
        end = out.index(b"\n", pos)
        header = out[pos:end].split()
        pos = end + 1
        if header[-1] in (b"missing", b"ambiguous"):
            texts[p] = None
            continue
        size = int(header[2])
        texts[p] = out[pos : pos + size].decode("utf-8", errors="replace") if header[1] == b"blob" else None
        pos += size + 1
    return Base(rev, texts)
