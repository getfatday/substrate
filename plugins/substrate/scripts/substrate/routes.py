"""The table of what the library holds, with when to pick each and what calls it (docs/plan.md, Triggers and visibility, and P9).

The table lists what the library holds. One sits at the root of the library rendered for each
harness (rendered.py), where a host's copy also carries the library's stamp. The `workflow` skill
routes by its own Playbooks section, not by this table. `substrate routes` writes the table
beside a manifest instead (`x.manifest.md` gives `x.routes.md`). Neither is edited by hand, so
`check` reports `routes-stale` or `render-stale` when the committed one is not what the library
generates, as it does for the index.

A row says when to pick it and what calls it. Nothing in it is declared by hand:

- A playbook's `when` is its title and its lead, the text before its first step. The workflow
  library's playbooks carry no frontmatter (0 of 22), so their own opening text is the trigger.
- A skill's or a principle's `when` is its description.
- `called by` is derived from links. A playbook's steps name what they call in the forms in
  STEP_LINKS, and every link field of every kind adds its resolved links too.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from . import bind, validate
from .bind import display
from .index import _row
from .model import BUILTIN, Instance, Kind, Manifest, Role, Rule, Violation

# Rules `check` reports for the whole host, beside the index's.
RULES = {"routes-stale": Rule("The committed routing table is what the library holds now.", "An old table names playbooks that moved and misses new ones.")}

# How a playbook step names what it calls, measured on the 22 playbooks of workflow library
# 0.15.51: (pattern, the kind the name must be, a prefix the name leaves out). A name that
# resolves to no instance names something outside the library, such as a harness built-in.
STEP_LINKS = (
    (re.compile(r"playbooks/([\w-]+)\.md"), "playbook", ""),  # per `playbooks/prototype.md`
    (re.compile(r"\b[Rr]un \*\*([^*\n]+)\*\*"), "playbook", ""),  # Run **Opening a PR**
    (re.compile(r"\*\*([\w-]+)\*\* principle skill\b"), "principle", "principle-"),  # the **prove-it-works** principle skill
    (re.compile(r"\*\*([\w-]+)\*\* skill\b"), "skill", ""),  # the **why** skill
    (re.compile(r"\b(principle-[\w-]*\w)"), "principle", ""),  # **principle-model-the-domain**, (principle-build-the-lever)
)
TITLE = re.compile(r"#{1,6}\s+(.+)")
# Where a lead ends: the first step, a heading, or the reply spec of a playbook with no steps.
STEP = re.compile(r"\s*(?:\d+\.|[-*+])\s|#{1,6}\s|\*\*Reply:\*\*")
# The groups of the table, in order. Procedures are never picked: a step reaches them.
GROUPS = ("Playbooks", "Skills", "Principles", "Procedures")


@dataclass(frozen=True)
class Route:
    name: str
    group: str
    when: str
    path: str  # relative to the root the manifest checks
    called_by: tuple[str, ...]


def path(manifest: Manifest) -> Path:
    """The table beside its manifest: `manifest.md` gives `routes.md`, `x.manifest.md` gives `x.routes.md`."""
    return bind.beside(manifest.path, "routes.md")


def split(prose: str) -> tuple[str, str, str]:
    """A playbook's title, its lead (the text before its first step), and its steps."""
    lines = prose.strip().splitlines()
    first = TITLE.match(lines[0]) if lines else None
    title = first.group(1).strip() if first else ""
    body = lines[1:] if first else lines
    cut = next((n for n, line in enumerate(body) if STEP.match(line)), len(body))
    return title, " ".join(" ".join(body[:cut]).split()), "\n".join(body[cut:])


def trigger(prose: str) -> str:
    """When to pick a playbook: its title, then its lead."""
    title, lead, _ = split(prose)
    if title and lead:
        return f"{title}{'' if title[-1] in '.!?' else '.'} {lead}"
    return title or lead


def group(inst: Instance, kinds: dict[str, Kind]) -> str | None:
    kind = kinds.get(inst.kind)
    if kind is None:
        return None
    if kind.is_a("playbook"):
        return "Procedures" if kind.role is Role.PROCEDURE else "Playbooks"
    if kind.is_a("principle"):
        return "Principles"
    return "Skills" if kind.is_a("skill") else None


