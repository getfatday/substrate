"""Migrations: how a host's own files move from one schema version to the next.

A host's manifest records the schema its files are written in (`schema-version`), and this
Substrate reads SCHEMA_VERSION (model.py). A manifest without the line is at version 1. Migration N, the module `NNNN_name.py` here, moves a
host from version N to N + 1. So SCHEMA_VERSION is one more than the number of migrations
(REGISTRY), and a host at version N runs migrations N to SCHEMA_VERSION - 1, in order.

A migration is a module that imports nothing but the standard library, so what it does never moves
when Substrate's own code does. It holds two names:

    TOUCHES     the host files it reads and may change, from SCOPES: "manifest" the manifest,
                "kinds" each kind file the manifest registers or binds to the built-in kind, and
                "instances" each other file its collections bind. Instances are read only when a
                migration names them.
    migrate(files) -> changed
                a pure function. `files` maps each file's host path to its text at version N, the
                provenance stamp taken off. It returns the files it changes, at version N + 1, and
                nothing for a file already there, so run on its own output it changes nothing. It
                raises ValueError, naming the file, when a file is not what version N holds.

The run (plan) gives each migration the files as the ones before it left them, then sets the
manifest's `schema-version` itself, so no migration writes it, and the line in each kind that
carries one, so a kind never names a schema its host has left. A stamped file that still hashes to
its stamp gets the hash taken again over its new bytes, so it stays pristine: upgrade then takes
the source's version over it, as it would have. A file the owner edited keeps its stamp and stays
edited. The run plans every file before it writes one, and a failure writes nothing.
A file with Windows line endings migrates as any other, and gets plain line breaks if the run changes it.

    python3 -m scripts.substrate.migrations [--root R] [--manifest M] [--dry-run]

migrates one host in place, with no upgrade: the lever for Substrate's own files and fixtures. A
host's owner runs upgrade, which migrates before it renders (upgrade.py).
"""
from __future__ import annotations

import argparse
import difflib
import importlib
import os
import pkgutil
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from .. import bind, parse, provenance
from ..model import KIND, SCHEMA_VERSION
from ..provenance import FOLDERS, StampError

SCOPES = ("manifest", "kinds", "instances")
MODULE = re.compile(r"(\d{4})_[a-z0-9_]+")
VERSION = re.compile(r"^schema-version:[ \t]*(.*?)[ \t]*$", re.M)
SKIP = (".git", "__pycache__")


class MigrationError(Exception):
    """A host file is not what its schema version holds, so the run cannot migrate it."""


@dataclass(frozen=True)
class Migration:
    number: int  # the version it moves a host from
    name: str  # its module's name, such as 0001_version_in_manifest
    touches: frozenset[str]
    migrate: Callable[[dict[str, str]], dict[str, str]]


def load(package: str = __name__, path: list[str] | None = None) -> tuple[Migration, ...]:
    """Every migration module in the package, in order. Raises MigrationError when they are not
    numbered 1, 2, 3 and on, or one lacks TOUCHES or migrate."""
    found = []
    for info in sorted(pkgutil.iter_modules(__path__ if path is None else path), key=lambda i: i.name):
        m = MODULE.fullmatch(info.name)
        if m is None:
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        touches = frozenset(getattr(module, "TOUCHES", ()))
        if not touches or not touches <= set(SCOPES) or not callable(getattr(module, "migrate", None)):
            raise MigrationError(f"migration {info.name} needs TOUCHES, some of {', '.join(SCOPES)}, and migrate(files)")
        found.append(Migration(int(m[1]), info.name, touches, module.migrate))
    if [m.number for m in found] != list(range(1, len(found) + 1)):
        raise MigrationError(f"migrations must be numbered from 0001 with no gap: {', '.join(m.name for m in found)}")
    return tuple(found)


REGISTRY = load()


def version(text: str, path: str) -> int:
    """The schema version a manifest's frontmatter records, read without the rest of the schema.
    A manifest that records none is at version 1, written before the manifest held the line."""
    raw, _, _ = parse.split_frontmatter(text)
    found = VERSION.findall(raw or "")
    if not found:
        return 1
    if len(found) != 1 or not found[0].isdigit() or int(found[0]) < 1:
        raise MigrationError(f"{path}: the frontmatter needs one `schema-version` line with a whole number from 1, so the run cannot tell which migrations it needs")
    return int(found[0])


def at_version(text: str, number: int) -> str:
    """The manifest with `schema-version` set to `number`, every other character as it was. A manifest
    without the line gets it first in its frontmatter, and one without frontmatter gets a block."""
    line = f"schema-version: {number}"
    raw, _, _ = parse.split_frontmatter(text)
    if raw is None:
        return f"---\n{line}\n---\n\n{text}"
    start = text.index("---\n") + len("---\n")
    if not VERSION.search(raw):
        return f"{text[:start]}{line}\n{text[start:]}"
    return text[:start] + VERSION.sub(line, raw, count=1) + text[start + len(raw):]


