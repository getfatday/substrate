"""Where a kind's children live: a child's path, from the folder of the file that hosts it, as a
glob the manifest binds (decision D40). `define` adds a Collections row for each, and `check`
does not report such a row while it binds no file, since a host may have no child yet."""
from __future__ import annotations

import re

from .model import Child, Kind, Manifest


def child_glob(host_glob: str, child: Child) -> str:
    """The glob of a child's files: its path from the folder each host file sits in, every `{field}`
    one name."""
    folder = host_glob.rpartition("/")[0]
    rel = re.sub(r"\{[^{}/]+\}", "*", child.path.removeprefix("./"))
    return f"{folder}/{rel}" if folder else rel


def globs(manifest: Manifest, kinds: dict[str, Kind]) -> frozenset[tuple[str, str]]:
    """Every (glob, kind) a child path gives, from each collection of the kind that hosts it."""
    return frozenset((child_glob(c.glob, ch), ch.kind) for c in manifest.collections if c.kind in kinds for ch in kinds[c.kind].children)
