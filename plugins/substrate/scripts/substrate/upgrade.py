"""`python3 -m scripts.substrate.upgrade HOST [BUNDLE ...] [--plugin ROOT] [--ci] [--library] [--targets A,B] [--overwrite PATH] [--detach PATH] [--dry-run] [--json] [--version]`

Bring what a host took from Substrate and a plugin up to the versions they hold now. The run reads
every stamped artifact in the host and plans every change before it writes one. A second run
changes nothing.

First it migrates. The host's manifest records the schema its files are written in, and each
migration from there to the schema this Substrate reads (migrations/) rewrites the host's own
files: its manifest, its kinds, and its instances when a migration says so. Every state below is
then judged against the files as the migrations leave them, so a pristine kind stays pristine and
is rendered again, and a kind the owner edited is migrated and kept. A migration that cannot read
a file stops the run, which reports it and writes nothing. The writes, migrated files first, go
in all at once or not at all (materialize.apply). --dry-run prints the plan, a diff of each
file a migration changes, as the run would leave it, and a diff of each hand-edited artifact
against what --overwrite would write: the scan report a person reads before a run. --json prints
the same plan as one JSON object (report) in place of the text, the document plugin's scan shape
where the two line up.

A manifest whose schema is newer than this Substrate reads is ahead: the run keeps it, migrates
nothing, reports it, and plans the rest.

Each artifact gets the first state that holds, against what this run's sources would write for it:

    detached     its stamp's tier is detached. The host owns it, and upgrade leaves it alone.
    ahead        its stamp's version is newer than the source's. Upgrade never downgrades.
    removed      an agent or the router the rendered library brought, once the host no longer
                 holds the library. Upgrade deletes it, unless it was edited by hand: then it is
                 an orphan, kept.
    orphan       the source no longer has it. Upgrade keeps it.
    current      the host holds what the source would write: every file, the executable bits, and
                 the stamp but its time.
    stale        otherwise, when the host's files still hash to their stamp, or already are the
                 source's: the source would write something else, if only a newer version in the
                 stamp. Upgrade writes it, and removes each bundle file the source no longer has.
                 Files that only took Windows line endings, as git can give them, still hash to
                 their stamp, and upgrade writes them with the source's.
    hand-edited  otherwise. Upgrade keeps it, and says how to take the source's version
                 (--overwrite) or keep the host's for good (--detach). A bundle that holds the
                 source's files and only lacks some counts as stale for setup, which asks first.

A bundle folder the host moved keeps its stamp, so upgrade judges it where the host put it, by the
states above, and reports the move on its line. It writes nothing where the source would have.

A kind the host defined, and its operations, are written from the answers the host keeps in
.substrate/kinds/<name>/answers.json. Upgrade writes them again from those, so a better generator
and a changed answer both make them stale, and an edit made by hand is kept. With no answers, or
answers that do not read, each is judged by its hash alone, with a warning. Any other
generated artifact is written from input upgrade does not have, so it is never stale: it is orphan
when its generator is gone, else current or hand-edited by its hash.
A kind's skill is generated too (kindskill.py): upgrade renders it from the host's kinds as the
migrations leave them, so it is judged as a materialized artifact is, and it is stale when a kind
changed. It is removed when its kind lists no triggers, unless it was edited by hand, and it is an
orphan, kept, when the manifest no longer registers its kind. When the manifest does not load, no
kind's skill can be rendered, so each is judged by its hash alone. Each harness the manifest
targets has its own copy of a kind's skill, in the folder its adapter's `skills` names, judged the
same way, `.cursor/skills/` included though the run reads nothing else under `.cursor/`. A copy in
the folder of a harness the manifest no longer targets is removed, unless it was edited by hand.
`--targets cursor,codex` names the targets for one run in place of the manifest's.

A harness folder the host holds, such as `.cursor/` or `.agents/`, whose harness has an adapter the
manifest does not target is untargeted: listed, with the `targets` entry that would render each
kind's skill there. Upgrade writes no target into the manifest (decision D101).
An artifact the host lacks is new, and is written as materialize writes it. A template the source
offers (materialize.templates) that the host has not taken, and holds no skill by the name of, is
available: listed, and brought in only when named as a BUNDLE.

The bundles are those the host holds from the plugin, plus each BUNDLE. Each job of Substrate's on
GitHub (materialize.JOBS) comes along when the host holds it, the CI job with --ci too, and so does the rendered workflow library, or with
--library. A render is a materialized artifact like any other: when the library or an adapter
changes, the source writes other bytes, so a pristine copy is stale and an edited one is kept.
The library's agents in .claude/agents/ and its router in .claude/skills/workflow/ come and go
with it, each judged as its own artifact. The router takes the manifest's `name` when it has one,
as materialize writes it, so a host that gains or changes its name gets the router at the new
place and loses its pristine copy at the old one. A host whose manifest targets Codex holds the
library and a router for it too (materialize.LIBRARY_TARGETS), and loses both once it no longer does. A manifest that does not load drops no target, and
one that lost its frontmatter stops the run (_refuse_lost_frontmatter). A host that holds the older `/operate` moves the same way.
The manifest is the host's, so it gets no state: upgrade only appends the collections its artifacts need (materialize.manifest).
So is .substrate/.gitignore: upgrade only appends the line that ignores the checker's bytecode,
when it is missing (materialize.gitignore). So are the project settings: upgrade makes Substrate's
own hooks there the ones this version writes, removing the ones it no longer writes, and adds the
plugin's (materialize.settings). Once the rest is written, upgrade regenerates the index,
.substrate/index.md, as materialize does (materialize.write_index).
A stamp from a factory this run does not hold is listed and left, and so is a stamp that does not
parse: the run writes nothing in its place and plans the rest. A skill or command Claude Code lists
from the host, in .claude/skills/ or .claude/commands/, that carries no stamp is untracked: listed
and left. A stamped copy under .venv/,
node_modules/, .cursor/, .cursor-plugin/, .github/ or plugins/ is another tool's or a vendored
package's, so the run never reads it, but for Substrate's own jobs. A host file in the way of a new
artifact is a conflict: the run writes nothing and exits 1. It exits 2 when it cannot plan, and
when the model would list a skill from both the plugin and the host (single tier). An agent the
host holds that the plugin registers too is one warning, as materialize gives it.
"""
from __future__ import annotations