def kind_at_version(text: str, number: int) -> str:
    """A kind with the `schema-version` line its frontmatter carries set to `number`. A kind without
    the line is read in its manifest's schema, so it is left as it is."""
    raw, _, _ = parse.split_frontmatter(text)
    if raw is None or not VERSION.search(raw):
        return text
    start = text.index("---\n") + len("---\n")
    return text[:start] + VERSION.sub(f"schema-version: {number}", raw, count=1) + text[start + len(raw):]


@dataclass(frozen=True)
class Plan:
    have: int  # the host's schema version before the run
    ran: tuple[str, ...] = ()  # the migrations it runs, in order
    files: dict[str, tuple[bytes, bytes]] = field(default_factory=dict)  # host path -> (before, after), each file it changes

    @property
    def want(self) -> int:
        return self.have + len(self.ran)

    @property
    def overlay(self) -> dict[str, bytes]:
        """What the host's files will hold, by host path, for a run that judges them before it writes."""
        return {p: after for p, (_, after) in self.files.items()}

    def diff(self, writes: Mapping[str, bytes] | None = None) -> str:
        """A unified diff of each file the run changes, against what `writes` puts there in the end when given."""
        out = []
        for path, (before, after) in sorted(self.files.items()):
            after = (writes or {}).get(path, after)
            out += difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), f"a/{path}", f"b/{path}")
        return "".join(line if line.endswith("\n") else line + "\n" for line in out)


class Host:
    """The host's files as the run has left them so far, read from disk once each, by their path
    from the host's root. A path outside it starts with `../`, and only the command reaches one."""

    def __init__(self, root: Path, manifest: Path, outside: bool) -> None:
        self.root, self.outside = root, outside
        self.manifest = self.rel(manifest)
        self.disk: dict[str, bytes] = {}
        self.text: dict[str, str] = {}  # host path -> the text without its stamp
        self.stamps: dict[str, provenance.Provenance | None] = {}

    def read(self, path: str) -> str:
        if path not in self.text:
            file = self.root / path
            try:
                data = file.read_bytes()
                # Line endings read as `\n`, as read_text gives them, so a CRLF file's frontmatter is found.
                lines = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
                text, stamp = provenance.split(lines, path)
            except (OSError, UnicodeDecodeError, StampError) as e:
                raise MigrationError(f"{path}: cannot read it: {e}") from None
            self.disk[path], self.text[path], self.stamps[path] = data, text, stamp
        return self.text[path]

    def rel(self, file: Path) -> str:
        rel = Path(os.path.relpath(file.resolve(), self.root)).as_posix()
        if rel.startswith("../") and not self.outside:
            raise MigrationError(f"{rel}: outside the host, so upgrade does not migrate it")
        return rel

    def scope(self, touches: frozenset[str]) -> dict[str, str]:
        """The files a migration reads, by host path, as the manifest now lists them."""
        manifest = self.read(self.manifest)
        try:
            doc = parse.parse_document(manifest)
            rows, collections = doc.table("Kinds") or [], doc.table("Collections") or []
        except parse.ParseError as e:
            raise MigrationError(f"{self.manifest}: does not parse: {e}") from None
        folder = (self.root / self.manifest).parent
        out = {self.manifest: manifest} if "manifest" in touches else {}
        kinds = {}
        for row in rows:
            if "path" not in row:
                raise MigrationError(f"{self.manifest}: the Kinds table needs a `path` column")
            rel = self.rel(folder / row["path"])
            if not (self.root / rel).is_file():
                raise MigrationError(f"{self.manifest}: kind `{row.get('name', '')}` points at `{row['path']}`, which is not a file in the host")
            kinds[rel] = row.get("name", "")
        wanted = [row for row in collections if "instances" in touches or row.get("kind") == KIND.name]
        bound = self.bound(wanted, (doc.frontmatter or {}).get("ignore") or []) if wanted and touches & {"kinds", "instances"} else {}
        if "kinds" in touches:
            out |= {p: self.read(p) for p in sorted(kinds) + [p for p, kind in bound.items() if kind == KIND.name]}
        if "instances" in touches:
            out |= {p: self.read(p) for p, kind in bound.items() if kind != KIND.name and p not in kinds}
        return out

    def bound(self, rows: list[dict[str, str]], ignore: list[str]) -> dict[str, str]:
        """Each markdown file a collection binds, by host path, to its kind: the first glob that
        matches it. A link is another tree's file, so it is never the host's to migrate."""
        try:
            globs = [(bind.glob_regex(row["glob"]), row["kind"]) for row in rows]
            skips = [bind.glob_regex(g) for g in ignore]
        except (KeyError, ValueError, TypeError) as e:
            raise MigrationError(f"{self.manifest}: a collection or ignore glob does not read: {e}") from None
        out = {}
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
            for name in sorted(n for n in filenames if n.endswith(".md")):
                file = Path(dirpath, name)
                rel = file.relative_to(self.root).as_posix()
                folders = [rel[: i + 1] for i, ch in enumerate(rel) if ch == "/"]
                if file.is_symlink() or rel == self.manifest or any(rx.fullmatch(p) for rx in skips for p in [rel, *folders]):
                    continue
                kind = next((k for rx, k in globs if rx.fullmatch(rel)), None)
                if kind is not None:
                    out[rel] = kind
        return out

    def entry(self, path: str) -> str | None:
        """The stamped file whose stamp covers `path`: itself, else the folder entry above it."""
        self.read(path)
        if self.stamps[path] is not None:
            return path
        for folder in PurePosixPath(path).parents:
            for name in FOLDERS:
                candidate = (folder / name).as_posix()
                if candidate != path and (self.root / candidate).is_file() and provenance.read(self.root / candidate) is not None:
                    self.read(candidate)
                    return candidate
        return None

    def written(self, changed: set[str]) -> dict[str, tuple[bytes, bytes]]:
        """Each file to write, by host path, as (its bytes now, its bytes after the run), stamps put back."""
        out: dict[str, bytes] = {}
        for entry in sorted({e for e in map(self.entry, changed) if e is not None}):
            stamp, file = self.stamps[entry], self.root / entry

            def now(p: Path) -> bytes:
                rel = self.rel(p)
                return self.text[rel].encode() if rel in changed else p.read_bytes()

            if provenance.pristine(held := provenance.covered(file), stamp.source_hash):
                after = provenance.covered(file, now)
                # A hash that held only for plain line endings is taken over plain ones again.
                after = after if provenance.digest(held) == stamp.source_hash else provenance.plain(after)
                stamp = replace(stamp, source_hash=provenance.digest(after))
            out[entry] = provenance.stamp(self.text[entry], stamp, entry).encode()
        for path in changed - set(out):
            out[path] = provenance.stamp(self.text[path], self.stamps[path], path).encode() if self.stamps[path] else self.text[path].encode()
        return {p: (self.disk[p], data) for p, data in out.items() if data != self.disk[p]}