def step_links(inst: Instance, ctx: validate.Context) -> list[Instance]:
    """What a playbook's steps name, resolved to the instances they name."""
    _, _, steps = split(inst.prose)
    out = []
    for pattern, target, prefix in STEP_LINKS:
        for m in pattern.finditer(steps):
            found = ctx.resolve(target, prefix + m.group(1))
            if found is not None and found.path != inst.path and found not in out:
                out.append(found)
    return out


def routes(kinds: dict[str, Kind], instances: Iterable[Instance], discriminator: str) -> list[Route]:
    """Every row of the table, in group order, then by name."""
    instances = list(instances)
    ctx = validate.Context.of({**BUILTIN, **kinds}, instances, discriminator)
    by_path = {i.path: i for i in instances}
    callers: dict[str, set[str]] = {}
    for inst in instances:
        if group(inst, kinds) in ("Playbooks", "Procedures"):
            for target in step_links(inst, ctx):
                callers.setdefault(target.path, set()).add(inst.id)
    for link in validate.links(instances, ctx):
        if link.source != link.target:
            callers.setdefault(link.target, set()).add(by_path[link.source].id)
    out = []
    for inst in instances:
        g = group(inst, kinds)
        if g is None:
            continue
        description = inst.frontmatter.get("description")
        when = "" if g == "Procedures" else trigger(inst.prose) if g == "Playbooks" else description if isinstance(description, str) else ""
        out.append(Route(inst.id, g, " ".join(when.split()), inst.path, tuple(sorted(callers.get(inst.path, ())))))
    return sorted(out, key=lambda r: (GROUPS.index(r.group), r.name, r.path))


def home(instances: Iterable[Instance], kinds: dict[str, Kind]) -> Instance | None:
    """The skill whose folder holds every playbook, when one does: its sections are the ones steps name."""
    instances = list(instances)
    folders = {Path(i.path).parent.parent for i in instances if group(i, kinds) in ("Playbooks", "Procedures")}
    if len(folders) != 1:
        return None
    entry = (next(iter(folders)) / "SKILL.md").as_posix()
    return next((i for i in instances if i.path == entry and group(i, kinds) == "Skills"), None)


INTRO = (
    "Generated by `substrate routes` from the manifest beside this file. Do not edit it: change the library, then run the command again.",
    "Paths are relative to the root the manifest checks.",
)


def render(kinds: dict[str, Kind], instances: Iterable[Instance], discriminator: str, intro: tuple[str, str] = INTRO, when: Callable[[str], str] = str) -> str:
    """The table text. It depends only on the kinds and instances, never on time or machine.

    `intro` is where the table comes from and what its paths are relative to. `when` rewrites
    each row's trigger, as a rendered library maps the names in it (render.py).
    """
    instances = list(instances)
    rows = [replace(r, when=when(r.when)) for r in routes(kinds, instances, discriminator)]
    owner = home(instances, kinds)
    source, paths = intro
    lines = [
        "# Routes",
        "",
        source,
        "",
        f"Each row says when to pick it and what calls it. A playbook's `when` is its title and the text before its first step, and any other row's `when` is its description. `called by` is derived from the links in each file. {paths}",
    ]
    if owner is not None:
        lines += ["", f"The playbooks live in the `{owner.id}` skill, `{owner.path}`. A step that names a section of it, such as {', '.join(owner.sections)}, means that `##` section of that file."]
    for name in GROUPS:
        picked = [r for r in rows if r.group == name]
        if not picked:
            continue
        if name == "Procedures":
            table = ["| name | path | called by |", "|---|---|---|", *(_row(r.name, r.path, ", ".join(r.called_by)) for r in picked)]
        else:
            table = ["| name | when | path | called by |", "|---|---|---|---|", *(_row(r.name, r.when, r.path, ", ".join(r.called_by)) for r in picked)]
        lines += ["", f"## {name}", "", *table]
    return "\n".join(lines) + "\n"


def violations(root: Path, manifest: Manifest, kinds: dict[str, Kind], instances: list[Instance]) -> list[Violation]:
    """`routes-stale` when the committed table differs from `render`."""
    file = path(manifest)
    if file.is_file() and file.read_text(encoding="utf-8") != render(kinds, instances, manifest.discriminator):
        return [Violation(display(file, root), "routes-stale", "the routing table is not what the library generates", "regenerate it with `substrate routes`")]
    return []
