"""A kind's skill: how a plain request, or a typed command, finds the kind's operations
(docs/research/discovery.md, design F).

A kind with triggers (model.Kind.triggers) gets one visible skill, `.claude/skills/<name>/SKILL.md`.
Its description holds the kind's triggers and nothing else, so the harness lists the words a person
uses for one file of the kind, and at a small window it still lists the kind's name. It is also the
kind's command: the user may type it, so `/<name>` and a route reach it (the document plugin's
separate command file and hidden skill are one file here). Its body is the kind's entry point:

    Routes             each route of `/<name>`: the operation files define wrote, store, list,
                       get and validate, each operation of the kind's logic file, and a stub for
                       each subscription handler that names no route
    Operation hooks    for each operation the logic file hooks, its `Before:` bodies under a
                       pre-hook label and its `After:` bodies under a post-hook label, verbatim and
                       in file order; each route that runs that operation names them
    Scoped             each Scoped row of the kind as "Before `<operation>`, follow `<path>`", the
                       path as the host finds it, in the host or in its library copy (D99)
    Lifecycle hooks    the guards, actions and notifications of each move, a `*` hook expanded to
                       every move into its state, and a hook on the exact move first
    Subscriptions      the logic file's subscriptions table, in its order, when it has one. Dispatch
                       reads the logic file itself, not this copy
    Dependencies       the kinds its fields, children and facets name, and the kinds that link to
                       it or host it, each with the file that holds its instructions
    Errors             every route ends with output

Define writes the skill with its kind, and again for every kind whose text the new one changes.
Materialize and upgrade render it again from the host's own kinds, so it follows a kind that
changes. It is stamped generated: upgrade rewrites a copy that still matches its stamp, and keeps
one a person edited.

Each harness the host's manifest targets (`targets`, adapter files beside the manifest) gets its own
copy, `<skills>/<name>/SKILL.md` in the folder the adapter's `skills` names, such as `.cursor/skills`
for Cursor and `.agents/skills` for Codex (decisions D101 to D104). Claude Code's folder always gets
one, so a host that targets nothing renders `.claude/skills/` alone. The copy is the same text in every
folder: its frontmatter holds only `name` and `description`, and its body names no harness tool. Each
copy carries its own stamp. A run may name its targets for once (`targets`), in place of the manifest's.

`check` reports `trigger-shared` for a trigger two kinds list, or one that is the name of another skill
a targeted harness lists, since the listing would then send the request to either, and `skills-unset`
for a target adapter that names no `skills` folder, which no copy can reach. In a host whose manifest keeps
a `## One-off skills` table it reports `skill-one-off` for a skill that opens by itself, comes from no
kind or bundle of Substrate's and has no row there. A host with no such table hears nothing.
"""
from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import bind, harness, parse, provenance, validate
from .model import ANY_KIND, BUILTIN_COMMANDS, FieldType, Format, HookKind, Instance, Kind, Manifest, OpPosition, Rule, Subscription, Violation, linked_from, reference

SOURCE = "scripts/substrate/kindskill.py"
HOME = ".claude/skills"
CHECK = "python3 .substrate/substrate check"
# The operation files define writes beside a kind, each with the route that reaches it, what it
# does, and the operation a logic file's hook names to run with it.
OPERATIONS = (
    ("create.md", "create", "Create one", "create"),
    ("edit.md", "edit <file>", "Edit one", "edit"),
    ("transition.md", "status <file> <new-status>", "Change its status", "transition"),
    ("split.md", "split <file> <section>", "Move a section to its own file", None),
    ("merge.md", "merge <file> <section>", "Fold a section's file back in", None),
)
HOOKED = "with the hooks under `## Operation hooks`"
FOLDERS = (("playbooks", "playbooks"), ("principles", "principles"))
HIDE = "disable-model-invocation"
RULES = {
    "trigger-shared": Rule("No two types, and no type and another skill, answer to the same words.", "A request with those words could open either one."),
    "skills-unset": Rule("Each harness the manifest targets says which folder it reads skills from.", "A type's skill would have nowhere to go, so that harness would never offer it."),
    "skill-one-off": Rule("A skill that opens by itself comes from a type, or has a row that says why not.", "Nothing else keeps its words apart from other skills' or its text up to date."),
}
HOOK_TABLES = (
    (HookKind.GUARD, "Guards", ("move", "condition", "on failure")),
    (HookKind.ACTION, "Actions", ("move", "does", "skill")),
    (HookKind.NOTIFY, "Notifications", ("move", "does")),
)