import argparse
import difflib
import enum
import json
import os
import re
import sys
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from . import bind, define, harness, kindskill, materialize, migrations, parse, provenance
from .harness import RenderError
from .materialize import Action, Artifact, MaterializeError, Source, Step
from .model import SCHEMA_VERSION
from .provenance import BUNDLE, FOLDERS, Provenance, StampError, Tier, order

# Folders whose stamped copies are another tool's or a vendored package's, never the host's, at any
# depth, as the document plugin's scan skips them. Substrate's own jobs are the only files it reads
# under any of them (_files).
EXCLUDED = frozenset({".git", "__pycache__", ".venv", "node_modules", ".cursor", ".cursor-plugin", ".github", "plugins"})
# Where the document plugin puts what it stamps in its own two forms (provenance.plugin_form).
PLUGIN_FORM = re.compile(r"\.claude/skills/[^/]+/SKILL\.md|\.claude/commands/[^/]+\.md|\.claude/skills/[^/]+/scripts/[^/]+\.py")


class UpgradeError(Exception):
    """The run cannot plan: a migration cannot read a file, or a flag names nothing it can do."""


class State(enum.Enum):
    CURRENT = "current"
    STALE = "stale"
    HAND_EDITED = "hand-edited"
    AHEAD = "ahead"
    ORPHAN = "orphan"
    DETACHED = "detached"
    REMOVED = "removed"  # an agent or router of the library the host no longer holds: upgrade deletes it
    NEW = "new"  # not a host artifact: one the source provides that the host lacks


# Templates a source may offer whose job a skill of Substrate's own already does, so upgrade
# never offers them (R27).
COVERED = {"document-events": "/substrate:events"}

@dataclass(frozen=True)
class Held:
    """A stamped artifact in the host."""

    entry: str  # the stamped file's host path
    stamp: Provenance
    files: dict[str, bytes]  # what the stamp covers, keyed by path inside the artifact, the entry unstamped

    @property
    def path(self) -> str:
        """The artifact's host path: a folder entry's folder, else its file."""
        return self.at(".") if PurePosixPath(self.entry).name in FOLDERS else self.entry

    def at(self, rel: str) -> str:
        return (PurePosixPath(self.entry).parent / rel).as_posix()

    @property
    def pristine(self) -> bool:
        return provenance.pristine(self.files, self.stamp.source_hash)


@dataclass(frozen=True)
class Verdict:
    path: str  # the artifact's host path: a bundle's folder, else its file
    state: State
    factory: str
    have: str  # the host's version; empty when new
    want: str  # the source's version
    note: str  # what the run does about it, or how to change that
    moved: str = ""  # where the source writes it, when the host moved it from there
    diff: str = ""  # a hand-edit's unified diff against what --overwrite would write


@dataclass(frozen=True)
class Plan:
    verdicts: tuple[Verdict, ...]
    steps: tuple[Step, ...]  # in the order they run: per artifact, removals, files, then the entry
    others: tuple[str, ...]  # stamps from a factory this run does not hold
    left_out: tuple[str, ...]  # plugin hooks that run a file no materialized bundle holds
    warnings: tuple[str, ...] = ()  # what the run leaves anyway, such as an agent the plugin registers too
    migrated: migrations.Plan = migrations.Plan(SCHEMA_VERSION)  # the migrations the run makes first
    malformed: tuple[str, ...] = ()  # artifacts whose stamp does not parse, each with why: listed and left
    untracked: tuple[str, ...] = ()  # skills and commands the host holds with no stamp: listed and left
    available: tuple[str, ...] = ()  # the source's templates the host has not taken, as BUNDLE paths: listed
    targets: Targets | None = None  # the harnesses each kind's skill renders for, and those found but not targeted
    fresh: bool = False  # the host holds no manifest and nothing these sources wrote

    @property
    def conflicts(self) -> tuple[Step, ...]:
        return tuple(s for s in self.steps if s.action is Action.CONFLICT)


@dataclass(frozen=True)
class Targets:
    """The harnesses a run renders each kind's skill for, and the harness folders the host holds
    that no target covers, as the document plugin's scan reports its targets."""

    configured: tuple[str, ...]  # the harnesses rendered for, Claude Code first
    homes: tuple[str, ...]  # their skill folders, in the same order
    detected: tuple[str, ...]  # each harness folder the host holds that an adapter reads skills under
    unconfigured: tuple[str, ...]  # one line for each of those no target covers
    watched: tuple[str, ...] = ()  # the skill folders of the targets and of every adapter, where a copy may be

    def report(self) -> dict[str, list[str]]:
        return {"configured": list(self.configured), "detected": list(self.detected), "unconfigured": list(self.unconfigured)}


def targets(host: Path, manifest: materialize.Manifest | None, names: tuple[str, ...] | None) -> Targets:
    """The run's targets, and the harness folders the host holds that none of them covers: the top
    folder of each adapter's `skills`, such as `.cursor`. A target that cannot render counts as none
    here: kind_skills refuses it once a kind's skill would render for it."""
    try:
        adapters = kindskill.targets(manifest, names, materialize.ADAPTERS) if manifest is not None or names is not None else ()
        homes = kindskill.homes(adapters)
    except RenderError:
        adapters, homes = (), (kindskill.HOME,)
    configured = ("Claude Code", *(a.harness for a in adapters if a.skills and a.skills != kindskill.HOME))
    known = kindskill.targets(manifest, harness.names(materialize.ADAPTERS), materialize.ADAPTERS)
    detected, unconfigured = [], []
    for a in known:
        top = PurePosixPath(a.skills).parts[0] if a.skills else ""
        if not top or not (host / top).is_dir() or top in detected:
            continue
        detected.append(top)
        if not any(PurePosixPath(h).parts[0] == top for h in homes):
            unconfigured.append(f"{top}/: {a.harness} reads a project's skills from {a.skills}/, and the manifest does not target it. To render each kind's skill there, add `adapters/{a.name}.md` to the manifest's `targets`")
    watched = tuple(dict.fromkeys([*homes, *(a.skills for a in known if a.skills)]))
    return Targets(configured, homes, tuple(detected), tuple(unconfigured), watched)


