"""`python3 -m scripts.substrate.materialize HOST [BUNDLE ...] [--plugin ROOT] [--all] [--no-library] [--ci] [--dry-run]`
   `python3 -m scripts.substrate.materialize --list [--plugin ROOT]` | `--version`

Copy Substrate, and skill bundles from a plugin, into a host repository so that they run there
with neither installed. By default the host gets the whole runtime, wired together: everything
the plugin offers but `define` and `map`, which write new kinds and so stay with the plugin.
Under HOST it writes:

    .substrate/substrate/   the checker: every module `substrate check` imports, and provenance.py.
                            It holds the edit-time guard too (guard.py)
    .substrate/hooks/       the git pre-commit hook, which runs `check --staged`
    .substrate/kinds/       the library kinds. With the library come the workflow's kinds too
                            (model.WORKFLOW_KINDS), each with its operations in kinds/<name>/, which
                            the manifest registers and binds to its default folders (D151), such
                            as `docs/plans/*.md` for a plan, unless a file the host holds there
                            would be typed (D89). A kind the host already registers under
                            one of those names is the host's: the run keeps it, registers none of
                            the library's under that name, and says so (D91)
    .substrate/adapters/    the adapters. The manifest's `targets` can name a harness's, as
                            `targets: [adapters/cursor.md]`, and Claude Code's folder gets each kind's skill
                            with no target. One that runs programs runs once `## Collections` has its row
    .substrate/manifest.md  a starter manifest when the host has none. The host owns it: a later run
                            only appends the collections its artifacts need (manifest())
    .substrate/index.md     the disclosure index (index.py), generated from the host's files once
                            the run has written them (write_index())
    .substrate/.gitignore   the line that keeps git from listing the bytecode Python writes when the
                            checker runs. The host owns the file: a later run only appends that line
                            when it is missing (gitignore())
    <hooks>/pre-commit      when the host's core.hooksPath names its own folder inside HOST, as
                            `.githooks`: the host's pre-commit gains one line, right after its
                            shebang, that runs Substrate's, and keeps every line the host wrote.
                            A hook that runs Substrate's already is left alone (githooks.merged())
    .claude/settings.json   Substrate's own hooks (OWN_HOOKS: the guard before each file edit and each agent), and
                            ROOT's plugin hooks that run a materialized file, all with project
                            paths
    .substrate/library/workflow.claude-code/
                            the workflow library rendered for Claude Code (rendered.py,
                            LIBRARY_TARGET) as a host holds it, the adapter's `materialized` tier,
                            so a session reads it in Claude Code's names. One stamp, on the
                            folder's routing table, covers the folder
    .claude/agents/<name>.md
                            each agent of that folder, stamped, so the host's sessions spawn every
                            agent the folder names without the plugin
    .claude/skills/workflow/
                            the host's router (ROUTER), so the host has `/workflow` without the
                            plugin. It holds no routing rules: it points at the workflow skill in
                            the host's copy of the library. When the manifest names the host, with
                            `name: vault`, the router takes that name: .claude/skills/vault/ and `/vault`
    .substrate/library/workflow.codex/, .agents/skills/workflow/
                            the same library and router for Codex, when the manifest targets it, or
                            `--targets codex` names it for one run (LIBRARY_TARGETS)
    .claude/skills/<name>/  each BUNDLE, a skill folder in ROOT: SKILL.md, scripts/, references/ and evals/.
                            A file named test_* is the bundle's own test and stays with the plugin.
                            `--all` adds every template ROOT offers, each templates/<name>/ that
                            holds a SKILL.md, which `--list` prints
    .claude/skills/<kind>/  the skill of each of the host's kinds with triggers (kindskill.py), so a
                            plain request finds the kind. It is generated from the host's kinds,
                            as define writes it
    <skills>/<kind>/        the same skill for each harness the manifest targets, in the folder its
                            adapter's `skills` names: .cursor/skills/ for Cursor, .agents/skills/ for
                            Codex. `--targets cursor,codex` names the targets for one run in place
                            of the manifest's, and `--targets ''` renders Claude Code's alone
    .github/workflows/substrate-check.yml
                            with --ci only: a CI job that checks each pushed commit. It is the one
                            piece that runs outside the repository, on every push, and GitHub
                            refuses a push that adds a workflow from a token without workflow
                            permission, so a host asks for it

Three parts only setup adds, with `--with` and the name, since its plan says what a yes to each allows:
`updates`, .github/workflows/substrate-updates.yml, a weekly job that opens a pull request for a newer
Substrate, `waits`, .github/workflows/substrate-waits.yml, a daily job that opens an issue for each step
of a plan whose wait for something elsewhere is over, and `commit-check`, a hook in .claude/settings.json that turns the pre-commit check on in
each clone (githooks.turn_on).

`--no-library` leaves out the library, its agents and the router, 187 files and 3.9 MB, for a host
that does not route through the library. The rest is the checker and its wiring, which every
other piece relies on, so it has no switch.

`--dry-run` prints the plan, conflicts included, and writes nothing. A target whose skill cannot
render, such as an adapter with no `skills` folder, stops the run before it writes anything.

The host then runs `python3 .substrate/substrate check`. Each artifact carries a provenance stamp
(provenance.py). A file that a bundle's markdown names from outside the bundle is copied in and
named from the bundle, and a plugin-root path becomes a host path, so nothing names the plugin.

A re-run with the same sources changes nothing. A host file that differs from what the run would
write is a conflict: the run writes nothing and exits 1. A conflict on a file an earlier version
of Substrate wrote names `upgrade`, which migrates the host and keeps what the owner edited. It
exits 2 when it cannot plan, and when the model would list a skill twice, from the plugin and from
the host (single tier). The agents that come with the library are only one warning (listed_twice):
the plugin scopes its copies to its own name, so the two never collide, and a session lists both
only when it loads the plugin as well.
"""
from __future__ import annotations

import argparse
import ast
import copy
import datetime
import enum
import functools
import json
import os
import re
import sys
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from . import bind, cli, define, githooks, index, kindskill, parse, provenance, rendered, systems, validate
from .harness import RenderError
from .files import Files
from .index import HIDE
from .model import BUILTIN, SCHEMA_VERSION, TEXT_KINDS, WORKFLOW_KINDS, Manifest, folder_index
from .provenance import BUNDLE, Provenance, StampError, Tier
from .validate import PATH