@dataclass(frozen=True)
class Route:
    """What a person types after `/<kind>`, and what it does."""

    args: str
    does: str


@dataclass(frozen=True)
class OpHooks:
    """The bodies a logic file runs before and after one operation's steps, each in file order."""

    operation: str
    before: tuple[str, ...]
    after: tuple[str, ...]


@dataclass(frozen=True)
class Page:
    """What a kind's skill says, every path relative to the host's root."""

    kind: Kind
    files: tuple[str, ...]  # the globs that bind the kind's files
    home: str  # the folder beside the kind's definition that holds its operations
    routes: tuple[Route, ...]  # in the order the skill lists them
    op_hooks: tuple[OpHooks, ...]  # in the order of the kind's operations
    hooks: tuple[tuple[HookKind, tuple[str, ...]], ...]  # one row per hook on each concrete move, wildcards expanded
    subscriptions: tuple[Subscription, ...]
    reads: tuple[str, ...]  # the kinds its fields, children and facets name, one line each
    consumers: tuple[str, ...]  # the kinds that link to it or host it, one line each
    folders: tuple[str, ...]  # the kind's own folders in home that exist: playbooks, principles
    index: str  # the index of every kind
    scoped: tuple[tuple[str, str], ...] = ()  # each Scoped row's operation and what it runs, its path as the host finds it


def skill(name: str) -> str:
    """The name of the kind `name`'s skill: the kind's own, unless a project skill of that name would
    replace a built-in command of Claude Code (D125), as one named `plan` would replace `/plan`."""
    return f"workflow-{name}" if name in BUILTIN_COMMANDS else name


def kind_of(folder: str) -> str:
    """The kind whose skill() is `folder`."""
    name = folder.removeprefix("workflow-")
    return name if skill(name) == folder else folder


def path(name: str, home: str = HOME) -> str:
    """Where the skill of the kind `name` lives in a host, in Claude Code's folder or another `home`."""
    return f"{home}/{skill(name)}/SKILL.md"


def targets(manifest: Manifest, names: Sequence[str] | None = None, library: Path | None = None) -> tuple[harness.Harness, ...]:
    """The harnesses a run renders each kind's skill for: the manifest's targets, or, for one run,
    the adapters `names` names, each `<name>.md` in the folder `library`. Raises harness.RenderError
    for a name no adapter there holds, or a target that does not read."""
    if names is None:
        files = list(manifest.targets)
    else:
        known = harness.names(library) if library is not None and library.is_dir() else []
        unknown = [n for n in names if n not in known]
        if unknown:
            raise harness.RenderError(f"no adapter is named `{unknown[0]}`; the adapters are {', '.join(f'`{k}`' for k in known) or 'none'}")
        files = [library / f"{n}.md" for n in names]
    out = []
    for file in files:
        try:
            out.append(harness.Harness.read(file))
        except (OSError, parse.ParseError) as e:
            raise harness.RenderError(f"the target `{file.name}` does not read: {e}") from None
    return tuple(out)


def homes(adapters: Iterable[harness.Harness]) -> tuple[str, ...]:
    """The folders that get a copy of each kind's skill: Claude Code's, then each target's `skills`,
    once each. Raises harness.RenderError for a target that names none, or names a folder outside the
    host."""
    out = [HOME]
    for a in adapters:
        folder = PurePosixPath(a.skills) if a.skills else None
        if folder is None or folder.is_absolute() or ".." in folder.parts or folder.as_posix() in ("", "."):
            why = "names no `skills` folder" if folder is None else f"names `{a.skills}`, which is no folder inside the host"
            raise harness.RenderError(f"the target `{a.name}` {why}, so no kind's skill can render for {a.harness}; set its `skills`, such as `.cursor/skills`, or drop it from `targets`")
        out.append(folder.as_posix())
    return tuple(dict.fromkeys(out))