def _files(host: Path, homes: tuple[str, ...] = ()) -> list[Path]:
    """The host's files a stamp can be on: none in EXCLUDED or in another repository, but Substrate's
    jobs and each kind's skill in one of `homes`, the folders of every harness Substrate has an adapter for."""
    out = []
    for dirpath, dirnames, filenames in os.walk(host):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED and not Path(dirpath, d, ".git").exists())
        out += [Path(dirpath, name) for name in sorted(filenames)]
    jobs = [file for job in materialize.JOBS.values() if (file := host.joinpath(*job)).is_file()]
    extra = [f for home in homes if EXCLUDED & set(PurePosixPath(home).parts) for f in sorted((host / home).glob(f"*/{BUNDLE}"))]
    return out + jobs + [f for f in extra if f not in out]


def scan(host: Path, overlay: Mapping[str, bytes] = MappingProxyType({}), homes: tuple[str, ...] = ()) -> tuple[list[Held], dict[str, str]]:
    """Every stamped artifact in the host but its manifest, and each artifact whose stamp does not
    parse, by its host path, with why. A folder with its own `.git` is another repository.
    `overlay` holds host files by path as the run's migrations leave them, read in place of the disk's.
    In a folder of `homes` that the walk excludes, such as `.cursor/skills`, only a kind's skill counts."""
    excluded = {f"{home}/{PurePosixPath(f).parent.name}/{BUNDLE}" for home in homes if EXCLUDED & set(PurePosixPath(home).parts) for f in (host / home).glob(f"*/{BUNDLE}")}

    def read(file: Path) -> bytes:
        rel = file.relative_to(host).as_posix()
        return overlay[rel] if rel in overlay else file.read_bytes()

    held, malformed = [], {}
    for file in _files(host, homes):
        rel = file.relative_to(host).as_posix()
        try:
            stamp = provenance.split(overlay[rel].decode("utf-8"), rel)[1] if rel in overlay else provenance.read(file)
            if stamp is None and PLUGIN_FORM.fullmatch(rel):
                stamp = provenance.plugin_form(read(file).decode("utf-8"), rel)
        except UnicodeDecodeError:
            continue
        except StampError as e:
            malformed[PurePosixPath(rel).parent.as_posix() if file.name in FOLDERS else rel] = f"the stamp does not parse: {e}"
            continue
        if rel in excluded and (stamp is None or stamp.source != kindskill.SOURCE):
            continue
        if stamp is not None and rel != materialize.MANIFEST:
            held.append(Held(rel, stamp, provenance.covered(file, read)))
    # A stamp inside a folder whose entry is stamped is part of that artifact, as the document
    # plugin stamps each script of a skill it writes.
    folders = {PurePosixPath(h.entry).parent for h in held if PurePosixPath(h.entry).name in FOLDERS} | {PurePosixPath(p) for p in malformed if not (host / p).is_file()}
    inside = lambda rel: any(f in folders for f in PurePosixPath(rel).parents)  # noqa: E731
    held = [h for h in held if PurePosixPath(h.entry).name in FOLDERS or not inside(h.entry)]
    return held, {p: why for p, why in malformed.items() if not (host / p).is_file() or not inside(p)}


def writes(host: Path, h: Held, a: Artifact, now: str, overlay: Mapping[str, bytes] = MappingProxyType({})) -> list[Step]:
    """Steps that make the host hold `a` in place of `h`: removals of files `a` lacks, then its
    files, the entry last, so a stamp never lands before the files it names."""
    files = a.written(now, h.stamp)
    out = [Step(p, Action.DELETE) for p in sorted({h.at(rel) for rel in h.files} - set(files))]
    for path, data in sorted(files.items(), key=lambda item: (item[0] == a.path, item[0])):
        file, executable = host / path, path.removeprefix(a.home + "/") in a.executable
        same = file.is_file() and (overlay[path] if path in overlay else file.read_bytes()) == data and (not executable or os.access(file, os.X_OK))
        out.append(Step(path, Action.SAME if same else Action.WRITE, data, executable))
    return out


def judge(host: Path, h: Held, source: Source, a: Artifact | None, now: str, gone: bool = False, overlay: Mapping[str, bytes] = MappingProxyType({}), orphaned: bool = False, mend: bool = False) -> tuple[State, list[Step]]:
    """The artifact's state, and the steps that would make it the source's (empty when there are none).

    `gone` says the source's version of it is no file at all (_gone), such as an agent once the
    host no longer holds the rendered library. `orphaned` says its input is gone from the host,
    such as a kind's skill once the manifest no longer registers the kind. `mend` takes a bundle
    that only lost files as the source's to put back, not as a hand edit.
    """
    if h.stamp.tier is Tier.DETACHED:
        return State.DETACHED, []
    if order(h.stamp.factory_version) > order(source.version):
        return State.AHEAD, []
    if orphaned:
        return State.ORPHAN, []
    if gone:
        return (State.REMOVED, [Step(h.at(rel), Action.DELETE) for rel in sorted(h.files)]) if h.pristine else (State.ORPHAN, [])
    if h.stamp.tier is Tier.GENERATED and a is None:
        if not (source.root / h.stamp.source).is_file():
            return State.ORPHAN, []
        return (State.CURRENT if h.pristine else State.HAND_EDITED), []
    if a is None:
        return State.ORPHAN, []
    steps = writes(host, h, a, now, overlay)
    if all(s.action is Action.SAME for s in steps):
        return State.CURRENT, []
    want, have = a.unstamped(), (h.files, provenance.plain(h.files))
    theirs = h.pristine or want in have or (mend and any(x.items() <= want.items() for x in have))
    return (State.STALE if theirs else State.HAND_EDITED), steps


def _acting(steps: list[Step]) -> list[Step]:
    """The steps that change the host, or stop the run."""
    return [s for s in steps if s.action in (Action.WRITE, Action.DELETE, Action.CONFLICT)]


def _detach(host: Path, h: Held, now: str) -> Step:
    """Restamp the entry as detached, every other byte as it is. A stamp in the document plugin's
    form becomes Substrate's, over the files as the host holds them."""
    stamp = replace(h.stamp, tier=Tier.DETACHED)
    if stamp.form is not provenance.Form.LINE:
        stamp = replace(stamp, form=provenance.Form.LINE, generated_at=now, source_hash=provenance.digest(h.files))
    text = provenance.stamp(h.files[PurePosixPath(h.entry).name].decode("utf-8"), stamp, h.entry)
    return Step(h.entry, Action.WRITE, text.encode(), os.access(host / h.entry, os.X_OK))


