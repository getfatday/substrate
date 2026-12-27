"""The host model the scanners share: supersession.py, contradiction.py and enrich.py."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from . import bind, index, routes
from .model import BUILTIN, Instance, Kind, Manifest
from .validate import key

# The folders whose files are a host's machinery, its harness's and Substrate's own, not its
# documents. Supersession, contradiction and enrich read every file `check` binds outside
# them (decision D24), so the three agree on what a host holds.
MACHINERY = frozenset({".claude", ".substrate"})
WIKILINK = re.compile(r"\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")
MDLINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


class NoHost(Exception):
    """The folder is not a host: it is missing, or holds no manifest that loads."""


@dataclass(frozen=True)
class Host:
    """A host's manifest, kinds, and the instances of its own kinds that are documents: `check`'s
    instances outside the folders MACHINERY names, such as the host's skills under `.claude/`."""

    root: Path
    manifest: Manifest
    kinds: dict[str, Kind]
    instances: tuple[Instance, ...]

    @cached_property
    def by_path(self) -> dict[str, Instance]:
        return {i.path: i for i in self.instances}

    @cached_property
    def by_id(self) -> dict[str, list[Instance]]:
        out: dict[str, list[Instance]] = {}
        for i in self.instances:
            out.setdefault(key(i.id), []).append(i)
        return out

    def named(self, path: str) -> str:
        """How a link names the instance at `path`: its id when no other instance shares it, else a wikilink to its path."""
        inst = self.by_path[path]
        return inst.id if len(self.by_id[key(inst.id)]) == 1 else f"[[{doc(path)}]]"

    def resolve(self, file: Path, value: str) -> str | None:
        """The host path of the markdown file a link value names, or None when it names none.

        A link is a wikilink `[[path]]` from the root, a markdown link `[text](path.md)` from the
        file's folder, or Substrate's own form, the id of an instance, which a path from the root
        also matches.
        """
        if m := WIKILINK.search(value):
            return self._file(self.root / f"{m.group(1).strip()}.md") or self._id(m.group(1))
        if m := MDLINK.search(value):
            return self._file(file.parent / m.group(1).split("#")[0])
        plain = value.strip()
        named = plain if plain.endswith(".md") else f"{plain}.md"
        return self._id(plain) or self._file(self.root / named) or self._file(file.parent / named)

    def _id(self, value: str) -> str | None:
        found = self.by_id.get(key(value), [])
        return found[0].path if len(found) == 1 else None

    def _file(self, path: Path) -> str | None:
        path = path.resolve()
        return path.relative_to(self.root).as_posix() if path.is_file() and path.suffix == ".md" and path.is_relative_to(self.root) else None


def doc(path: str) -> str:
    """A document as the scanners name it: its host path without `.md`."""
    return path.removesuffix(".md")


def values(value: object) -> list[str]:
    """A field's link values: one text, or each text of a list."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def load(root: Path) -> Host:
    """The host at `root`. Raises NoHost when it has none."""
    root = root.resolve()
    if not root.is_dir():
        raise NoHost(f"portfolio not found: {root}")
    path = root / ".substrate" / "manifest.md"
    manifest = bind.load_manifest(path, root)[0] if path.is_file() else None
    if manifest is None:
        raise NoHost(f"no manifest that loads at {path}")
    kinds, _, _ = bind.load_kinds(manifest, root)
    skip = {manifest.path, index.path(manifest), routes.path(manifest)} | set(manifest.kinds.values())
    instances, _, _ = bind.scan(root, manifest, kinds, skip)
    return Host(root, manifest, kinds, tuple(i for i in instances if i.kind not in BUILTIN and i.kind in kinds and in_scope(i.path)))


def in_scope(rel: str) -> bool:
    """Whether the scanners read a file `check` binds, at its host path: it is outside MACHINERY."""
    return not any(f in MACHINERY for f in rel.split("/")[:-1])