def operations(kind: Kind) -> tuple[str, ...]:
    """The operation files define writes for the kind: create and edit, transition with a
    lifecycle, and split and merge with a facet."""
    wanted = {"create.md", "edit.md"} | ({"transition.md"} if kind.lifecycle else set()) | ({"split.md", "merge.md"} if kind.facets else set())
    return tuple(f for f, *_ in OPERATIONS if f in wanted)


def files(manifest: Manifest, name: str) -> tuple[str, ...]:
    """The globs that bind the kind's files, in the manifest's order."""
    return tuple(c.glob for c in manifest.collections if c.kind == name)


def home(root: Path, manifest: Manifest, name: str) -> Path:
    """The folder beside the kind's definition that holds its operations."""
    return (manifest.kinds.get(name) or (manifest.path.parent / "kinds" / f"{name}.md").resolve()).with_suffix("")


def chain(root: Path, manifest: Manifest, kind: Kind) -> tuple[Path, ...]:
    """The folders that may hold the kind's operations: its own, then each ancestor's, nearest
    first, so an extension follows its base's steps until it writes its own (D129)."""
    return tuple(home(root, manifest, n) for n in (kind.name, *kind.ancestors))


def sources(root: Path, manifest: Manifest, kind: Kind, pending: Collection[str] = ()) -> dict[str, str]:
    """Each operation file the kind has, with the folder, from the root, of the nearest kind in its
    chain that holds it or that `pending` is about to write."""
    out = {}
    for op in operations(kind):
        for folder in chain(root, manifest, kind):
            if (folder / op).is_file() or bind.display(folder / op, root) in pending:
                out[op] = bind.display(folder, root)
                break
    return out


def _logic_sources(root: Path, manifest: Manifest, kind: Kind) -> dict[str, str]:
    """Each logic operation with the logic file of the nearest kind in its chain that declares it."""
    out: dict[str, str] = {}
    for folder in reversed(chain(root, manifest, kind)):
        file = folder / bind.LOGIC
        try:
            own = bind.read_logic(file) if file.is_file() else None
        except (parse.ParseError, bind.LogicError):
            own = None
        for o in own.operations if own else ():
            out[o.name] = bind.display(file, root)
    return out


def _op_hooks(kind: Kind) -> tuple[OpHooks, ...]:
    """Each operation the logic file hooks, with its bodies before and after, in file order."""
    def bodies(op: str, position: OpPosition) -> tuple[str, ...]:
        return tuple(h.body for h in kind.logic.hooks if h.operation == op and h.position is position)

    found = (OpHooks(op, bodies(op, OpPosition.BEFORE), bodies(op, OpPosition.AFTER)) for op in kind.operations)
    return tuple(h for h in found if h.before or h.after)


