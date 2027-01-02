"""`python3 -m scripts.substrate.list_types [--root HOST] [--manifest FILE] [--json]`

Show every kind a host defines, one row each: its title and description, where its files live, the
state of its skill, what it holds beyond fields and sections, its logic file, and whether it loads.

A skill's state is the one upgrade would give it (upgrade.plan), so list-types and upgrade never
disagree about which skills are stale:

    generated  the skill is what its kind renders now
    stale      its kind changed since, or Substrate did: upgrade writes it again
    edited     a person changed it: upgrade keeps it
    detached   the host owns it: upgrade leaves it alone
    missing    the kind lists triggers, but the host holds no skill for it: upgrade writes it
    none       the kind lists no triggers, so it has no skill

Features: C hosts children, F has a section that may move to its own file, H another kind hosts
it, L has a lifecycle. A kind is enabled when it loads, and disabled when `check` refuses its
definition or its logic file. It exits 0, and 2 when the manifest does not load.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from . import bind, kindskill, upgrade
from .model import Kind, Manifest

STATES = {
    upgrade.State.CURRENT: "generated",
    upgrade.State.STALE: "stale",
    upgrade.State.HAND_EDITED: "edited",
    upgrade.State.DETACHED: "detached",
    upgrade.State.NEW: "missing",
    upgrade.State.AHEAD: "ahead",
    upgrade.State.ORPHAN: "orphan",
    upgrade.State.REMOVED: "stale",
}


@dataclass(frozen=True)
class Row:
    name: str
    title: str
    description: str
    location: str
    skill: str
    features: str
    logic: str
    status: str


def skill_states(root: Path) -> tuple[dict[str, str], str]:
    """Each kind's skill state as upgrade's plan judges it, by kind name, and why none could be read."""
    try:
        plan = upgrade.plan(root)
    except (upgrade.UpgradeError, upgrade.MaterializeError) as e:
        return {}, str(e)
    prefix = kindskill.HOME + "/"
    return {kindskill.kind_of(v.path.removeprefix(prefix)): STATES[v.state] for v in plan.verdicts if v.path.startswith(prefix) and v.path.count("/") == 2}, ""


def _location(manifest: Manifest, kinds: dict[str, Kind], name: str) -> str:
    places = [f"`{c.path or c.glob}`" for c in manifest.collections if c.kind == name]
    places += [f"in a {other} at `{k.place(name)}`" for other, k in sorted(kinds.items()) if other != name and k.place(name)]
    return ", ".join(places) or "no collection yet"


def _logic(kind: Kind | None) -> str:
    if kind is None or kind.logic.empty:
        return "no"
    logic = kind.logic
    counts = [(len(logic.operations), "op"), (len(logic.hooks), "hook"), (len(logic.subscriptions), "sub")]
    return "yes (" + ", ".join(f"{n} {word}{'s' if n != 1 else ''}" for n, word in counts) + ")"


def rows(root: Path, manifest_path: Path) -> tuple[list[Row], str]:
    """One row per kind the manifest registers, and why the skill states could not be read, if so.
    Raises ValueError when the manifest does not load."""
    root = root.resolve()
    manifest, found = bind.load_manifest(manifest_path.resolve(), root)
    if manifest is None:
        raise ValueError("; ".join(f"{v.file}: {v.message}" for v in found))
    kinds, _, _ = bind.load_kinds(manifest, root)
    states, why = skill_states(root)
    out = []
    for name in manifest.kinds:
        kind = kinds.get(name)
        hosted = any(other != name and k.place(name) for other, k in kinds.items())
        features = "".join(flag for flag, on in (("C", kind and kind.children), ("F", kind and kind.facets), ("H", hosted), ("L", kind and kind.lifecycle)) if on)
        if kind is None:
            skill = "?"
        elif not kind.triggers:
            skill = "none"
        else:
            skill = states.get(name, "?" if why else "missing")
        out.append(Row(name, kind.title if kind else name, kind.description if kind else "", _location(manifest, kinds, name), skill, features or "-", _logic(kind), "enabled" if kind else "disabled"))
    return out, why


def render(found: list[Row]) -> list[str]:
    head = ("Kind", "Description", "Location", "Skill", "Features", "Custom logic", "Status")
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += [f"| {r.title} (`{r.name}`) | {r.description.replace('|', '/')} | {r.location} | {r.skill} | {r.features} | {r.logic} | {r.status} |" for r in found]
    generated = sum(r.skill == "generated" for r in found)
    stale = sum(r.skill == "stale" for r in found)
    lines += ["", f"{len(found)} kind{'s' if len(found) != 1 else ''}, {generated} with a generated skill, {stale} stale."]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="list-types", description="Show every kind this repository defines.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--json", action="store_true", help="print the rows as JSON")
    args = parser.parse_args(argv)
    manifest = args.manifest or args.root / ".substrate" / "manifest.md"
    if not manifest.is_file():
        print(f"list-types: no manifest at {manifest}; Substrate is not set up in this repository.", file=sys.stderr)
        return 2
    try:
        found, why = rows(args.root, manifest)
    except ValueError as e:
        print(f"list-types: the manifest does not load: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([asdict(r) for r in found], indent=2))
    else:
        print("\n".join(render(found)))
    if why:
        print(f"note: no skill state could be read, since upgrade cannot plan here: {why}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