def _counts(steps: list[Step]) -> str:
    written, removed = (sum(s.action is x for s in steps) for x in (Action.WRITE, Action.DELETE))
    return f"{written} written" + (f", {removed} removed" if removed else "")


def _rendered(h: Held) -> bool:
    """Whether upgrade renders the artifact itself: a kind's skill, from the host's kinds."""
    return h.stamp.tier is Tier.GENERATED and h.stamp.source == kindskill.SOURCE


def _kind(h: Held) -> str:
    """The kind a kind's skill is for: the name of its folder."""
    return PurePosixPath(h.entry).parent.name


def _defined(host: Path, ours: list[Held], substrate: Source, overlay: Mapping[str, bytes]) -> tuple[list[Artifact], list[str]]:
    """Each kind the host defined and its operations, as this version writes them from the host's
    answers, and a warning for answers that are missing or do not read. Only a kind file define wrote counts: one
    the library ships, or the owner detached, is not the answers' to write."""
    manifest = materialize.host_manifest(host, overlay)
    names = [PurePosixPath(h.entry).stem for h in ours if h.stamp.source == define.SOURCE and h.stamp.tier is Tier.GENERATED and PurePosixPath(h.entry).parent.as_posix() == materialize.KINDS_HOME]
    if manifest is None or not names:
        return [], []
    kinds, _, _ = bind.load_kinds(manifest, host, {p: data.decode("utf-8") for p, data in overlay.items() if p.endswith(".md")})
    out, warnings = [], []
    for name in names:
        if name not in manifest.kinds:
            continue
        try:
            files = define.rewritten(host, name, manifest, kinds)
        except define.DefineError as e:
            warnings.append(f"{materialize.KINDS_HOME}/{name}/answers.json: {e}. The kind and its instructions stay as they are until it reads")
            continue
        if not files:
            warnings.append(f"{materialize.KINDS_HOME}/{name}/answers.json: missing, so upgrade cannot write the kind's instructions again. The define skill rebuilds it with `--regenerate {name}`")
        for path, text in files.items():
            at = PurePosixPath(path)
            out.append(Artifact(substrate, define.SOURCE, at.parent.as_posix(), at.name, Tier.GENERATED, {at.name: text.encode()}))
    return out, warnings


def _refuse_lost_frontmatter(host: Path) -> None:
    """Stop when the manifest has lost its frontmatter, before a migration gives it a new block that
    names no target. The next run would read that block and remove what the old one asked for. It is
    lost when a line stands above it, such as a merge conflict's marker, or when the host holds
    another harness's library and its manifest is gone or empty. A manifest from schema 1 may have none."""
    path = host / materialize.MANIFEST
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if parse.split_frontmatter(text)[0] is not None:
        return
    if re.search(r"^(schema-version|targets):", text, re.M):
        raise UpgradeError(f"{materialize.MANIFEST}: its frontmatter does not start on line 1, so nothing was written. Put the opening `---` on the first line, with every setting between it and the closing `---`, and run upgrade again")
    held = [f"{materialize.LIBRARY_HOME}/workflow.{t}" for t in materialize.LIBRARY_TARGETS if t != materialize.LIBRARY_TARGET]
    for folder in (f for f in held if (host / f).is_dir()):
        raise UpgradeError(f"{materialize.MANIFEST}: it has no frontmatter, and {folder}/ is there for a harness it used to target, so nothing was written. Restore the manifest from git, or delete that folder, and run upgrade again")


def _unread(host: Path, overlay: Mapping[str, bytes]) -> list[str]:
    """What stops the host's manifest from loading, and what the run did about it."""
    if not (host / materialize.MANIFEST).is_file() or materialize.host_manifest(host, overlay) is not None:
        return []
    text = overlay[materialize.MANIFEST].decode("utf-8") if materialize.MANIFEST in overlay else None
    found = bind.load_manifest(host / materialize.MANIFEST, host, text, set(overlay))[1]
    return [f"{materialize.MANIFEST} does not load, so its targets are not read and nothing is removed for them: {'; '.join(v.message for v in found)}"]


def _library_as_held(ours: list[Held], manifest: materialize.Manifest | None, names: tuple[str, ...] | None, name: str) -> tuple[tuple[str, ...], str]:
    """The harnesses beside Claude Code the host takes the library for, and the name its router takes.

    A manifest that does not load says neither, and a slip in it must not remove a library or move a
    router. So the host then keeps the harnesses and the router's name it already holds.
    """
    harnesses = materialize.library_targets(manifest, names)
    if manifest is not None:
        return harnesses, name
    held = {t for t in materialize.LIBRARY_TARGETS for h in ours if t != materialize.LIBRARY_TARGET and h.entry.startswith(f"{materialize.LIBRARY_HOME}/workflow.{t}/")}
    routers = [PurePosixPath(h.entry).parent.name for h in ours if h.stamp.source == materialize.ROUTER and h.entry.startswith(materialize.SKILLS_HOME + "/")]
    default = PurePosixPath(materialize.ROUTER).parent.name
    return tuple(t for t in materialize.LIBRARY_TARGETS if t in held or t in harnesses), name or next((r for r in routers if r != default), "")


def _gone(h: Held, a: Artifact | None, companions: set[str], library: bool, routers: dict[str, str], kinds: set[str] | None, homes: tuple[str, ...] = (kindskill.HOME,)) -> str:
    """Why the source's version of a held artifact is no file at all, or empty when it is not gone.

    A module of the checker goes when a newer checker has none of that name. An agent or a router goes with the rendered library, a harness's library and router go when the
    manifest no longer targets it, a router moves when the host's name changes (`routers` holds where
    each goes now, by the folder its harness reads skills from), and a kind's skill goes when its kind lists no triggers.
    `kinds` are the kinds the host's manifest registers, None when it does not load: then no
    kind's skill can be rendered, so none is gone, and nor is any harness's library or router.
    """
    if a is not None:
        return ""
    if _rendered(h):
        home = PurePosixPath(h.entry).parent.parent.as_posix()
        if kinds is not None and home not in homes:
            return f"the manifest no longer targets the harness that reads {home}/"
        return "its kind lists no triggers" if kinds is not None and _kind(h) in kinds else ""
    if PurePosixPath(h.entry).parent.as_posix() == materialize.CHECKER_HOME:
        return "the checker no longer has this module"
    if h.entry in companions and not library:
        return "it came with the rendered library, which the host no longer holds"
    if h.entry.startswith(materialize.LIBRARY_HOME + "/") and library and kinds is not None and h.stamp.source in materialize.LIBRARY_SOURCES:
        return "the manifest no longer targets the harness it was rendered for"
    if h.entry in companions and kinds is not None and h.stamp.source in materialize.ROUTERS and routers:
        home = PurePosixPath(h.entry).parent.parent.as_posix()
        if home not in routers:
            return f"the manifest no longer targets the harness that reads {home}/"
        return f"the host's router is now in {routers[home]}/, named by the manifest's `name` (`workflow` without one)"
    return ""


