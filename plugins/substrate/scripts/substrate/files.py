"""The adapter for the files of a folder, in place. `check` asks it which files there are.

A file's id is its path from the folder, and its type is its ending, such as `.md`. Which kind a file is, and its state,
is for the manifest and the file's own text to say (bind.py). Files keep no history, so what changed is git's to tell
(git.py).

Only what may live somewhere else one day is asked for here. A module that reads a file of Substrate's own, such as a
template it copies or the manifest, opens it itself.
"""
from __future__ import annotations

import os
import re
import stat
import time
from collections.abc import Sequence
from pathlib import Path

from .adapter import Adapter, Answer, Item, Said

LINK = "broken link"  # the type of a symbolic link to a file that is not there, which has nothing to read


def ignored(path: str, ignore: Sequence[re.Pattern[str]]) -> bool:
    """Whether a pattern matches the path or a folder above it. A folder's path ends in `/`."""
    return any(rx.fullmatch(p) for rx in ignore for p in (*(path[: i + 1] for i, ch in enumerate(path) if ch == "/"), path))


def utc(seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


class Files(Adapter):
    name = "files"

    def __init__(self, root: Path, ignore: Sequence[re.Pattern[str]] = ()) -> None:
        self.root, self.ignore = root, ignore

    def list(self, *types: str) -> Answer[Item]:
        """Every file with one of these endings that no ignore pattern matches, in sorted order. Broken links come last,
        and only when LINK is asked for, since most callers open what they are given."""
        found: list[Item] = []
        links: list[Item] = []
        closed: list[OSError] = []
        endings = tuple(t for t in types if t != LINK)
        for folder, folders, names in os.walk(self.root, onerror=closed.append):
            rel = Path(folder).relative_to(self.root).as_posix()
            prefix = "" if rel == "." else rel + "/"
            folders[:] = sorted(d for d in folders if d != ".git" and not any(rx.fullmatch(prefix + d + "/") for rx in self.ignore))
            for name in sorted(names):
                path = prefix + name
                if name.endswith(endings) and not any(rx.fullmatch(path) for rx in self.ignore):
                    file = os.path.join(folder, name)
                    if os.path.exists(file):  # False for a link that loops, where Path.exists may raise
                        found.append(Item(path, name[name.rindex("."):]))
                    elif LINK in types and os.path.islink(file):
                        links.append(Item(path, LINK, extra={"to": os.readlink(file)}))
        if closed and closed[0].filename == str(self.root):
            return Answer(Said.NOT_KNOWN, why=f"{self.root} did not open: {closed[0].strerror}")
        if closed:
            first = os.path.relpath(closed[0].filename, self.root)
            return Answer(Said.SOME, (*found, *links), f"{len(closed)} folder{'s' * (len(closed) > 1)} did not open, such as `{first}`: {closed[0].strerror}")
        return Answer(Said.ALL, (*found, *links))

    def get(self, *ids: str) -> dict[str, Answer[Item]]:
        return {i: self._one(i) for i in ids}

    def _one(self, path: str) -> Answer[Item]:
        file = self.root / path
        try:
            facts = file.stat()
        except (FileNotFoundError, NotADirectoryError):
            return Answer(Said.NOT_THERE) if self.root.is_dir() else Answer(Said.NOT_KNOWN, why=f"{self.root} is no folder")
        except OSError as e:
            return Answer(Said.NOT_KNOWN, why=e.strerror)
        if not stat.S_ISREG(facts.st_mode):
            return Answer(Said.NOT_THERE)
        text, why = None, ""
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            why = f"its text is not UTF-8: {e.reason}"
        except OSError as e:
            why = e.strerror
        item = Item(path, file.suffix, version=str(facts.st_mtime_ns), changed=utc(facts.st_mtime), text=text)
        return Answer(Said.SOME, (item,), why) if why else Answer(Said.ALL, (item,))