PACKAGE = Path(__file__).resolve().parent
SUBSTRATE = PACKAGE.parents[1]
CHECKER_ROOTS = ("__main__", "provenance")
CHECKER_HOME = ".substrate/substrate"
KINDS_HOME = ".substrate/kinds"
ADAPTERS_HOME = ".substrate/adapters"
ADAPTERS_SOURCE = "library/adapters"
ADAPTERS = SUBSTRATE / ADAPTERS_SOURCE  # the adapters a run copies in, and `--targets` names
MANIFEST = ".substrate/manifest.md"
INDEX = ".substrate/index.md"  # beside the manifest, as index.path() names it
GITIGNORE = ".substrate/.gitignore"
# Running the checker writes bytecode beside it, `__main__`'s too: Python compiles a folder's
# __main__.py before any of it runs, so the checker cannot turn that off from inside.
PYCACHE = b"__pycache__/"
SKILLS_HOME = ".claude/skills"
AGENTS_HOME = ".claude/agents"
SETTINGS = ".claude/settings.json"
TEMPLATES = PACKAGE / "templates"
PRE_COMMIT = (".substrate/hooks", "pre-commit")  # (home, entry), as git's core.hooksPath names it
WORKFLOWS = ".github/workflows"
CI = (WORKFLOWS, "substrate-check.yml")
# The parts that run outside a person's own work, so a host takes each only when somebody names it.
# A job is one file that GitHub runs, and COMMIT_CHECK one hook in SETTINGS.
JOBS = {"ci": CI, "updates": (WORKFLOWS, "substrate-updates.yml"), "waits": (WORKFLOWS, "substrate-waits.yml")}
COMMIT_CHECK = "commit-check"
EXTRAS = (*JOBS, COMMIT_CHECK)
# The workflow library and its manifest, whose targets name the adapters it must render for.
LIBRARY = (SUBSTRATE / "library" / "workflow", SUBSTRATE / "library" / "workflow.manifest.md")
LIBRARY_HOME = ".substrate/library"
# The target whose render the plugin ships and every host takes: Claude Code's.
LIBRARY_TARGET = "claude-code"
# The targets a host can take a render of. Each but Claude Code's comes when the host's manifest
# targets it. Cursor's is checked and rendered, and no host takes it (decision D148).
LIBRARY_TARGETS = (LIBRARY_TARGET, "codex")
# What a host's library folder for each target is stamped with, a stamp upgrade may remove by.
LIBRARY_SOURCES = frozenset(f"library/workflow.{t}/{rendered.ROUTES}" for t in LIBRARY_TARGETS)
# The host's router, which comes with the library. It takes the host's name, its manifest's `name`,
# so `/vault` routes as `/workflow` does.
ROUTER = "scripts/substrate/templates/workflow/SKILL.md"
# Every source a Substrate version has stamped a host's router with. Version 0.8.0 and earlier wrote `/operate`.
ROUTERS = frozenset({ROUTER, "skills/operate/SKILL.md"})
# Substrate's own entries in a host's settings. The guard's `|| exit 1` makes every failure to run
# a non-blocking error: Python exits 2 when it cannot open the checker, and a hook's exit 2 refuses.
GUARD = 'python3 "$CLAUDE_PROJECT_DIR/.substrate/substrate" guard || exit 1'
OWN_HOOKS = {
    "PreToolUse": [{"matcher": matcher, "hooks": [{"type": "command", "command": GUARD}]} for matcher in ("Edit|Write|MultiEdit", "Agent|Task")],
}
# What the part COMMIT_CHECK adds. A session starts whatever becomes of it: the command has ten seconds, and never fails.
SWITCH = 'python3 "$CLAUDE_PROJECT_DIR/.substrate/substrate" commit-check --root "$CLAUDE_PROJECT_DIR" || exit 0'
SWITCH_HOOKS = {
    "SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": SWITCH, "timeout": 10}]}],
}
# Every command a Substrate version has written into a host's settings. A hook that runs one is
# Substrate's, so a later run may replace it. A command a version stops writing stays listed here.
RETIRED = (  # the reminders decision D156 removed: advice after each edit, and a question at each session start
    'python3 "$CLAUDE_PROJECT_DIR/.substrate/substrate" lint || exit 0',
    'python3 "$CLAUDE_PROJECT_DIR/.substrate/substrate" activate',
)
OWN_COMMANDS = frozenset({GUARD, SWITCH, *RETIRED})
# The collections a manifest needs for what a run writes: (glob, kind), each wanted while the
# host holds an artifact entry the glob matches.
STARTER = ((f"{KINDS_HOME}/*.md", "kind"), (f"{SKILLS_HOME}/*/SKILL.md", "skill"))
# `${CLAUDE_PLUGIN_ROOT}/path` or `$CLAUDE_PLUGIN_ROOT/path`, the path optional.
PLUGIN_ROOT = re.compile(r"\$\{?CLAUDE_PLUGIN_ROOT\}?(?:/((?:[\w.\-]+/)*[\w.\-]*))?")
PLUGIN_ROOT_NAME = b"CLAUDE_PLUGIN_ROOT"
QUIETED = re.compile(r"^triggers: .*\n|\n## Scoped\n(?:(?!## ).*\n)*", re.M)  # what a kind with no skill leaves out
# A bundle file whose name starts so is the bundle's own test, which a host does not take.
TESTS = "test_"
# A bundle's eval prompts, which a host takes with the rest of the bundle (R9) though no path names them.
EVALS = "evals"
# The plugin folder whose skill folders are templates: bundles a host takes, which the plugin does not list.
TEMPLATE_HOME = "templates"


class MaterializeError(Exception):
    """The run cannot plan: a source is unreadable, or the host copy would not work."""


@dataclass(frozen=True)
class Source:
    """A plugin that artifacts come from, as its plugin.json names it."""

    root: Path
    name: str
    version: str
    skills: tuple[str, ...] = ("skills",)  # folders whose <name>/SKILL.md the harness lists from the plugin
    agents: tuple[str, ...] = ()  # the agents the plugin registers, by their own names, unscoped

    @classmethod
    def at(cls, root: Path) -> Source:
        path = root / ".claude-plugin" / "plugin.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise MaterializeError(f"{root}: cannot read .claude-plugin/plugin.json: {e}") from None
        data = data if isinstance(data, dict) else {}
        name, version = data.get("name"), data.get("version")
        if not (isinstance(name, str) and name and isinstance(version, str) and version):
            raise MaterializeError(f"{path}: needs a name and a version")
        # A `skills` path in plugin.json adds a folder to the default one.
        extra = data.get("skills", [])
        extra = [extra] if isinstance(extra, str) else extra if isinstance(extra, list) else []
        skills = ("skills", *(PurePosixPath(p).as_posix() for p in extra if isinstance(p, str)))
        # An `agents` list in plugin.json replaces the default agents/ folder.
        listed = data.get("agents")
        listed = [listed] if isinstance(listed, str) else listed if isinstance(listed, list) else None
        files = [root / p for p in listed if isinstance(p, str)] if listed is not None else sorted((root / "agents").glob("*.md"))
        agents = tuple(sorted({agent_name(f.read_text(encoding="utf-8"), f) for f in files if f.is_file()}))
        return cls(root.resolve(), name, version, tuple(dict.fromkeys(skills)), agents)


def agent_name(text: str, path: str | Path) -> str:
    """The name a harness registers an agent file by: its frontmatter's `name`, else its file name."""
    try:
        name = (parse.parse_document(text).frontmatter or {}).get("name")
    except parse.ParseError:
        name = None
    return name if isinstance(name, str) and name else Path(path).stem


@dataclass
class Artifact:
    """What one stamp covers: an entry file and the rest of its bundle, as the host will hold them."""

    source: Source
    origin: str  # the entry's path inside the source, for the stamp
    home: str  # the host folder that holds the artifact
    entry: str  # the entry's path inside home; it carries the stamp
    tier: Tier
    files: dict[str, bytes] = field(default_factory=dict)  # path inside home -> content, entry unstamped
    sources: dict[str, Path] = field(default_factory=dict)  # path inside home -> the source file it copies
    executable: set[str] = field(default_factory=set)

    @property
    def path(self) -> str:
        """The entry's host path."""
        return f"{self.home}/{self.entry}"

    def unstamped(self) -> dict[str, bytes]:
        """The files the stamp's source-hash covers: the entry as it precedes its stamp."""
        return {**self.files, self.entry: provenance.normal(self.files[self.entry].decode("utf-8")).encode()}

    def written(self, now: str, old: Provenance | None = None) -> dict[str, bytes]:
        """Each file as a run writes it, keyed by host path, the entry stamped.

        A stamp that differs from `old` only in its time, or in how it spells the same version, keeps
        `old`'s, so a re-run writes the same bytes.
        """
        files = self.unstamped()
        prov = Provenance(self.source.name, self.source.version, self.origin, self.tier, now, provenance.digest(files))
        if old is not None and replace(old, generated_at=now, factory_version=prov.factory_version) == prov and provenance.same_version(old.factory_version, prov.factory_version):
            prov = old
        files[self.entry] = provenance.stamp(files[self.entry].decode("utf-8"), prov, self.entry).encode()
        return {f"{self.home}/{rel}": data for rel, data in sorted(files.items())}


class Action(enum.Enum):
    WRITE = "write"  # the host lacks the file, or it lacks the executable bit
    SAME = "same"  # the host holds these bytes already
    KEEP = "keep"  # the host owns the file: its manifest, or a detached artifact
    CONFLICT = "conflict"  # the host holds other bytes
    DELETE = "delete"  # upgrade: a bundle file the source no longer has


@dataclass(frozen=True)
class Step:
    path: str  # host path
    action: Action
    data: bytes = b""  # what the run would write; empty for a file the host keeps
    executable: bool = False
    note: str = ""


@dataclass(frozen=True)
class Plan:
    steps: tuple[Step, ...]
    left_out: tuple[str, ...]  # plugin hooks that run a file no materialized bundle holds
    warnings: tuple[str, ...] = ()  # what the run writes anyway, such as an agent the plugin registers too

    @property
    def conflicts(self) -> tuple[Step, ...]:
        return tuple(s for s in self.steps if s.action is Action.CONFLICT)