def _routes(kind: Kind, at: str, ops: dict[str, str], bound: bool = True, logic_at: dict[str, str] | None = None) -> tuple[Route, ...]:
    """Every route of the kind's command: its operation files, the reads every kind has, its logic
    file's operations, and a stub for each subscription handler that names neither a route nor an
    operation. A route whose operation has hooks names them."""
    hooked = {h.operation for h in _op_hooks(kind)}

    def hooks(op: str | None) -> str:
        return f", {HOOKED}" if op in hooked else ""

    by_file = {f: (args, label, op) for f, args, label, op in OPERATIONS}
    out = [Route(by_file[f][0], f"{by_file[f][1]}: follow `{ops[f]}/{f}`{hooks(by_file[f][2])}") for f in ops]
    if "create.md" not in ops:  # its page is all there is, as for an adapter
        out.insert(0, Route("create", f"Create one: follow `{at}.md`, which says what one holds and how it is made{hooks('create')}"))
    if "create.md" in ops:
        out.insert(1, Route("store", f"Store one whose content is given, such as by another agent: follow `{ops['create.md']}/create.md` with that content{hooks('create')}, and ask only for what it lacks"))
    out += [
        Route("list", "List every file of the kind in a table: its path, and its title, status and date when it has them. Say so when there is none") if bound else Route("list", "No collection binds a file of the kind, so list only the files the request names, in a table: its path, and its title, status and date when it has them"),
        Route("get <file>", "Show one file's header row, how many records it holds, and its last five rows. Say so when no file matches" if kind.format is Format.TSV else "Show one file's frontmatter and its section headings. Say so when no file matches"),
        Route("validate [<file>]", f"Run `{CHECK} <file>`, or on every file of the kind when none is named, and report each line it prints") if bound else Route("validate <file>", f"Run `{CHECK} --as {kind.name} <file>`, and report each line it prints. No collection binds a file of the kind, so name the file"),
    ]
    logic = f"{at}/logic.md"
    out += [Route(o.name, f"Follow `{(logic_at or {}).get(o.name, logic)}`, under `## Operation: {o.name}`{hooks(o.name)}") for o in kind.logic.operations]
    named = {r.args.split()[0] for r in out} | set(kind.operations)
    stubs = dict.fromkeys(s.handler for s in kind.logic.subscriptions if s.handler not in named)
    out += [Route(h, f"A subscription handler with no steps yet: say so, and that `## Operation: {h}` in `{logic}` gives it steps") for h in stubs]
    return tuple(out)


def _hooks(kind: Kind) -> tuple[tuple[HookKind, tuple[str, ...]], ...]:
    """One row per hook on each move of the lifecycle: a `*` hook becomes a row on every move into
    its state, and a hook on the exact move replaces the `*` ones of its kind (Kind.hooks_on)."""
    if not (kind.hooks and kind.lifecycle):
        return ()
    rows = []
    for frm, to in kind.lifecycle.moves:
        if frm is None:
            continue
        move = f"{frm} -> {to}"
        for h in kind.hooks_on(frm, to):
            if h.hook is HookKind.GUARD:
                cells = (move, h.does or f"{h.skill} passes", h.message or "the skill's reason")
            elif h.hook is HookKind.ACTION:
                cells = (move, h.does, h.skill)
            else:
                cells = (move, h.does)
            rows.append((h.hook, cells))
    return tuple(rows)


def _where(root: Path, manifest: Manifest, kinds: dict[str, Kind], name: str) -> str:
    """Where the instructions of the kind `name` are: its skill, else its definition."""
    if name in kinds and kinds[name].triggers and name in manifest.kinds:
        return f"`{path(name)}`"
    if name in manifest.kinds:
        return f"`{bind.display(manifest.kinds[name], root)}`"
    if name == ANY_KIND:
        return "any file a kind of this host binds"
    return "not a kind of this host yet"