def _note(state: State, h: Held, source: Source, steps: list[Step], why: str = "") -> str:
    have, want = f"{h.stamp.factory} {h.stamp.factory_version}", f"{source.name} {source.version}"
    gone = bool(why)
    if state is State.REMOVED:
        return f"{have}, removed: {why}"
    if state is State.ORPHAN and _rendered(h) and not gone:
        return f"{have}, kept: the kind `{_kind(h)}` is gone from the manifest. Delete it, or rerun with --detach {h.path} to keep it as the host's"
    if state is State.ORPHAN and gone:
        return f"{have}, kept: {why}, and its file no longer matches its stamp. Delete it, or rerun with --detach {h.path} to keep it as the host's"
    if state is State.STALE:
        return f"{have} -> {source.version}, {_counts(steps)}"
    if state is State.HAND_EDITED and steps and h.stamp.source == define.SOURCE:
        return f"{have}, kept: it was edited by hand. To keep the change and get {want}'s text, put the change into the kind's answers.json, as the define skill's \"Learn from a mistake\" says, then rerun with --overwrite {h.path}; to keep the file as it is for good, rerun with --detach {h.path}"
    if state is State.HAND_EDITED and h.stamp.tier is Tier.GENERATED and not _rendered(h):
        return f"{have}, kept. It was written from the host's own input; rerun its generator to refresh it, or --detach {h.path} to keep it as the host's"
    if state is State.HAND_EDITED:
        return f"{have}, kept: its files no longer match its stamp. To take {want}'s version, rerun with --overwrite {h.path}; to keep yours and stop upgrading it, rerun with --detach {h.path}"
    if state is State.AHEAD:
        return f"{have}, kept: this run's {h.stamp.factory} is {source.version}, and upgrade never downgrades"
    if state is State.ORPHAN and (source.root / h.stamp.source).is_file():
        return f"{have}, kept: {want} writes nothing at {h.path}. Delete it, or rerun with --detach {h.path} to keep it as the host's"
    if state is State.ORPHAN:
        return f"{have}, kept: {want} no longer has {h.stamp.source}. Delete it, or rerun with --detach {h.path} to keep it as the host's"
    if state is State.DETACHED:
        return f"{have}, the host's: upgrade leaves it alone"
    return f"{have}"


def _schema_ahead(host: Path) -> int | None:
    """The host's manifest's schema version when it is newer than this Substrate reads, else None.
    A version that does not read is the migrations' to report."""
    try:
        text = provenance.split((host / materialize.MANIFEST).read_text(encoding="utf-8"), materialize.MANIFEST)[0]
        have = migrations.version(text, materialize.MANIFEST)
    except (OSError, UnicodeDecodeError, StampError, migrations.MigrationError, ValueError):
        return None
    return have if have > SCHEMA_VERSION else None


def _untracked(host: Path, held: list[Held], malformed: Mapping[str, str]) -> tuple[str, ...]:
    """The skills and commands Claude Code lists from the host that carry no stamp: a skill by its folder."""
    known = {h.path for h in held} | {h.entry for h in held} | set(malformed)
    found = [p.parent for p in sorted(host.glob(".claude/skills/*/SKILL.md"))] + sorted(host.glob(".claude/commands/*.md"))
    return tuple(rel for rel in (p.relative_to(host).as_posix() for p in found) if rel not in known)


def _diff(host: Path, steps: list[Step], overlay: Mapping[str, bytes]) -> str:
    """A unified diff from the host's files to what the steps write, for the text files they change."""
    out = []
    for s in steps:
        if s.action not in (Action.WRITE, Action.DELETE):
            continue
        file = host / s.path
        before = overlay[s.path] if s.path in overlay else file.read_bytes() if file.is_file() else b""
        try:
            old, new = before.decode("utf-8"), (s.data or b"").decode("utf-8") if s.action is Action.WRITE else ""
        except UnicodeDecodeError:
            continue
        out += difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{s.path}", f"b/{s.path}")
    return "".join(line if line.endswith("\n") else line + "\n" for line in out)


def _selected(host: Path, paths: tuple[str, ...], held: list[Held], flag: str) -> set[str]:
    """The entries of the artifacts each path names: a bundle by its folder or any file in it, else the file."""
    out = set()
    for p in paths:
        try:
            rel = (host / p).resolve().relative_to(host).as_posix()
        except ValueError:
            raise UpgradeError(f"--{flag} {p}: outside the host") from None
        match = [h.entry for h in held if rel in (h.path, h.entry) or (h.path != h.entry and rel.startswith(h.path + "/"))]
        if not match:
            raise UpgradeError(f"--{flag} {p}: no stamped artifact from this run's sources is there")
        out.add(match[0])
    return out


def _moves(held: list[Held], planned: dict[str, Artifact]) -> dict[str, str]:
    """Each held bundle the host moved, by its entry, to where the source writes it.

    A moved bundle keeps its stamp: the same factory, source file and entry name. It counts as
    moved only when the host holds nothing where the source writes it, and no other held bundle
    has the same stamp, so a copy beside the original stays an orphan.
    """
    at = {h.entry for h in held}
    out: dict[str, str] = {}
    for path, a in planned.items():
        # A generated folder is where its generator puts it, and the router where the host's name puts it.
        if path in at or a.entry not in FOLDERS or a.tier is Tier.GENERATED or a.origin == materialize.ROUTER:
            continue
        match = [h.entry for h in held if h.entry not in planned and h.stamp.factory == a.source.name and h.stamp.source == a.origin and PurePosixPath(h.entry).name == a.entry]
        if len(match) == 1:
            out[match[0]] = path
    return out