def plan(root: Path, manifest: Path, registry: tuple[Migration, ...] | None = None, outside: bool = False) -> Plan:
    """What migrating the host would write, planned in full. Raises MigrationError when it cannot.
    `outside` lets the run reach a manifest or kind outside the root, as Substrate's own snapshot
    manifests sit beside the folder they check."""
    registry = REGISTRY if registry is None else registry
    host = Host(root.resolve(), manifest, outside)
    have = version(host.read(host.manifest), host.manifest)
    if have > len(registry) + 1:
        raise MigrationError(f"{host.manifest}: schema-version is {have}, newer than the {len(registry) + 1} this Substrate writes; upgrade Substrate first")
    changed: set[str] = set()
    ran = []
    for m in registry[have - 1:]:
        files = host.scope(m.touches)
        try:
            out = m.migrate(dict(files))
        except ValueError as e:
            raise MigrationError(f"migration {m.name}: {e}") from None
        strays = sorted(set(out) - set(files))
        if strays:
            raise MigrationError(f"migration {m.name} changed {strays[0]}, which is outside what it touches")
        for path, text in out.items():
            if text != files[path]:
                host.text[path] = text
                changed.add(path)
        host.text[host.manifest] = at_version(host.text[host.manifest], m.number + 1)
        changed.add(host.manifest)
        for path, text in host.scope(frozenset({"kinds"})).items():
            moved = kind_at_version(text, m.number + 1)
            if moved != text:
                host.text[path] = moved
                changed.add(path)
        ran.append(m.name)
    return Plan(have, tuple(ran), host.written(changed) if ran else {})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="migrations", description=f"Migrate a host's own files to schema {SCHEMA_VERSION}, in place.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and the diff, and write nothing")
    args = parser.parse_args(argv)
    manifest = args.manifest or args.root / ".substrate" / "manifest.md"
    try:
        result = plan(args.root, manifest, outside=True)
    except MigrationError as e:
        print(f"migrations: {e}. Nothing was written.", file=sys.stderr)
        return 2
    if not result.ran:
        print(f"schema {result.have}: nothing to migrate")
        return 0
    print(f"schema {result.have} -> {result.want}: {', '.join(result.ran)}, {len(result.files)} files")
    if args.dry_run:
        print(result.diff(), end="")
        return 0
    from ..materialize import Action, Step, apply  # noqa: PLC0415 - materialize imports the checker, which this module stays outside
    root = args.root.resolve()
    apply(root, tuple(Step(p, Action.WRITE, after, os.access(root / p, os.X_OK)) for p, (_, after) in sorted(result.files.items())))
    return 0