def page(root: Path, manifest: Manifest, kind: Kind, kinds: dict[str, Kind], ops: dict[str, str], index: Path, pending: Collection[str] = ()) -> Page:
    """The skill of `kind` in the host the manifest describes, which registers the kind, given the
    host's kinds, the kind's operation files, and the index."""
    folder = home(root, manifest, kind.name)
    at = bind.display(folder, root)
    every = kinds | {kind.name: kind}
    reads = []
    for f in kind.links:
        if f.target != kind.name:
            many = f.type is FieldType.LINKS
            what = "file of any kind" if f.target == ANY_KIND else f.target
            reads.append(f"`{f.name}` names {f'{what} records' if many else f'a {what}'}: {_where(root, manifest, every, f.target)}")
    reads += [f"its `{s.heading}` section may move to `{s.file}`, a {s.kind}: {_where(root, manifest, every, s.kind)}" for s in kind.facets]
    reads += [f"it hosts {c.name}, {c.kind} files at `{c.path}` from its own folder: {_where(root, manifest, every, c.kind)}" for c in kind.children]
    consumers = [f"{other} links to it through `{r.field}`: {_where(root, manifest, every, other)}" for other, r in linked_from(every, kind.name) if other != kind.name]
    for other in sorted(every):
        place = every[other].place(kind.name) if other != kind.name else None
        if place:
            consumers.append(f"a {other} may hold one at `{place}` from its own folder: when the request names a {other}, ask which one, and place the new file there")
    folders = tuple(name for name, _ in FOLDERS if (folder / name).is_dir())
    scoped = tuple((s.operation, s.runs.replace(ref, validate.find(root, ref, pending) or ref, 1)) for s in kind.scoped for ref in (reference(s.runs),))
    globs = files(manifest, kind.name)
    return Page(kind, globs, at, _routes(kind, at, ops, bool(globs), _logic_sources(root, manifest, kind)), _op_hooks(kind), _hooks(kind), kind.logic.subscriptions, tuple(reads), tuple(dict.fromkeys(consumers)), folders, bind.display(index, root), scoped)


def skills(root: Path, manifest: Manifest, kinds: dict[str, Kind], index: Path, pending: Collection[str] = ()) -> dict[str, str]:
    """The skill of each kind with triggers, by the kind's name, as the host's kinds and files have it now.
    It lists the operations the kind's folder holds, or that `pending`, host paths a run is about to
    write, adds."""
    out = {}
    for name in sorted(n for n, k in kinds.items() if k.triggers and n in manifest.kinds):
        folder = home(root, manifest, name)
        out[name] = render(page(root, manifest, kinds[name], kinds, sources(root, manifest, kinds[name], pending), index, pending))
    return out


def uses(root: Path, manifest: Manifest, kinds: dict[str, Kind], name: str) -> tuple[str, ...]:
    """The files the skill of the kind `name` is made from, its own first: each kind it says something of, and their logic files."""
    kind = kinds[name]
    told = [name, *kind.ancestors, *(f.target for f in kind.links), *(s.kind for s in kind.facets), *(c.kind for c in kind.children),
            *(other for other, _ in linked_from(kinds, name)), *(n for n, k in kinds.items() if k.place(name))]
    files = [f for n in dict.fromkeys(told) if n in manifest.kinds for f in (manifest.kinds[n], bind.logic_file(manifest.kinds[n])) if f.is_file()]
    return tuple(bind.display(f, root) for f in (*files, manifest.path))


@dataclass(frozen=True)
class Source:
    """The files that hold one type, from the root."""

    name: str
    page: str
    logic: str
    answers: str  # what `define` writes the page and the steps from, or empty when there is none
    steps: tuple[str, ...]


def held(root: Path, manifest: Manifest) -> list[Source]:
    """The files of each type the manifest registers that are under the root."""
    out = []
    for name, file in manifest.kinds.items():
        if file.is_relative_to(root.resolve()):
            folder = file.with_suffix("")
            answers = folder / "answers.json"
            steps = tuple(bind.display(folder / op, root) for op, *_ in OPERATIONS if (folder / op).is_file())
            out.append(Source(name, bind.display(file, root), bind.display(bind.logic_file(file), root), bind.display(answers, root) if answers.is_file() else "", steps))
    return out


def description(kind: Kind) -> str:
    return ", ".join(kind.triggers)


def _table(header: tuple[str, ...], rows: Iterable[tuple[str, ...]]) -> list[str]:
    def line(cells: tuple[str, ...]) -> str:
        return "| " + " | ".join(parse.cell(c) for c in cells) + " |"

    return [line(header), "|" + "---|" * len(header), *(line(r) for r in rows)]