def _replaced(host: Path, artifacts: list[Artifact], held: list[Held], sources: Mapping[str, Source], now: str, overlay: Mapping[str, bytes], taking: set[str], keeping: set[str]) -> dict[str, bytes]:
    """The kind files the host holds that this run writes again, by path: stale ones, and edited
    ones the owner gives up with --overwrite. A kind's skill is rendered from these, so one run
    brings both. A kind the run leaves alone is not here, and its skill comes from the host's file."""
    kinds = {a.path: a for a in artifacts if a.home == materialize.KINDS_HOME}
    out: dict[str, bytes] = {}
    for h in held:
        a = kinds.get(h.entry)
        if a is None or h.entry in keeping:
            continue
        state, steps = judge(host, h, sources[h.stamp.factory], a, now, overlay=overlay)
        if state is State.STALE or (state is State.HAND_EDITED and h.entry in taking):
            out |= {s.path: s.data for s in steps if s.action is Action.WRITE}
    return out


def plan(host: Path, plugin: Path | None = None, bundles: tuple[str, ...] = (), overwrite: tuple[str, ...] = (), detach: tuple[str, ...] = (), now: str | None = None, extras: Collection[str] = (), library: bool = False, names: tuple[str, ...] | None = None, parts: Collection[str] | None = None) -> Plan:
    """What a run would do to the host. `parts` is for setup: it names what the
    host is to take besides what it holds, `library` or a template. That run also puts back each
    file a bundle or the library lost, and leaves out the warning that the plugin lists the
    library's agents too, which asks nothing of a person. Raises UpgradeError or MaterializeError when it cannot plan."""
    host = host.resolve()
    now = now or materialize.utc_now()
    substrate = Source.at(materialize.SUBSTRATE)
    verdicts: list[Verdict] = []
    ahead = _schema_ahead(host) if (host / materialize.MANIFEST).is_file() else None
    if ahead is not None:
        # The manifest is the host's, written for a newer Substrate: kept, and the rest planned.
        migrated = migrations.Plan(ahead)
        note = f"schema {ahead}, kept: this Substrate reads schema {SCHEMA_VERSION}, and upgrade never downgrades; upgrade Substrate to migrate it"
        verdicts.append(Verdict(materialize.MANIFEST, State.AHEAD, substrate.name, f"schema {ahead}", f"schema {SCHEMA_VERSION}", note))
    else:
        _refuse_lost_frontmatter(host)
        try:
            migrated = migrations.plan(host, host / materialize.MANIFEST) if (host / materialize.MANIFEST).is_file() else migrations.Plan(SCHEMA_VERSION)
        except migrations.MigrationError as e:
            raise UpgradeError(f"cannot migrate the host, so nothing was written: {e}") from None
    overlay = migrated.overlay
    aimed = targets(host, materialize.host_manifest(host, overlay), names)
    unread = _unread(host, overlay)
    if unread:  # what it targets is unknown, so no folder is known to be untargeted
        aimed = replace(aimed, unconfigured=())
    found, malformed = scan(host, overlay, aimed.watched)
    source = Source.at(plugin) if plugin is not None else substrate
    sources = {s.name: s for s in (substrate, source)}
    ours = [h for h in found if h.stamp.factory in sources and not materialize.copied(h.entry, h.stamp)]
    fresh = not ours and not (host / materialize.MANIFEST).exists()
    others = [f"{h.path}: from {h.stamp.factory} {h.stamp.factory_version}, which this run does not hold; name it with --plugin to upgrade it" for h in found if h.stamp.factory not in sources]
    # What came with the rendered library: its agents and the router. Each goes once
    # the library does.
    companions = {h.entry for h in ours if h.stamp.factory == substrate.name and (PurePosixPath(h.entry).parent.as_posix() == materialize.AGENTS_HOME or h.stamp.source in materialize.ROUTERS)}
    bundled = [
        PurePosixPath(h.stamp.source).parent
        for h in ours
        if h.stamp.factory == source.name and h.entry.endswith("/" + BUNDLE) and h.stamp.tier is Tier.MATERIALIZED and (source.root / h.stamp.source).is_file() and h.entry not in companions
    ]
    extras = {*extras, *(name for name, job in materialize.JOBS.items() if any(h.entry == "/".join(job) and h.stamp.factory == substrate.name for h in ours))}
    setup = parts is not None
    if setup:  # a library or a template that lost its stamped file still stands there
        library = "library" in parts or (host / materialize.LIBRARY_HOME / f"workflow.{materialize.LIBRARY_TARGET}").is_dir()
    library = library or any(h.entry.startswith(materialize.LIBRARY_HOME + "/") and h.stamp.factory == substrate.name for h in ours)
    own, adapters = materialize.own_kinds(host, materialize.host_manifest(host, overlay)), materialize.own_adapters(host)
    harnesses, name = _library_as_held(ours, materialize.host_manifest(host, overlay), names, materialize.host_name(host, overlay))
    quiet = materialize.quiet_kinds(host, materialize.host_manifest(host, overlay), name, library)
    # A template the source offers is available while no stamp came from it, this run does not
    # bring it, and no skill of the host's holds its name, which taking it would conflict with.
    taken = {PurePosixPath(h.stamp.source).parent.as_posix() for h in ours if h.stamp.factory == source.name}
    offered = (f"{materialize.TEMPLATE_HOME}/{n}" for n in materialize.templates(source))
    available = tuple(t for t in offered if t not in taken and PurePosixPath(t).name not in COVERED and not (host / materialize.SKILLS_HOME / PurePosixPath(t).name / BUNDLE).exists())
    if setup:
        bundles = (*bundles, *(t for t in available if (name_of := PurePosixPath(t).name) in parts or (host / materialize.SKILLS_HOME / name_of).is_dir()))
    bundles = tuple(dict.fromkeys(p.as_posix() for p in [*bundled, *map(PurePosixPath, bundles)]))
    available = tuple(t for t in available if t not in bundles)
    b = materialize.keep_own(materialize.build(plugin, bundles, extras, library, name, harnesses, quiet), own, adapters)
    taking, keeping = _selected(host, overwrite, ours, "overwrite"), _selected(host, detach, ours, "detach")
    if taking & keeping:
        raise UpgradeError(f"{sorted(taking & keeping)[0]}: named by both --overwrite and --detach")

    defined, unreadable = _defined(host, ours, substrate, overlay)
    bringing = materialize.arriving(host, b, now, overlay) | _replaced(host, [*b.artifacts, *defined], ours, sources, now, overlay, taking, keeping)
    bringing |= {a.path: a.files[a.entry] for a in defined if not (host / a.path).exists()}
    kinds = materialize.kind_skills(host, substrate, bringing, names)
    loaded = materialize.host_manifest(host, overlay)
    registered = set(loaded.kinds) if loaded is not None else None
    materialize.clash(b, kinds)
    # An artifact whose stamp does not parse is listed and left, so nothing is written in its place.
    planned = {a.path: a for a in [*b.artifacts, *defined, *kinds] if (a.home if a.entry in FOLDERS else a.path) not in malformed}
    routers = {PurePosixPath(a.home).parent.as_posix(): a.home for a in b.artifacts if a.origin == materialize.ROUTER}
    moves = _moves(ours, planned)
    steps: list[Step] = []
    for h in sorted(ours, key=lambda h: h.path):
        src, a = sources[h.stamp.factory], planned.pop(moves.get(h.entry, h.entry), None)
        moved = a.home if h.entry in moves else ""
        if moved:
            a = replace(a, home=PurePosixPath(h.entry).parent.as_posix())
        why = _gone(h, a, companions, library, routers, registered, aimed.homes)
        orphaned = _rendered(h) and a is None and registered is not None and _kind(h) not in registered and not why
        state, run = judge(host, h, src, a, now, bool(why), overlay, orphaned, setup)
        note = (f"moved from {moved}, " if moved else "") + _note(state, h, src, run, why)
        diff = _diff(host, run, overlay) if state is State.HAND_EDITED and h.entry not in keeping else ""
        if h.entry in keeping and state is not State.DETACHED:
            run, note = [_detach(host, h, now)], f"{h.stamp.factory} {h.stamp.factory_version}, detached: upgrade leaves it alone from now on"
        elif h.entry in taking and state is State.HAND_EDITED and a is not None:
            note = f"{h.stamp.factory} {h.stamp.factory_version}, overwritten with {src.name} {src.version}'s version: {_counts(run)}"
        elif h.entry in taking and state not in (State.CURRENT, State.STALE):
            raise UpgradeError(f"--overwrite {h.path}: it is {state.value}, so there is no source version to take. {note}")
        elif state not in (State.STALE, State.REMOVED):
            run = []
        verdicts.append(Verdict(h.path, state, h.stamp.factory, h.stamp.factory_version, src.version, note, moved, diff))
        steps += _acting(run)
    for a in sorted(planned.values(), key=lambda a: a.path):
        run = materialize.render(host, a, now, overlay)
        path = a.home if a.entry in FOLDERS else a.path
        verdicts.append(Verdict(path, State.NEW, a.source.name, "", a.source.version, f"{a.source.name} {a.source.version}, {_counts(run)}"))
        steps += _acting(run)

    steps += _acting(materialize.settings(host, b.hooks, extras) + materialize.gitignore(host) + (materialize.host_hook(host) if fresh else []))
    text = overlay[materialize.MANIFEST].decode("utf-8") if materialize.MANIFEST in overlay else None
    steps += _acting(materialize.manifest(host, b, sorted({a.path for a in [*b.artifacts, *defined, *kinds] if a.origin != materialize.ROUTER} | {h.entry for h in found if h.stamp.source not in materialize.ROUTERS}), now, text))
    materialize.leaks(steps)
    # A migrated file goes in first, unless a later step writes or removes it from the migrated state.
    later = {s.path for s in steps}
    steps = [Step(p, Action.WRITE, data, os.access(host / p, os.X_OK)) for p, data in sorted(overlay.items()) if p not in later] + steps
    skills = {h.entry: h.stamp.source for h in ours if h.stamp.factory == source.name and h.entry.endswith("/" + BUNDLE) and h.entry not in companions}
    skills |= {a.path: a.origin for a in b.artifacts if a.source == source and a.entry == BUNDLE and a.origin != materialize.ROUTER}
    materialize.single_tier(source, {p: (materialize.held(host, steps, p) or "", origin) for p, origin in skills.items()})
    agents = {h.entry for h in ours if h.entry in companions and h.stamp.source not in materialize.ROUTERS} | {a.path for a in b.artifacts if a.home == materialize.AGENTS_HOME}
    warnings = unread + unreadable + materialize.clashes(own, adapters) + materialize.quieted({k: v for k, v in quiet.items() if k not in own}) + ([] if setup else materialize.twice(host, steps, substrate, agents))
    return Plan(tuple(verdicts), tuple(steps), tuple(others), b.left_out, tuple(warnings), migrated, tuple(f"{p}: {why}" for p, why in sorted(malformed.items())), _untracked(host, found, malformed), available, aimed, fresh)