@functools.cache
def checker_modules() -> tuple[str, ...]:
    """The checker's modules: the package marker, and what CHECKER_ROOTS import from the package."""
    seen, todo = {"__init__"}, list(CHECKER_ROOTS)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse((PACKAGE / f"{name}.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                todo += [node.module.split(".")[0]] if node.module else [a.name for a in node.names]
    return tuple(sorted(seen))


def _text(path: Path) -> str:
    return provenance.normal(path.read_text(encoding="utf-8"))


def _find(token: str, bases: list[Path], root: Path) -> Path | None:
    """The first file `token` names from one of `bases` that lies inside `root`."""
    for base in bases:
        target = (base / token).resolve()
        if target.is_file() and target.is_relative_to(root):
            return target
    return None


def _rewrite(text: str, where: str, name: Callable[[str, bool], str | None]) -> str:
    """Rename the paths a markdown file names, through `name(token, plugin_root)`.

    Paths in the prose come first; fenced code is not read, as in the checker. Then every
    plugin-root path, wherever it is. `name` returns the new name, None to keep the token, or
    raises MaterializeError.
    """
    try:
        doc = parse.parse_document(text)
    except parse.ParseError as e:
        raise MaterializeError(f"{where}: {e}") from None

    def renamed(m: re.Match[str]) -> str:
        token = m.group().rstrip(".")
        new = name(token, False)
        return (token if new is None else new) + m.group()[len(token) :]

    lines = text.split("\n")
    for n, line in enumerate(doc.prose.split("\n"), doc.body_line - 1):
        if line and line == lines[n]:
            lines[n] = PATH.sub(renamed, line)
    return PLUGIN_ROOT.sub(lambda m: name(m.group(1) or "", True), "\n".join(lines))


def _plugin_root_error(where: str, token: str) -> MaterializeError:
    return MaterializeError(f"{where}: `${{CLAUDE_PLUGIN_ROOT}}/{token}` names no file a host can hold; name it from the bundle")


def _kind(substrate: Source, path: Path, index: dict[Path, str], quiet: Collection[str] = ()) -> Artifact:
    """A library kind. A path its body names in Substrate becomes the host copy's path. One in
    `quiet` loses its triggers and the playbooks its operations run, so it checks files and gets no skill."""
    where = f"{KINDS_HOME}/{path.name}"

    def name(token: str, plugin_root: bool) -> str | None:
        if plugin_root:
            raise _plugin_root_error(where, token)
        target = _find(token, [path.parent, SUBSTRATE], SUBSTRATE)
        return index.get(target) if target else None

    a = Artifact(substrate, path.relative_to(SUBSTRATE).as_posix(), KINDS_HOME, path.name, Tier.MATERIALIZED)
    a.files[path.name] = _rewrite(QUIETED.sub("", _text(path)) if path.stem in quiet else _text(path), where, name).encode()
    return a


def operation_files(kind_files: list[Path], quiet: Collection[str] = ()) -> list[Path]:
    """The operations define wrote beside each workflow kind and each text kind not in `quiet`,
    library/kinds/<name>/. Its answers and its template stay with the plugin: the host cannot
    regenerate a kind it did not define."""
    named = {*WORKFLOW_KINDS, *TEXT_KINDS} - set(quiet)
    return sorted(op for p in kind_files if p.stem in named for f, *_ in kindskill.OPERATIONS if (op := p.with_suffix("") / f).is_file())


def quiet_kinds(host: Path, manifest: Manifest | None, name: str = "", library: bool = True) -> dict[str, str]:
    """`adapter`, and each text kind in a host with the library, whose words the host uses already, with what uses them: a
    skill or a command of its own, a kind of its own, or the host's name, which its router takes. Two skills for one word
    would leave a request to chance, and the host's came first, so the library's stays out."""
    ours = (host / KINDS_HOME).resolve()
    own = {k: p for k, p in (manifest.kinds if manifest else {}).items() if not (p == ours / f"{k}.md" and (not p.is_file() or _from_library(p, k)))}
    words = {validate.key(t): f"the kind `{k}`" for k, kind in (bind.load_kinds(manifest, host)[0] if own else {}).items() if k in own for t in (k, *kind.triggers)}
    for file in sorted((host / SKILLS_HOME).glob("*/SKILL.md")) + sorted((host / ".claude/commands").glob("*.md")):
        try:
            stamp = provenance.read(file)
        except (StampError, OSError, UnicodeDecodeError):
            stamp = None
        if stamp is None or stamp.source != kindskill.SOURCE:
            words[validate.key(file.parent.name if file.name == BUNDLE else file.stem)] = f"`{bind.display(file, host)}`"
    if name:
        words[validate.key(name)] = "the name of this repository's router"
    out = {}
    for kind in (*TEXT_KINDS * library, systems.KIND):
        triggers = (parse.read_document(SUBSTRATE / "library" / "kinds" / f"{kind}.md").frontmatter or {}).get("triggers", [])
        used = next((words[k] for t in (kind, *triggers) if (k := validate.key(t)) in words), None)  # its skill has the kind's name, a trigger or not
        if used:
            out[kind] = used
    if "skill" in out:  # a principle is created by the steps of the skill it extends
        out.setdefault("principle", out["skill"])
    return out


def quieted(quiet: Mapping[str, str]) -> list[str]:
    """One line for each kind whose skill stays out."""
    return [f"{used} already answers to the word `{k}` here, so Substrate adds no `/{k}` skill. Its checks still work, as `check --as {k} <file>`" for k, used in sorted(quiet.items())]


def _operation(substrate: Source, path: Path) -> Artifact:
    """A workflow kind's operation, beside its kind in the host, each with its own stamp as define stamps them."""
    a = Artifact(substrate, path.relative_to(SUBSTRATE).as_posix(), f"{KINDS_HOME}/{path.parent.name}", path.name, Tier.MATERIALIZED)
    a.files[path.name] = _text(path).encode()
    return a


def own_kinds(host: Path, manifest: Manifest | None) -> dict[str, str]:
    """Each workflow kind, and `work-model`, the host registers as its own (D91): a kind of that name whose file is not
    the library's copy, as the run would write it. By name, the host path of the host's kind."""
    out = {}
    for name in (*WORKFLOW_KINDS, "work-model"):
        path = manifest.kinds.get(name) if manifest is not None else None
        ours = (host / KINDS_HOME / f"{name}.md").resolve()
        if path is None or path == ours and (not path.is_file() or _from_library(path, name)):
            continue
        out[name] = bind.display(path, host)
    for name in TEXT_KINDS:  # one the host defined where the library's would go; one it keeps elsewhere leaves the library's be
        path = manifest.kinds.get(name) if manifest is not None else None
        if path is not None and path == (host / KINDS_HOME / f"{name}.md").resolve() and path.is_file() and not _from_library(path, name):
            out[name] = bind.display(path, host)
    return out


def _from_library(path: Path, name: str) -> bool:
    stamp = provenance.peek(path)
    return stamp is not None and stamp.source == f"library/kinds/{name}.md"


def copied(path: str, stamp: Provenance) -> bool:
    """Whether an adapter at this host path is a copy of one of ours under another name, such as of `jira`, which is an
    example to copy. The copy brought our stamp along, and is the host's."""
    at, source = PurePosixPath(path), PurePosixPath(stamp.source)
    return at.parent.as_posix() == ADAPTERS_HOME and source.parent.as_posix() == ADAPTERS_SOURCE and at.name != source.name


def own_adapters(host: Path) -> list[str]:
    """Each name of an adapter of ours under which the host holds one that it wrote, in place of ours or before we had one."""
    def theirs(path: str) -> bool:
        try:
            stamp = provenance.read(host / path)
        except (StampError, OSError, UnicodeDecodeError):  # a stamp somebody broke is reported, and its file left
            return False
        return stamp is None or stamp.factory != "substrate" or copied(path, stamp)

    held = (f"{ADAPTERS_HOME}/{p.name}" for p in sorted(ADAPTERS.glob("*.md")))
    return [PurePosixPath(at).stem for at in held if (host / at).is_file() and theirs(at)]


def keep_own(b: Build, own: Mapping[str, str], adapters: Collection[str] = ()) -> Build:
    """The build without the library's copy of each workflow kind, and of each adapter, the host keeps as its own."""
    if not own and not adapters:
        return b
    gone = {f"library/kinds/{n}.md" for n in own} | {f"{ADAPTERS_SOURCE}/{n}.md" for n in adapters}
    artifacts = tuple(a for a in b.artifacts if a.origin not in gone and PurePosixPath(a.origin).parent.as_posix() not in {f"library/kinds/{n}" for n in own})
    return replace(b, artifacts=artifacts, kinds=tuple(k for k in b.kinds if k not in own))


def clashes(own: Mapping[str, str], adapters: Collection[str] = ()) -> list[str]:
    """One warning per workflow kind, and per adapter, the host keeps as its own (D91, D272). A `work-model` of its own gets none:
    `check --as` reads a file against the host's kind, and no playbook writes one."""
    return [
        f"the host registers its own kind `{n}`, {path}, so the library's is not registered: `check --as {n}` notes each file and checks nothing, and the playbook that writes one goes on without the check"
        for n, path in sorted(own.items()) if n in (*WORKFLOW_KINDS, *TEXT_KINDS)
    ] + [f"`{ADAPTERS_HOME}/{n}.md` is yours, so Substrate's adapter of that name stays out" for n in adapters]


# What a host's check reads of an adapter. The Names stay with the plugin, whose copy a run renders the library from: a
# host holds no library they could map, so `name-unmatched` would report every row of a target.
ADAPTER_COLUMNS = {"Capabilities": ("capability", "has", "skip"), "Abilities": ("ability", "of", "runs", "note"), "Saved": ("moment", "id", "of", "text", "state", "send", "stop", "note")}


def _adapter(substrate: Source, path: Path) -> Artifact:
    """An adapter as a host holds it, with its programs and saved answers, which run once the host's manifest names it
    (systems.py). Of a harness's file the host gets the frontmatter, and the columns that `check` and a try read. Its prose,
    its names and its evidence stay with the plugin: they cite the harness's docs and Substrate's research, which a host
    does not hold."""
    text = _text(path)
    doc = parse.parse_document(text)
    a = Artifact(substrate, path.relative_to(SUBSTRATE).as_posix(), ADAPTERS_HOME, path.name, Tier.MATERIALIZED)
    a.files.update(provenance.covered(path))
    if not doc.table("Capabilities"):
        return a
    front = text.split("\n---\n", 1)[0] + "\n---\n"
    reader = (doc.frontmatter or {}).get("harness") or path.stem
    blocks = [front, f"# {reader}", f"The capabilities {reader} has, and the skip line for each it lacks, as Substrate's adapter gives them. A manifest that names this file in `targets` gets each kind's skill in the folder `skills` names."]
    if any(r.get("runs") for r in doc.table("Abilities") or []):
        blocks.append(f"Its programs reach the agents in {reader} once the manifest has the row `| {ADAPTERS_HOME}/{path.name} | adapter |` at the top of `## Collections`.")
    for heading, columns in ADAPTER_COLUMNS.items():
        rows = doc.table(heading) or []
        if rows or heading == "Capabilities":
            used = [c for c in columns if c in columns[:3] or any(r.get(c) for r in rows)]
            lines = ["| " + " | ".join(used) + " |", "|" + "---|" * len(used), *("| " + " | ".join(parse.cell(r.get(c, "")) for c in used) + " |" for r in rows)]
            blocks += [f"## {heading}", "\n".join(lines)]
    a.files[path.name] = ("\n\n".join(b.rstrip("\n") for b in blocks) + "\n").encode()
    return a


def _skill(plugin: Source, folder: Path, owned: tuple[str, ...], index: dict[Path, str]) -> Artifact:
    """A skill folder's bundle, its own files only: SKILL.md and every file in its owned folders but
    the bundle's tests (TESTS), which run in the plugin and not in a host."""
    if not folder.is_dir():
        raise MaterializeError(f"no template or skill bundle at {folder.relative_to(plugin.root).as_posix()} in the plugin {plugin.name}")
    if not (folder / "SKILL.md").is_file():
        raise MaterializeError(f"{folder}: no SKILL.md, so it is not a skill bundle")
    a = Artifact(plugin, (folder / "SKILL.md").relative_to(plugin.root).as_posix(), f"{SKILLS_HOME}/{folder.name}", "SKILL.md", Tier.MATERIALIZED)
    for src in [folder / "SKILL.md"] + sorted(p for d in (*owned, EVALS) for p in (folder / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(TESTS)):
        _add(a, src.relative_to(folder).as_posix(), src.resolve(), index)
    return a


def _add(a: Artifact, rel: str, src: Path, index: dict[Path, str]) -> None:
    a.files[rel], a.sources[rel] = src.read_bytes(), src
    index.setdefault(src, f"{a.home}/{rel}")
    if os.access(src, os.X_OK):
        a.executable.add(rel)


def _vendor(a: Artifact, owned: tuple[str, ...], index: dict[Path, str]) -> None:
    """Make every path the bundle's markdown names through an owned folder resolve inside it.

    A path resolves from the bundle, from the plugin root (`skills/other/references/x.md`,
    `${CLAUDE_PLUGIN_ROOT}/scripts/x.py`), from the folder that holds the bundle, or from the
    plugin's skills by name (`other/references/x.md`). A file outside the bundle is copied to the
    same place under its owned folder, and every such path is named from the bundle. Each copied
    markdown file is read in turn, from the skill folder it came from.
    """
    root = a.source.root
    origins = {rel: a.sources[rel].parents[len(rel.split("/")) - 1] for rel in a.files if rel.endswith(".md")}
    todo = sorted(origins)
    while todo:
        rel = todo.pop(0)
        where, origin = f"{a.home}/{rel}", origins[rel]

        def name(token: str, plugin_root: bool) -> str | None:
            *folders, last = token.split("/")
            at = next((i for i, f in enumerate(folders) if f in owned), None)
            target = _find(token, [root] if plugin_root else [origin, root, origin.parent, root / "skills"], root)
            if at is None:
                if target in index:
                    return index[target]
                if plugin_root:
                    raise _plugin_root_error(where, token)
                return None
            tail = "/".join(folders[at:] + [last])
            if not last:  # a bare folder names no file
                return tail if plugin_root else None
            if target is None:
                raise MaterializeError(f"{where} names `{token}`, which is in neither the bundle nor the plugin {a.source.name}")
            have = a.sources.get(tail)
            if have is None:
                _add(a, tail, target, index)
                if tail.endswith(".md"):
                    origins[tail] = target.parents[len(folders) - at]
                    todo.append(tail)
            elif have != target:
                raise MaterializeError(f"{a.home}: `{tail}` would hold both {have} and {target}")
            return tail

        try:
            text = a.files[rel].decode("utf-8")
        except UnicodeDecodeError:
            raise MaterializeError(f"{where}: not UTF-8") from None
        a.files[rel] = _rewrite(text, where, name).encode()


def _index_of(glob: str) -> str | None:
    """The index of a default collection's folder, a path or a glob: the `README.md` beside the files
    in a skill's own folder, as a feature map's is, and the folder index anywhere else."""
    folder = glob.rpartition("/")[0]
    return f"{folder}/README.md" if folder.startswith(SKILLS_HOME + "/") else folder_index(glob)


def defaults(host: Path, have: Manifest | None, kinds: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """The default collections of the workflow kinds in `kinds` that the host's manifest `have`
    lacks, and the folder indexes its ignore list needs for them (D151). Each kind's globs are the
    `files` of its answers, which define renders into the kind. A glob is left out when the manifest
    binds or ignores its files already, or when a file the host holds would bind to it, its folder
    index aside: binding never types a file the host had (D89). Substrate's own files do not count."""
    globs = [(g, k) for k in kinds for g in json.loads((SUBSTRATE / "library" / "kinds" / k / "answers.json").read_text(encoding="utf-8")).get("files", [])]
    globs = [(g, k) for g, k in globs if have is None or not bind.placed(have, define._sample(g))]
    if not globs:
        return [], []
    held = [i.id for i in Files(host, [bind.glob_regex(g) for g in (have.ignore if have else ())]).list(*bind.SUFFIXES).found if not provenance.ours(host / i.id)]
    add = [(g, k) for g, k in globs if not any(bind.binds(bind.glob_regex(g), g, p) and not ((i := _index_of(g)) and bind.glob_regex(i).fullmatch(p)) for p in held)]
    if ("agent" in {k for _, k in add}) and "skill" not in {k for _, k in add} and not (have and bind.placed(have, define._sample(f"{SKILLS_HOME}/*/SKILL.md"))):
        add = [(g, k) for g, k in add if k != "agent"]  # an agent names the skill it reads first, which `check` finds only once skills are bound
    return add, [i for g, _ in add if (i := _index_of(g)) and bind.glob_regex(g).fullmatch(define._sample(i)) and not (have and i in have.ignore)]


def _starter(substrate: Source, kinds: tuple[str, ...], collections: list[tuple[str, str]], ignore: list[str]) -> Artifact:
    """A starter manifest: each collection binds a materialized file or is a library kind's default, so none is unmatched."""
    text = "\n".join([
        "---",
        f"schema-version: {SCHEMA_VERSION}",
        *([f"ignore: [{', '.join(ignore)}]"] if ignore else []),
        "---",
        "",
        "# Substrate",
        "",
        "This host's manifest. Substrate wrote it on the first materialize and never rewrites it, so the host owns it. Add a collection to check more of the host's files.",
        "",
        "## Collections",
        "",
        "| glob | kind |",
        "|---|---|",
        *(f"| {g} | {k} |" for g, k in collections),
        "",
        "## Kinds",
        "",
        "| name | path |",
        "|---|---|",
        *(f"| {k} | kinds/{k}.md |" for k in kinds),
        "",
    ])
    a = Artifact(substrate, Path(__file__).relative_to(SUBSTRATE).as_posix(), ".substrate", "manifest.md", Tier.GENERATED)
    a.files["manifest.md"] = text.encode()
    return a


def _append(text: str, heading: str, rows: list[dict[str, str]]) -> str:
    """`text` with `rows` after the last row of the table under `## heading`, cells in its header's
    order. A column of the host's table that a row does not fill, such as an optional one, is empty."""
    doc = parse.parse_document(text)
    prose = doc.prose.split("\n")
    start = next(n for n, line in enumerate(prose) if (m := parse.H2.fullmatch(line)) and m.group(1) == heading)
    first = end = next(n for n in range(start + 1, len(prose)) if prose[n].lstrip().startswith("|"))
    while end < len(prose) and prose[end].lstrip().startswith("|"):
        end += 1
    header = [c.strip().lower() for c in prose[first].strip().strip("|").split("|")]
    lines, at = text.split("\n"), doc.body_line - 1 + end
    return "\n".join(lines[:at] + ["| " + " | ".join(row.get(c, "") for c in header) + " |" for row in rows] + lines[at:])


def manifest(host: Path, b: Build, entries: list[str], now: str, text: str | None = None) -> list[Step]:
    """The host's manifest, given the artifact entries the host will hold.

    A host without one gets a starter. Otherwise the host owns it, and a run only appends: each
    STARTER collection that matches an entry the host's collections neither bind nor ignore, each
    default collection of a library kind the run brings (defaults()), with its folder index added
    to `ignore`, and its kind's row when the Kinds table lacks it. The work model gets a row alone:
    its file names its kind, so no collection would bring one. No line the host wrote changes
    but its `ignore` list, which only grows. A manifest still
    as Substrate wrote it is stamped again, so it stays recognizably Substrate's. The router
    asks for no collection, so a caller leaves it out of `entries`: the collection would bind nothing
    once the host drops the library, and `check` fails a collection whose kind had files at HEAD.
    `text` is the manifest as the run will have left it, when that is not what the file holds.
    """
    shipped = [k for k in (*WORKFLOW_KINDS, *TEXT_KINDS) if k in b.kinds and (k in WORKFLOW_KINDS or k not in b.quiet)]  # the kinds this run brings with their operations
    entries = [e for e in entries if not (e.endswith("/" + BUNDLE) and PurePosixPath(e).parent.name in {kindskill.skill(k) for k in (*shipped, systems.KIND)})]
    wanted = [(g, k) for g, k in STARTER if any(bind.glob_regex(g).fullmatch(e) for e in entries)]
    path = host / MANIFEST
    if not path.exists():
        bound, ignore = defaults(host, None, shipped)
        return render(host, _starter(b.substrate, b.kinds, [w for w in wanted if w not in bound] + bound, ignore), now)
    have, _ = bind.load_manifest(path, host, text)
    if have is None:
        return [Step(MANIFEST, Action.KEEP, note="the host's; it does not load, so no collection was added")]
    bound, ignore = defaults(host, have, shipped)
    add = [(g, k) for g, k in wanted if any(bind.glob_regex(g).fullmatch(e) and not bind.placed(have, e) for e in entries) and (g, k) not in bound] + bound
    register = [k for k in (*shipped, "work-model") if k in b.kinds and k not in have.kinds]
    if not (add or register):
        return [Step(MANIFEST, Action.KEEP, note="the host's")]
    text = path.read_text(encoding="utf-8") if text is None else text
    try:
        body, stamp = provenance.split(text, MANIFEST)
    except StampError:
        body, stamp = text, None
    new = define._ignore(_append(body, "Collections", [{"glob": g, "kind": k} for g, k in add]) if add else body, ignore)
    kinds = sorted({k for _, k in add if k not in have.kinds and k not in BUILTIN and k not in register}) + register
    if kinds:
        new = _append(new, "Kinds", [{"name": k, "path": f"kinds/{k}.md"} for k in kinds])
    if stamp is not None and provenance.digest({"manifest.md": body.encode()}) == stamp.source_hash:
        stamp = replace(stamp, factory_version=b.substrate.version, generated_at=now, source_hash=provenance.digest({"manifest.md": new.encode()}))
    data = provenance.stamp(new, stamp, MANIFEST) if stamp else new
    note = "added " + ", ".join([*(f"`{g} | {k}`" for g, k in add), *(f"registered `{k}`" for k in kinds), *(f"ignored `{i}`" for i in ignore)])
    return [Step(MANIFEST, Action.WRITE, data.encode(), note=note)]


def _hooks(plugin: Source, index: dict[Path, str]) -> tuple[dict[str, list[dict]], list[str]]:
    """The plugin's hooks with each plugin-root path made a project path, and the ones left out.

    A hook is left out when it runs a file no materialized bundle holds, so the host cannot run it.
    """
    path = plugin.root / "hooks" / "hooks.json"
    if not path.is_file():
        return {}, []
    try:
        events = json.loads(path.read_text(encoding="utf-8")).get("hooks", {})
        kept: dict[str, list[dict]] = {}
        left_out: list[str] = []
        for event, groups in events.items():
            for group in groups:
                hooks = []
                for hook in group["hooks"]:
                    command = hook.get("command", "")
                    missing = [m.group(1) or "" for m in PLUGIN_ROOT.finditer(command) if (plugin.root / (m.group(1) or "")).resolve() not in index]
                    if missing:
                        left_out.append(f"a {event} hook: `{command}` runs `{missing[0]}`, which no materialized bundle holds")
                        continue
                    hooks.append({**hook, "command": PLUGIN_ROOT.sub(lambda m: "$CLAUDE_PROJECT_DIR/" + index[(plugin.root / m.group(1)).resolve()], command)})
                if hooks:
                    kept.setdefault(event, []).append({**group, "hooks": hooks})
    except (ValueError, AttributeError, KeyError, TypeError) as e:
        raise MaterializeError(f"{path}: not a hooks file: {e!r}") from None
    return kept, left_out


def _where(group: dict) -> dict:
    """What decides when a group's hooks run: every key but the hooks, such as its matcher."""
    return {k: v for k, v in group.items() if k != "hooks"}


def holds(host: Path, extra: str) -> bool:
    """Whether the host has taken one of EXTRAS. It keeps a part until somebody takes that file, or that hook, out."""
    if extra in JOBS:
        return host.joinpath(*JOBS[extra]).is_file()
    file = host / SETTINGS
    return file.is_file() and json.dumps(SWITCH) in file.read_text(encoding="utf-8", errors="replace")


def settings(host: Path, hooks: dict[str, list[dict]], extras: Collection[str] = ()) -> list[Step]:
    """The host's project settings with Substrate's own hooks as this version writes them, and the
    plugin's hooks added. Everything else the host has there stays. The hook of COMMIT_CHECK is
    one of them where `extras` names it or the host holds it.

    A hook whose command is one Substrate writes (OWN_COMMANDS) is Substrate's. One this version
    does not write in that place, an older version's or one the host changed, is removed, and the
    step's note names it. The plugin's hooks are only added: once the host holds one, nothing
    tells it from a hook the host wrote.
    """
    path = host / SETTINGS
    wanted = [(event, _where(g), h) for own in (OWN_HOOKS, SWITCH_HOOKS if COMMIT_CHECK in extras or holds(host, COMMIT_CHECK) else {}) for event, groups in own.items() for g in groups for h in g["hooks"]]
    try:
        current = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        merged = copy.deepcopy(current)
        events = merged.setdefault("hooks", {})
        removed = []
        for event in list(events):
            kept, dropped = [], False
            for group in events[event]:
                stale = [h for h in group["hooks"] if h.get("command") in OWN_COMMANDS and (event, _where(group), h) not in wanted]
                removed += [f"{event} `{h['command']}`" for h in stale]
                group["hooks"] = [h for h in group["hooks"] if h not in stale]
                if group["hooks"] or not stale:
                    kept.append(group)
                else:
                    dropped = True
            events[event] = kept
            if dropped and not kept:
                del events[event]
        for event, where, hook in wanted:
            have = events.setdefault(event, [])
            if not any(_where(g) == where and hook in g["hooks"] for g in have):
                have.append({**where, "hooks": [hook]})
        for event, groups in hooks.items():
            have = events.setdefault(event, [])
            have.extend(g for g in groups if g not in have)
    except (ValueError, AttributeError, KeyError, TypeError) as e:
        raise MaterializeError(f"{path}: cannot add hooks to it: {e!r}") from None
    data = (json.dumps(merged, indent=2) + "\n").encode()
    note = "removed Substrate's hook " + ", ".join(removed) if removed else ""
    return [Step(SETTINGS, Action.SAME if merged == current else Action.WRITE, data, note=note)]


def gitignore(host: Path) -> list[Step]:
    """The host's .substrate/.gitignore with PYCACHE in it, every line the host wrote kept."""
    path = host / GITIGNORE
    have = path.read_bytes() if path.is_file() else b""
    if any(line.strip() == PYCACHE for line in have.splitlines()):
        return [Step(GITIGNORE, Action.SAME, have)]
    end = b"\n" if have and not have.endswith(b"\n") else b""
    return [Step(GITIGNORE, Action.WRITE, have + end + PYCACHE + b"\n")]


def host_hook(host: Path) -> list[Step]:
    """The host's own pre-commit with Substrate's check merged in, when git runs it and not Substrate's (githooks.merged())."""
    found = githooks.merged(host)
    if found is None:
        return []
    hook, text = found
    return [Step(hook.relative_to(host).as_posix(), Action.WRITE, text.encode("utf-8"), True, "the host's pre-commit now runs Substrate's check first")]


def _step(host: Path, path: str, data: bytes, executable: bool, note: str = "", overlay: Mapping[str, bytes] = MappingProxyType({})) -> Step:
    file = host / path
    if not file.exists():
        return Step(path, Action.WRITE, data, executable)
    if file.is_file() and (overlay[path] if path in overlay else file.read_bytes()) == data:
        if not executable or os.access(file, os.X_OK):
            return Step(path, Action.SAME, data, executable)
        return Step(path, Action.WRITE, data, executable)
    return Step(path, Action.CONFLICT, note=note or "the host's copy differs from what this run would write; move it aside, or stamp it detached to keep it")


def render(host: Path, a: Artifact, now: str, overlay: Mapping[str, bytes] = MappingProxyType({})) -> list[Step]:
    """The artifact's steps. A host copy stamped from the same files keeps its generated-at.
    `overlay` holds host files by path as a run will have rewritten them, such as a migration's."""
    try:
        old = provenance.split(overlay[a.path].decode("utf-8"), a.path)[1] if a.path in overlay else provenance.read(host / a.path)
    except StampError:
        old = None
    if old is not None and old.tier is Tier.DETACHED:
        return [Step(f"{a.home}/{rel}", Action.KEEP, note="detached") for rel in sorted(a.files)]
    note = f"the host holds {old.factory} {old.factory_version}'s copy: run upgrade, which brings it to {a.source.version} and keeps what the owner edited" if old is not None and old.factory == a.source.name else ""
    return [_step(host, path, data, path.removeprefix(a.home + "/") in a.executable, note, overlay) for path, data in a.written(now, old).items()]


@dataclass(frozen=True)
class Build:
    """What a run's sources provide, before it meets a host."""

    substrate: Source
    source: Source  # the plugin the bundles and hooks come from; Substrate when none is named
    artifacts: tuple[Artifact, ...]  # the checker, the library kinds, then the bundles
    kinds: tuple[str, ...]  # the library kinds a starter manifest registers
    hooks: dict[str, list[dict]]
    left_out: tuple[str, ...]  # plugin hooks that run a file no materialized bundle holds
    quiet: frozenset[str] = frozenset()  # the kinds that get no operations and no skill


def templates(source: Source) -> tuple[str, ...]:
    """The templates a plugin offers: each folder of TEMPLATE_HOME that holds a SKILL.md, by name."""
    home = source.root / TEMPLATE_HOME
    return tuple(sorted(d.name for d in home.iterdir() if (d / BUNDLE).is_file())) if home.is_dir() else ()


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _template(substrate: Source, home: str, entry: str) -> Artifact:
    """A file a host takes from Substrate's templates as it is, stamped."""
    src = TEMPLATES / entry
    a = Artifact(substrate, src.relative_to(SUBSTRATE).as_posix(), home, entry, Tier.MATERIALIZED)
    a.files[entry] = _text(src).encode()
    if os.access(src, os.X_OK):
        a.executable.add(entry)
    return a


def _renamed(text: str, name: str) -> str:
    """The text with each `/workflow` command, and each mention of the `workflow` skill, by the host's `name` when it has one."""
    old = PurePosixPath(ROUTER).parent.name
    return re.sub(rf"(?<![\w./-])/{old}\b", f"/{name}", text).replace(f"`{old}` skill", f"`{name}` skill") if name else text


def _router(substrate: Source, name: str, target: str = LIBRARY_TARGET, home: str = SKILLS_HOME) -> Artifact:
    """The host's router for one target, in the folder its harness reads skills from. With a host's
    `name`, its folder, its frontmatter `name` and each `/workflow` command in its text take that name."""
    text = _text(SUBSTRATE / ROUTER).replace(f"workflow.{LIBRARY_TARGET}/", f"workflow.{target}/")
    if target != LIBRARY_TARGET:  # a kind's own files name Claude Code's copy
        text = text.rstrip("\n") + f" Where a file of this repository names `{LIBRARY_HOME}/workflow.{LIBRARY_TARGET}/`, read the same path under `{LIBRARY_HOME}/workflow.{target}/`.\n"
    old = PurePosixPath(ROUTER).parent.name
    if name:
        text = _renamed(text.replace(f"\nname: {old}\n", f"\nname: {name}\n", 1), name)
    if target == "codex":  # Codex loads a skill by $name
        text = text.replace(f"Use for /{name or old},", f"Use for ${name or old},", 1)
    a = Artifact(substrate, ROUTER, f"{home}/{name or old}", BUNDLE, Tier.MATERIALIZED)
    a.files[BUNDLE] = text.encode()
    return a


def _library(substrate: Source, name: str = "", harnesses: Collection[str] = ()) -> list[Artifact]:
    """The workflow library as a host holds it, rendered for LIBRARY_TARGET and for each other of
    LIBRARY_TARGETS that `harnesses` names, with what a host needs to use it without the plugin.

    The render is the adapter's `materialized` tier, which names each agent as the host registers
    it. The folder is one artifact, whose entry is the routing table at its root, so its stamp
    covers the folder (provenance.FOLDERS). Each agent the library's manifest binds is one more, in
    AGENTS_HOME by its name, its text as the folder holds it: Claude Code registers a project's
    agents from there only. Another harness reads an agent's file in the folder. A router for each
    target is one more, where its harness reads skills, so the host has a command that enters the
    library, by the host's `name` when it has one.
    """
    root, manifest = LIBRARY
    report = cli.check(root, manifest)
    if report.manifest is None:
        raise MaterializeError(f"{manifest}: the workflow library's manifest does not load")
    out = []
    for adapter in (a.at(Tier.MATERIALIZED.value) for a in rendered.adapters(report.manifest) if a.name == LIBRARY_TARGET or (a.name in LIBRARY_TARGETS and a.name in harnesses)):
        try:
            files = rendered.tree(root, report.manifest, report.kinds, list(report.instances), adapter)
        except RenderError as e:
            raise MaterializeError(f"cannot render the workflow library for {adapter.harness}: {e}") from None
        folder = rendered.path(report.manifest, adapter)
        origin = folder.relative_to(manifest.parent.parent).as_posix()
        a = Artifact(substrate, f"{origin}/{rendered.ROUTES}", f"{LIBRARY_HOME}/{folder.name}", rendered.ROUTES, Tier.MATERIALIZED)
        a.files = {rel: data for rel, (data, _) in files.items()}
        a.executable = {rel for rel, (_, executable) in files.items() if executable}
        out.append(a)
        out.append(_router(substrate, name, adapter.name, adapter.skills))
        for inst in report.instances if adapter.name == LIBRARY_TARGET else ():
            kind = report.kinds.get(inst.kind)
            if kind is not None and kind.is_a("agent") and inst.path in files:
                agent = Artifact(substrate, f"{origin}/{inst.path}", AGENTS_HOME, f"{inst.id}.md", Tier.MATERIALIZED)
                agent.files[agent.entry] = _renamed(files[inst.path][0].decode(), name).encode()
                out.append(agent)
    return out


def build(plugin: Path | None = None, bundles: tuple[str, ...] = (), extras: Collection[str] = (), library: bool = True, name: str = "", harnesses: Collection[str] = (), quiet: Collection[str] = ()) -> Build:
    """Read the sources into artifacts. `name` is the host's, which its router takes, `extras` the parts of EXTRAS it brings,
    `harnesses` the targets it takes the library for beside Claude Code, and `quiet` the kinds that get no
    skill (quiet_kinds). Without the library no text kind gets one: the playbook that writes them is there. Raises MaterializeError when it cannot."""
    substrate = Source.at(SUBSTRATE)
    source = Source.at(plugin) if plugin is not None else substrate
    owned = tuple(parse.read_document(SUBSTRATE / "library" / "kinds" / "skill.md").frontmatter["bundle"])
    index: dict[Path, str] = {}  # source file -> host path, for every file the run copies

    artifacts = []
    for module in checker_modules():
        src = PACKAGE / f"{module}.py"
        a = Artifact(substrate, src.relative_to(SUBSTRATE).as_posix(), CHECKER_HOME, src.name, Tier.MATERIALIZED)
        a.files[src.name] = _text(src).encode()
        index[src] = f"{CHECKER_HOME}/{src.name}"
        artifacts.append(a)
    quiet = frozenset(quiet) | frozenset(() if library else TEXT_KINDS)
    kind_files = sorted(p for p in (SUBSTRATE / "library" / "kinds").glob("*.md") if library or p.stem not in WORKFLOW_KINDS)
    index.update({p: f"{KINDS_HOME}/{p.name}" for p in kind_files})
    adapter_files = sorted(ADAPTERS.glob("*.md"))
    skills = []
    for b in bundles:
        folder = (source.root / b).resolve()
        if not folder.is_relative_to(source.root):
            raise MaterializeError(f"{b} is outside the plugin {source.root}")
        skills.append(_skill(source, folder, owned, index))
    for a in skills:
        _vendor(a, owned, index)
    artifacts += [_template(substrate, *PRE_COMMIT)] + [_template(substrate, *job) for name_of, job in JOBS.items() if name_of in extras]
    artifacts += [_kind(substrate, p, index, quiet) for p in kind_files] + [_operation(substrate, p) for p in operation_files(kind_files, quiet)] + [_adapter(substrate, p) for p in adapter_files] + skills + (_library(substrate, name, harnesses) if library else [])
    hooks, left_out = _hooks(source, index)

    homes = [f"{a.home}/{rel}" for a in artifacts for rel in a.files]
    twice = sorted({h for h in homes if homes.count(h) > 1})
    if twice:
        raise MaterializeError(f"two artifacts would write {twice[0]}")
    kinds = tuple(p.stem for p in kind_files if p.stem != "kind")
    return Build(substrate, source, tuple(artifacts), kinds, hooks, tuple(left_out), quiet)


def host_manifest(host: Path, overlay: Mapping[str, bytes] = MappingProxyType({})) -> Manifest | None:
    """The host's manifest as the run leaves it, or None when it has none or it does not load.
    `overlay` holds host files by path as a migration rewrote them."""
    path = host / MANIFEST
    if not path.is_file() and MANIFEST not in overlay:
        return None
    return bind.load_manifest(path, host, overlay[MANIFEST].decode("utf-8") if MANIFEST in overlay else None, set(overlay))[0]


def host_name(host: Path, overlay: Mapping[str, bytes] = MappingProxyType({})) -> str:
    """The host's name, its manifest's `name`, which the host's router takes. Empty when the manifest
    names none, or holds a name `check` refuses. Read from the frontmatter alone, so a manifest whose
    kinds the run has yet to write still names the host."""
    path = host / MANIFEST
    try:
        text = overlay[MANIFEST].decode("utf-8") if MANIFEST in overlay else path.read_text(encoding="utf-8")
        name = (parse.parse_document(text).frontmatter or {}).get("name")
    except (OSError, UnicodeDecodeError, parse.ParseError):
        return ""
    return name if isinstance(name, str) and bind.NAME.fullmatch(name) else ""


def skill_homes(manifest: Manifest | None, targets: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """The folders that get each kind's skill: Claude Code's, and each target's, the manifest's or,
    for one run, the adapters `targets` names. Raises MaterializeError when a target cannot render."""
    try:
        return kindskill.homes(kindskill.targets(manifest, targets, ADAPTERS) if manifest is not None or targets is not None else ())
    except RenderError as e:
        raise MaterializeError(f"cannot render the kinds' skills: {e}") from None


def library_targets(manifest: Manifest | None, targets: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """The harnesses beside Claude Code that the host takes the library for: each of LIBRARY_TARGETS
    its manifest targets or, for one run, `targets` names. Raises MaterializeError when a target cannot be read."""
    try:
        named = [a.name for a in kindskill.targets(manifest, targets, ADAPTERS)] if manifest is not None or targets is not None else []
    except RenderError as e:
        raise MaterializeError(f"cannot render the workflow library: {e}") from None
    return tuple(n for n in LIBRARY_TARGETS if n in named and n != LIBRARY_TARGET)


def kind_skills(host: Path, substrate: Source, overlay: Mapping[str, bytes] = MappingProxyType({}), targets: tuple[str, ...] | None = None) -> list[Artifact]:
    """The skill of each of the host's kinds with triggers (kindskill.py), rendered from its kinds as
    the run leaves them, one copy in each folder skill_homes names. A skill is generated, from the
    host's own kinds, so a run renders it again when a kind changes. None when the host's manifest
    does not load: check reports that. Raises MaterializeError when a target cannot render."""
    manifest = host_manifest(host, overlay)
    if manifest is None:
        return []
    kinds, _, _ = bind.load_kinds(manifest, host, {p: data.decode("utf-8") for p, data in overlay.items() if p.endswith(".md")})
    skills = kindskill.skills(host, manifest, kinds, index.path(manifest), set(overlay))
    out = []
    for home in skill_homes(manifest, targets) if skills else ():
        for name, text in skills.items():
            a = Artifact(substrate, kindskill.SOURCE, f"{home}/{kindskill.skill(name)}", BUNDLE, Tier.GENERATED)
            a.files[BUNDLE] = text.encode()
            out.append(a)
    return out


def arriving(host: Path, b: Build, now: str, overlay: Mapping[str, bytes] = MappingProxyType({})) -> dict[str, bytes]:
    """`overlay` with each file the run brings that the host lacks, and the manifest as the run
    leaves it: what a kind's skill is rendered from, so a kind the run registers gets its skill in
    the same run. A file the host holds is read as it is, since the run may keep it."""
    out = dict(overlay)
    out |= {f"{a.home}/{rel}": data for a in b.artifacts for rel, data in a.files.items() if not (host / a.home / rel).exists()}
    text = overlay[MANIFEST].decode("utf-8") if MANIFEST in overlay else None
    out |= {s.path: s.data for s in manifest(host, b, [a.path for a in b.artifacts], now, text) if s.action is Action.WRITE}
    return out


def clash(b: Build, kinds: list[Artifact]) -> None:
    """Raise MaterializeError when a kind's skill would be written where another artifact is, such
    as a kind named as the host is, whose router takes that name."""
    at = {f"{a.home}/{rel}": a for a in b.artifacts for rel in a.files}
    for k in kinds:
        other = at.get(k.path)
        if other is not None:
            raise MaterializeError(f"{k.path}: the kind `{PurePosixPath(k.home).name}` has its skill where {other.origin} goes. Rename the kind, or change the manifest's `name`")


def listed(text: str) -> bool:
    """Whether the harness lists a SKILL.md to the model: unless its frontmatter hides it.

    One this parser refuses counts as listed, since the harness may read it.
    """
    try:
        frontmatter = parse.parse_document(text).frontmatter or {}
    except parse.ParseError:
        return True
    return frontmatter.get(HIDE) is not True


def held(host: Path, steps: list[Step], path: str) -> str | None:
    """The text at a host path once the steps have run, or None when no file will be there."""
    step = next((s for s in steps if s.path == path and s.action in (Action.WRITE, Action.SAME, Action.DELETE)), None)
    if step is not None:
        return None if step.action is Action.DELETE else step.data.decode("utf-8")
    file = host / path
    return file.read_text(encoding="utf-8") if file.is_file() else None


def single_tier(source: Source, copies: dict[str, tuple[str, str]]) -> None:
    """Raise MaterializeError when the model would list a skill from both the plugin and the host.

    `copies` maps each host SKILL.md taken from `source` to (the text the host will hold, the
    entry's path in the plugin). The plugin lists an entry in one of its skill folders.
    """
    for path, (text, origin) in sorted(copies.items()):
        plugin = source.root / origin
        loaded = PurePosixPath(origin).parent.parent.as_posix() in source.skills
        if loaded and plugin.is_file() and listed(plugin.read_text(encoding="utf-8")) and listed(text):
            raise MaterializeError(
                f"{path}: the model would list this skill twice, from the plugin {source.name} ({origin}) and from the host. "
                f"Keep one tier: set `{HIDE}: true` in one copy, or take the bundle from a plugin folder the harness does not load, such as templates/"
            )


def names_of(items: list[str]) -> str:
    quoted = [f"`{n}`" for n in items]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


def listed_twice(source: Source, agents: dict[str, str]) -> list[str]:
    """One warning that names each agent the host will hold that a session which also loads the
    plugin lists a second time, under the plugin's prefix. Empty when there is none.

    `agents` maps each AGENTS_HOME file to the text the host will hold. Unlike a skill copied as it
    is (single_tier), this is no error: Claude Code scopes the plugin's copies to the plugin's
    name, so the names never collide, and the host's copies spawn through the host's names. The
    plugin's copies cost only their listing tokens.
    """
    names = sorted(n for n in (agent_name(text, path) for path, text in agents.items()) if n in source.agents)
    if not names:
        return []
    return [
        f"a session that also loads the plugin {source.name} lists {names_of(names)} twice: from the host by {'these names' if len(names) > 1 else 'this name'}, "
        f"and from the plugin as {names_of([f'{source.name}:{n}' for n in names])}. The names never collide, and the host's copies route and spawn through the host's own, "
        f"so the plugin's copies cost only their listing tokens. To list each once, disable the plugin in this host while it defines no kinds, "
        f"or delete {LIBRARY_HOME}/ and run upgrade, which removes the host's copies"
    ]


def twice(host: Path, steps: list[Step], substrate: Source, agents: set[str]) -> list[str]:
    """listed_twice() over what the host will hold at the AGENTS_HOME files in `agents` once the steps have run."""
    return listed_twice(substrate, {p: text for p in agents if (text := held(host, steps, p)) is not None})


def leaks(steps: list[Step]) -> None:
    """Raise MaterializeError when a step would write the plugin-root variable, which a host does not set."""
    leaked = [s.path for s in steps if PLUGIN_ROOT_NAME in s.data]
    if leaked:
        raise MaterializeError(f"{leaked[0]} uses CLAUDE_PLUGIN_ROOT, which a host does not set, in a form this run cannot rewrite")


def plan(host: Path, plugin: Path | None = None, bundles: tuple[str, ...] = (), now: str | None = None, extras: Collection[str] = (), library: bool = True, targets: tuple[str, ...] | None = None) -> Plan:
    """What a run would do to the host. `targets` names the harnesses each kind's skill renders for
    in place of the manifest's. Raises MaterializeError when it cannot plan."""
    host = host.resolve()
    have = host_manifest(host)
    own, adapters = own_kinds(host, have), own_adapters(host)
    quiet = quiet_kinds(host, have, host_name(host), library)
    b = keep_own(build(plugin, bundles, extras, library, host_name(host), library_targets(have, targets), quiet), own, adapters)
    now = now or utc_now()
    kinds = kind_skills(host, b.substrate, arriving(host, b, now), targets=targets)
    clash(b, kinds)
    steps = manifest(host, b, [a.path for a in [*b.artifacts, *kinds] if a.origin != ROUTER], now)
    for a in [*b.artifacts, *kinds]:
        steps += render(host, a, now)
    steps += settings(host, b.hooks, extras) + gitignore(host) + host_hook(host)
    leaks(steps)
    skills = [a for a in b.artifacts if a.source == b.source and a.entry == BUNDLE and a.origin != ROUTER]
    single_tier(b.source, {a.path: (held(host, steps, a.path) or "", a.origin) for a in skills})
    warnings = clashes(own, adapters) + quieted({k: v for k, v in quiet.items() if k not in own}) + twice(host, steps, b.substrate, {a.path for a in b.artifacts if a.home == AGENTS_HOME})
    return Plan(tuple(sorted(steps, key=lambda s: s.path)), b.left_out, tuple(warnings))


@contextmanager
def put_back(host: Path, paths: Collection[str]) -> Iterator[None]:
    """All or nothing for a block that writes `paths`: when it fails, each file among them gets its
    bytes and mode back, and each file and folder the block added goes, before the error is raised again."""
    touched = [host / p for p in dict.fromkeys(paths)]
    before = {p: (p.read_bytes(), p.stat().st_mode) if p.is_file() else None for p in touched}
    absent = sorted({d for p in touched for d in p.parents if d.is_relative_to(host) and not d.exists()}, key=lambda d: len(d.parts), reverse=True)
    try:
        yield
    except BaseException:
        for path, held in before.items():
            if held is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(held[0])
                path.chmod(held[1])
        for folder in absent:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        raise


def apply(host: Path, steps: tuple[Step, ...]) -> None:
    """Run the steps in order, all or nothing: write each file through a temporary file renamed into
    place, and remove each file to delete with any folder that leaves empty."""
    with put_back(host, [s.path for s in steps if s.action in (Action.WRITE, Action.DELETE)]):
        _apply(host, steps)


def _apply(host: Path, steps: tuple[Step, ...]) -> None:
    for s in steps:
        path = host / s.path
        if s.action is Action.DELETE:
            path.unlink(missing_ok=True)
            for folder in path.parents:
                if folder == host or any(folder.iterdir()):
                    break
                folder.rmdir()
            continue
        if s.action is not Action.WRITE:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.materialize")
        try:
            tmp.write_bytes(s.data)
            if s.executable:
                tmp.chmod(tmp.stat().st_mode | 0o111)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def write_index(host: Path) -> Step | None:
    """Write the disclosure index beside the host's manifest when the host's files now generate
    other text (index.py), as `substrate index` does. None when the host's manifest does not load.

    It runs after a run's other writes, since the index reads what they wrote. It is generated and
    never edited, so it carries no stamp, and `check` fails it once it goes stale.
    """
    if not (host / MANIFEST).is_file():
        return None
    report = cli.check(host, host / MANIFEST)
    if report.manifest is None:
        return None
    file, data = index.path(report.manifest), index.render(host.resolve(), report.manifest, report.kinds, report.instances).encode()
    step = Step(file.relative_to(host).as_posix(), Action.SAME if file.is_file() and file.read_bytes() == data else Action.WRITE, data)
    apply(host, (step,))
    return step


def materialize(host: Path, plugin: Path | None = None, bundles: tuple[str, ...] = (), now: str | None = None, extras: Collection[str] = (), library: bool = True, targets: tuple[str, ...] | None = None) -> Plan:
    """Plan the run, and apply it when nothing conflicts, then write the index."""
    result = plan(host, plugin, bundles, now, extras, library, targets)
    if result.conflicts:
        return result
    host = host.resolve()
    apply(host, result.steps)
    written = write_index(host)
    return replace(result, steps=tuple(sorted(result.steps + ((written,) if written else ()), key=lambda s: s.path)))


def names(value: str) -> tuple[str, ...]:
    """A `--targets` value: adapter names split on commas, none for an empty one."""
    return tuple(dict.fromkeys(n.strip() for n in value.split(",") if n.strip()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="materialize", description="Copy Substrate's runtime and skill bundles into a host, stamped, so they run there without Substrate or the plugin.")
    parser.add_argument("host", type=Path, nargs="?", help="the host repository")
    parser.add_argument("bundles", nargs="*", help="skill folders inside the plugin, such as skills/lint")
    parser.add_argument("--plugin", type=Path, help="the plugin the bundles and hooks come from (default: Substrate)")
    parser.add_argument("--all", action="store_true", help=f"also take every template the plugin offers, each {TEMPLATE_HOME}/<name>/ with a SKILL.md")
    parser.add_argument("--ci", action="store_true", help=f"also write {'/'.join(CI)}, a GitHub Actions job that checks each pushed commit")
    parser.add_argument("--no-library", dest="library", action="store_false", help=f"leave out the workflow library under {LIBRARY_HOME}/, its agents and the router")
    parser.add_argument("--targets", type=names, metavar="A,B", help="the harnesses each kind's skill renders for in this run, such as cursor,codex, in place of the manifest's `targets`; '' renders Claude Code's alone")
    parser.add_argument("--dry-run", action="store_true", help="print what the run would do and write nothing")
    parser.add_argument("--list", action="store_true", help="print the templates the plugin offers, one name a line, and exit")
    parser.add_argument("--version", action="version", version=f"materialize {Source.at(SUBSTRATE).version}")
    args = parser.parse_intermixed_args(argv)  # bundles may follow --plugin
    try:
        source = Source.at(args.plugin) if args.plugin is not None else None
        if args.list:
            for name in templates(source or Source.at(SUBSTRATE)):
                print(name)
            return 0
        if args.host is None:
            parser.error("name a HOST to materialize into, with --all for every template the plugin offers, or give --list or --version")
        if not args.host.is_dir():
            print(f"materialize: {args.host} is not a folder", file=sys.stderr)
            return 2
        bundles = tuple(args.bundles) + (tuple(f"{TEMPLATE_HOME}/{n}" for n in templates(source or Source.at(SUBSTRATE))) if args.all else ())
        run = plan if args.dry_run else materialize
        result = run(args.host, args.plugin, tuple(dict.fromkeys(bundles)), extras=("ci",) * args.ci, library=args.library, targets=args.targets)
    except MaterializeError as e:
        print(f"materialize: {e}", file=sys.stderr)
        return 2
    for s in result.steps:
        if s.action is not Action.SAME:
            print(f"{s.action.value} {s.path}" + (f": {s.note}" if s.note else ""))
    for line in result.left_out:
        print(f"left out {line}")
    for line in result.warnings:
        print(f"warning {line}")
    count = {a: sum(s.action is a for s in result.steps) for a in Action}
    rest = f"{count[Action.SAME]} unchanged, {count[Action.KEEP]} kept, {count[Action.CONFLICT]} conflicts"
    if args.dry_run:
        print(f"materialize: dry run, nothing written: {count[Action.WRITE]} to write, {rest}")
    else:
        print(f"materialize: {'nothing written' if result.conflicts else f'{count[Action.WRITE]} written'}, {rest}")
        if off := githooks.inactive(args.host):
            print(off)
    return 1 if result.conflicts else 0

if __name__ == "__main__":
    sys.exit(main())