def render(p: Page) -> str:
    k = p.kind
    front = "\n".join(["---", f"name: {skill(k.name)}", f"description: {json.dumps(description(k), ensure_ascii=False)}", "---"])
    blocks = [front, f"# {k.title}", k.description]
    if p.files:
        blocks.append(f"Files: {', '.join(f'`{g}`' for g in p.files)}.")
    routes = "\n".join(f"- `/{skill(k.name)} {r.args}`: {r.does}." for r in p.routes)
    blocks += ["## Routes", f"Type `/{skill(k.name)}` and a route, or ask in plain words and take the route the request means. Before you write, change or move a file, read the operation the route names and follow it.", routes]
    if p.op_hooks:
        blocks += ["## Operation hooks", f"From `{p.home}/logic.md`. Run an operation's pre-hook before its first step and its post-hook after its last step, before you say what it did."]
        for h in p.op_hooks:
            blocks.append(f"### {h.operation}")
            for label, bodies in (("Pre-hook", h.before), ("Post-hook", h.after)):
                if bodies:
                    blocks += [f"**{label}:**", *bodies]
    if p.scoped:
        blocks += ["## Scoped", "Where an operation runs a playbook or principle of its own, read it first and follow it with the operation's steps.", "\n".join(f"- Before `{op}`, follow `{runs}`." for op, runs in p.scoped)]
    if p.hooks:
        blocks += ["## Lifecycle hooks", "A move runs its guards first, and any that fails refuses it: change nothing, and say why. Then the move, then its actions, whose failure is reported while the move stands, then its notifications, which never block."]
        for hook, title, header in HOOK_TABLES:
            rows = [cells for h, cells in p.hooks if h is hook]
            if rows:
                blocks += [f"### {title}", "\n".join(_table(header, rows))]
    if p.subscriptions:
        rows = [(s.event, s.handler, s.condition) for s in p.subscriptions]
        blocks += ["## Subscriptions", f"The events this kind listens for, in the order `{p.home}/logic.md` lists them. Dispatch reads that file, not this table.", "\n".join(_table(("event", "handler", "condition"), rows))]
    if p.reads or p.consumers:
        blocks.append("## Dependencies")
        if p.reads:
            blocks += ["Reads from, and where each kind's instructions are:", "\n".join(f"- {line}" for line in p.reads)]
        if p.consumers:
            blocks += ["Consumed by:", "\n".join(f"- {line}" for line in p.consumers)]
    if p.folders:
        blocks.append(" ".join(f"Its own {label}: `{p.home}/{name}/`." for name, label in FOLDERS if name in p.folders))
    blocks += [
        "## Errors",
        "Every route ends by saying what it did: the file it wrote, the move it made, or what it found. When no file matches, a move is not allowed, or a guard refuses, say so in one line, name what is allowed, and change nothing. Never stop silently.",
        f"Every kind, one line each, with the skill that holds its instructions: `{p.index}`. When a request touches another kind too, read its line and its skill.",
    ]
    return "\n\n".join(b for b in blocks if b) + "\n"


def triggered(kind_file: Path) -> bool:
    """Whether a kind definition on disk lists triggers, read from its frontmatter alone."""
    try:
        return bool((parse.read_document(kind_file).frontmatter or {}).get("triggers"))
    except (OSError, parse.ParseError):
        return False


def listed(root: Path, folders: Iterable[str] = (HOME,)) -> dict[str, str]:
    """Each skill a harness lists from the host's project folders, by name, with its path: the first
    folder's when two hold one of that name."""
    out: dict[str, str] = {}
    for file in (f for home in folders for f in sorted((root / home).glob("*/SKILL.md"))):
        try:
            front = parse.read_document(file).frontmatter or {}
        except (OSError, parse.ParseError):
            continue
        name = front.get("name")
        if front.get(HIDE) is not True:
            out.setdefault(name if isinstance(name, str) and name else file.parent.name, bind.display(file, root))
    return out