def carry_out(host: Path, result: Plan, proof: Callable[[Path], None] = lambda host: None) -> Plan:
    """Apply a plan when nothing conflicts, then write the index. When a write, the index or `proof`,
    which looks at the host the run leaves, raises, every file is put back."""
    if result.conflicts:
        return result
    host = host.resolve()
    with materialize.put_back(host, [*(s.path for s in result.steps), materialize.INDEX]):
        materialize.apply(host, result.steps)
        written = materialize.write_index(host)
        proof(host)
    return replace(result, steps=result.steps + ((written,) if written and written.action is Action.WRITE else ()))


def upgrade(host: Path, *args, **options) -> Plan:
    """Plan the run as plan() does, and carry it out."""
    return carry_out(host, plan(host, *args, **options))


UNTRACKED = "no provenance stamp, so upgrade leaves it alone"


def _offered(source: Source, template: str) -> str:
    return f"{source.name} {source.version} offers it and the host has not taken it; name it, as upgrade HOST {template}, to bring it in"


def _summary(result: Plan, dry_run: bool) -> dict[str, int | bool]:
    """The counts the text's last line gives: each state, untracked, available, and what the run writes."""
    out: dict[str, int | bool] = {s.value: sum(v.state is s for v in result.verdicts) for s in State}
    # A state is named `removed`, so the files the run deletes count as `deleted`.
    written, deleted = (sum(s.action is x for s in result.steps) for x in (Action.WRITE, Action.DELETE))
    out.update(untracked=len(result.untracked), available=len(result.available), malformed=len(result.malformed), conflicts=len(result.conflicts), written=written, deleted=deleted, dry_run=dry_run)
    return out


