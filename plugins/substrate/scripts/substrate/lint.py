"""`python3 .substrate/substrate lint`: the PostToolUse hook a host runs after Edit, Write and MultiEdit,
and the host model the lint skill's scripts share (supersession.py, contradiction.py).

The hook reads the tool call's JSON on stdin and, when the file it wrote is a markdown file of one
of the host's kinds, warns about what the lint skill fixes:

    a required section the file lacks, which `check` refuses too
    a people field (PEOPLE) whose value is plain text, not a link to a person's file. A field the
        kind declares as a link is skipped: its value is an id, which `check` resolves
    a file its folder's index.md does not list, and a folder with no index.md, unless the
        collection that binds the file spreads it over folders or puts it at the root, where
        define writes no index (D50)

It skips a file outside the project, a host with no manifest, a file no kind binds, a file `check`
does not read, a tsv file, which holds no section, frontmatter or index entry, and the folders MACHINERY names. It is advisory: it always exits 0. Each warning is one
line on stderr, and the same lines go to the model as the hook's `additionalContext`, since Claude
Code shows a PostToolUse hook's stderr to the model only when it blocks.
"""
from __future__ import annotations

import json
import re
import traceback
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TextIO

from . import bind, guard, index, parse, routes
from .model import BUILTIN, MANIFEST, Binding, FieldType, Format, Instance, Kind, Manifest, folder_index
from .validate import key

TAG = "[document-lint]"
# The frontmatter fields that name people, by the names hosts use for them.
PEOPLE = ("author", "lead", "owner", "assignee", "deciders", "engineering_leader")
# The folders whose files are a host's machinery, its harness's and Substrate's own, not its
# documents. Lint, supersession, contradiction and enrich read every file `check` binds outside
# them (decision D24), so the four agree on what a host holds.
MACHINERY = frozenset({".claude", ".substrate"})
INDEX = "index.md"
WIKILINK = re.compile(r"\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")
MDLINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
LINKED = (FieldType.LINK, FieldType.LINKS)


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


# ---------------------------------------------------------------- the PostToolUse hook


def in_scope(rel: str) -> bool:
    """Whether the scanners read a file `check` binds, at its host path: it is outside MACHINERY."""
    return not any(f in MACHINERY for f in rel.split("/")[:-1])


def _linked(value: str) -> bool:
    return bool(WIKILINK.search(value) or MDLINK.search(value))


def _bound(root: Path, file: Path) -> tuple[Instance, Kind, Binding] | None:
    """The instance the file is, its kind and what bound it, or None when no kind of the host's governs it."""
    try:
        rel = file.resolve().relative_to(root).as_posix()
    except ValueError:
        return None
    path = root / ".substrate" / "manifest.md"
    manifest = bind.load_manifest(path, root)[0] if path.is_file() else None
    if manifest is None or not in_scope(rel) or not file.is_file() or not guard._checked(rel, root, manifest):
        return None
    try:
        document = parse.read_document(file)
    except parse.ParseError:
        return None
    binding = bind.bind(rel, document.frontmatter, manifest.discriminator, [(bind.glob_regex(c.glob), c) for c in manifest.collections])
    kinds = bind.load_kinds(manifest, root)[0] if binding else {}
    kind = kinds.get(binding.kind) if binding else None
    if kind is None or kind is MANIFEST or kind.format is not Format.MARKDOWN:
        return None
    try:
        return bind.instance(file, root, kind, document), kind, binding
    except parse.ParseError:
        return None


def warnings(root: Path, file: Path) -> list[str]:
    """What the hook warns about the file, one line each. Empty when it says nothing."""
    root = root.resolve()
    found = _bound(root, file)
    if found is None:
        return []
    inst, kind, binding = found
    out = [
        f"{TAG} Missing required section '## {s.heading}' for type '{kind.name}'."
        for s in kind.sections
        if s.required and s.heading not in inst.sections and not (s.file and (inst.file.parent / s.file).is_file())
    ]
    for name in PEOPLE:
        declared = kind.field(name)
        if declared is not None and declared.type in LINKED:
            continue
        out += [f"{TAG} Field '{name}' has unlinked plain-text value '{v}'. Use markdown link syntax to link to a People file." for v in values(inst.frontmatter.get(name)) if not _linked(v)]
    folder = inst.file.parent
    where = bind.display(folder, root)
    listing = folder / INDEX
    shown = INDEX if where == "." else f"{where}/{INDEX}"
    if inst.file.name != INDEX:
        if not listing.is_file() and (binding.collection is None or folder_index(binding.collection.glob)):
            out.append(f"{TAG} No {INDEX} exists in {'the root' if where == '.' else where}, so documents here may be undiscoverable.")
        elif inst.file.name not in listing.read_text(encoding="utf-8", errors="replace"):
            out.append(f"{TAG} {shown} does not list this file, so it may be orphaned. Add it to the index.")
    return out


def main(root: Path, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    """Read a hook payload and warn about the file it wrote. Always exits 0: the hook only advises."""
    try:
        payload = json.load(stdin)
        args = payload.get("tool_input") if isinstance(payload, dict) else None
        path = args.get("file_path") if isinstance(args, dict) else None
        found = warnings(root, Path(path)) if isinstance(path, str) and path.endswith(".md") else []
    except Exception:
        stderr.write("substrate lint: the lint hook failed, so it said nothing about this write.\n" + traceback.format_exc())
        return 0
    if found:
        stderr.write("\n".join(found) + "\n")
        stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(found)}}) + "\n")
    return 0