def folders(root: Path, manifest: Manifest) -> tuple[tuple[str, ...], list[Violation]]:
    """The folders the targeted harnesses list skills from, Claude Code's first, and `skills-unset`
    for each target that names none. A target that does not read is left out: the check reports it."""
    found, out = [HOME], []
    for file in manifest.targets:
        try:
            a = harness.Harness.read(file)
        except (OSError, parse.ParseError):
            continue
        try:
            found += [h for h in homes([a]) if h != HOME]
        except harness.RenderError as e:
            out.append(Violation(bind.display(file, root), "skills-unset", str(e).split(";")[0], "set `skills` to the folder where the harness reads a project's skills, such as `.cursor/skills`, or drop the adapter from the manifest's `targets`"))
    return tuple(dict.fromkeys(found)), out


def _made(kinds: dict[str, Kind], folders: Iterable[str]) -> set[str]:
    """Where the kinds' own skills are."""
    return {path(n, home) for n, k in kinds.items() if k.triggers for home in folders}


def one_offs(root: Path, manifest: Manifest, kinds: dict[str, Kind], instances: Iterable[Instance]) -> dict[str, str]:
    """Each skill that opens by itself and that neither a kind nor Substrate generates, with its path, by name: what the
    harness lists here, and each skill the manifest binds elsewhere, such as a plugin's own."""
    homes_, _ = folders(root, manifest)
    made = _made(kinds, homes_)
    bound = {i.path: i for i in instances if i.kind in kinds and kinds[i.kind].is_a("skill") and i.frontmatter.get(HIDE) is not True}
    found = {p: n for n, p in listed(root, homes_).items()} | {p: str(i.frontmatter.get("name") or PurePosixPath(p).parent.name) for p, i in bound.items()}
    return {n: p for p, n in sorted(found.items()) if p not in made and not provenance.ours(root / p)}


def untyped(root: Path, manifest: Manifest, kinds: dict[str, Kind], instances: Iterable[Instance]) -> list[Violation]:
    """`skill-one-off`, in a host whose manifest has a `## One-off skills` table: a skill that opens by
    itself, comes from no kind and is not in the table, and a row for one that is gone."""
    if manifest.one_offs is None:
        return []
    found, file = one_offs(root, manifest, kinds, instances), bind.display(manifest.path, root)
    out = [Violation(p, "skill-one-off", f"`{n}` opens by itself and comes from no type, so nothing keeps its words apart from the others or its text up to date", f"define a type that generates it, hide it with `{HIDE}: true`, or add it to `## One-off skills` in {file} with the reason") for n, p in found.items() if n not in manifest.one_offs]
    return out + [Violation(file, "skill-one-off", f"`{n}` is in `## One-off skills`, and no such skill opens by itself", "take its row out") for n in manifest.one_offs if n not in found]


def violations(root: Path, manifest: Manifest, kinds: dict[str, Kind]) -> list[Violation]:
    """`trigger-shared`: a trigger two kinds list, or one that names another skill the harness lists."""
    named = sorted(n for n, k in kinds.items() if k.triggers)
    if not named:
        return []
    homes_, out = folders(root, manifest)
    owner: dict[str, str] = {}
    hint = "keep it in one kind's `triggers` (define's answers hold them for a kind define wrote, so change them there and run define again)"
    for name in named:
        file = bind.display(manifest.kinds[name], root)
        for t in kinds[name].triggers:
            first = owner.setdefault(validate.key(t), name)
            if first != name:
                out.append(Violation(file, "trigger-shared", f"trigger `{t}` is in the skills of both `{first}` and `{name}`, so a request that uses it could reach either", hint))
    own = _made(kinds, homes_)  # a kind's skill is named by its kind's first trigger, which the loop above compares
    skills = {validate.key(n): (n, p) for n, p in listed(root, homes_).items() if p not in own}
    for name in named:
        file = bind.display(manifest.kinds[name], root)
        for t in kinds[name].triggers:
            skill, at = skills.get(validate.key(t), (None, None))
            if skill is not None:
                out.append(Violation(file, "trigger-shared", f"trigger `{t}` of `{name}` is the name of the skill `{skill}` (`{at}`), so a request that uses it could reach either", f"drop it from `{name}`'s `triggers`, or rename the skill"))
    return out