def report(result: Plan, source: Source, dry_run: bool) -> dict:
    """The plan as JSON data, in the document plugin's scan shape where the two line up.

    `installed` holds the versions the run upgrades to; `artifacts` holds one entry per artifact,
    with its state as `classification` and what the run does about it as `reasons`, the
    untracked, malformed and available ones included. The rest is Substrate's: the migrations,
    the steps that change the host, others' stamps, left-out hooks, warnings, and the counts.
    """
    substrate = Source.at(materialize.SUBSTRATE)
    artifacts: list[dict] = []
    for v in result.verdicts:
        entry = {"path": v.path, "classification": v.state.value, "factory": v.factory, "have": v.have, "want": v.want, "reasons": [v.note]}
        entry |= {k: x for k, x in (("moved", v.moved), ("diff", v.diff if dry_run else "")) if x}
        artifacts.append(entry)
    for line in result.malformed:
        path, _, why = line.partition(": ")
        artifacts.append({"path": path, "classification": "malformed", "reasons": [why]})
    artifacts += [{"path": p, "classification": "untracked", "reasons": [UNTRACKED]} for p in result.untracked]
    artifacts += [
        {"path": f"{materialize.SKILLS_HOME}/{PurePosixPath(t).name}/{BUNDLE}", "kind": "template", "template": t, "classification": "available", "reasons": [_offered(source, t)]}
        for t in result.available
    ]
    m = result.migrated
    return {
        "installed": {substrate.name: substrate.version, source.name: source.version, "schema-version": SCHEMA_VERSION},
        "artifacts": artifacts,
        "migrated": {"have": m.have, "want": m.want, "ran": list(m.ran), "files": sorted(m.files)} | ({"diff": m.diff({s.path: s.data for s in result.steps if s.action is Action.WRITE})} if dry_run and m.ran else {}),
        "steps": [{"path": s.path, "action": s.action.value} | ({"note": s.note} if s.note else {}) for s in result.steps],
        "others": list(result.others),
        "left_out": list(result.left_out),
        "warnings": list(result.warnings),
        "targets": result.targets.report() if result.targets else {},
        "summary": _summary(result, dry_run),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="upgrade", description="Bring a host's stamped artifacts up to the versions Substrate and a plugin hold now.")
    parser.add_argument("host", type=Path, help="the host repository")
    parser.add_argument("bundles", nargs="*", help="more skill folders inside the plugin to bring in, such as templates/lint")
    parser.add_argument("--plugin", type=Path, help="the plugin the host's bundles came from (default: Substrate)")
    parser.add_argument("--overwrite", action="append", default=[], metavar="PATH", help="take the source's version of this hand-edited artifact")
    parser.add_argument("--detach", action="append", default=[], metavar="PATH", help="keep this artifact as the host's, and leave it alone from now on")
    parser.add_argument("--ci", action="store_true", help="bring in Substrate's CI job when the host lacks it")
    parser.add_argument("--library", action="store_true", help="bring in the rendered workflow library when the host lacks it")
    parser.add_argument("--targets", type=materialize.names, metavar="A,B", help="the harnesses each kind's skill renders for in this run, such as cursor,codex, in place of the manifest's `targets`; '' renders Claude Code's alone")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, a diff of each file a migration changes and of each hand-edit against the source's version, and write nothing")
    parser.add_argument("--json", action="store_true", help="print the plan as one JSON object in place of the text")
    parser.add_argument("--version", action="version", version=f"upgrade {Source.at(materialize.SUBSTRATE).version}")
    args = parser.parse_intermixed_args(argv)  # bundles may follow --plugin
    if not args.host.is_dir():
        print(f"upgrade: {args.host} is not a folder", file=sys.stderr)
        return 2
    try:
        run = plan if args.dry_run else upgrade
        result = run(args.host, args.plugin, tuple(args.bundles), tuple(args.overwrite), tuple(args.detach), extras=("ci",) * args.ci, library=args.library, names=args.targets)
    except (UpgradeError, MaterializeError, StampError) as e:
        print(f"upgrade: {e}", file=sys.stderr)
        return 2
    source = Source.at(args.plugin if args.plugin is not None else materialize.SUBSTRATE)
    if args.json:
        json.dump(report(result, source, args.dry_run), sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
        return 1 if result.conflicts else 0
    m = result.migrated
    if m.ran:
        print(f"migrate schema {m.have} -> {m.want}: {', '.join(m.ran)}, {len(m.files)} files")
    for v in result.verdicts:
        if v.state is not State.CURRENT or v.moved:
            print(f"{v.state.value} {v.path}: {v.note}")
    for s in result.steps:
        if s.path in (materialize.MANIFEST, materialize.SETTINGS, materialize.GITIGNORE, materialize.INDEX) or s.action is Action.CONFLICT:
            print(f"{s.action.value} {s.path}" + (f": {s.note}" if s.note else ""))
    for line in result.left_out:
        print(f"left out {line}")
    for line in result.others:
        print(f"other {line}")
    for line in result.malformed:
        print(f"malformed {line}")
    for path in result.untracked:
        print(f"untracked {path}: {UNTRACKED}")
    for t in result.available:
        print(f"available {t}: {_offered(source, t)}")
    for line in result.warnings:
        print(f"warning {line}")
    for line in result.targets.unconfigured if result.targets else ():
        print(f"untargeted {line}")
    n = _summary(result, args.dry_run)
    count = ", ".join(f"{n[s.value]} {s.value}" for s in State) + f", {n['untracked']} untracked, {n['available']} available"
    if result.conflicts:
        done = f"nothing written, {n['conflicts']} conflicts"
    elif args.dry_run:
        done = "dry run, nothing written"
    else:
        done = _counts(list(result.steps))
    print(f"upgrade: {count}; {done}")
    if args.dry_run and m.ran:
        print(m.diff({s.path: s.data for s in result.steps if s.action is Action.WRITE}), end="")
    if args.dry_run:
        print("".join(v.diff for v in result.verdicts), end="")
    return 1 if result.conflicts else 0

if __name__ == "__main__":
    sys.exit(main())
