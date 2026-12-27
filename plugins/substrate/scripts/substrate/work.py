"""`python3 -m scripts.substrate.work check|report FILE`

The map skill's two steps for a work model (library/kinds/work-model.md): the work that happens in a
repository, a folder or a prompt.

    check    print each row whose quote is not in its source, and each name the file does not define
    report   work out from the tables who hands work to whom, the document types that are missing,
             the dead ends and the actors with no step. A file that fails `check` gets no report

`check` needs no manifest, so it works on a folder that has no Substrate. It exits 1 when it prints
anything, and 2 when it cannot run, as `substrate check` does.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import bind, parse, validate
from .model import Instance, Manifest, Violation

KIND = "work-model"
KINDS = Path(__file__).resolve().parents[2] / "library" / "kinds"


def read(file: Path) -> tuple[Instance | None, list[Violation]]:
    """The model in `file`, and each way it breaks its kind."""
    file, manifest = file.resolve(), Manifest(KINDS, "type", (), (), {KIND: KINDS / f"{KIND}.md"})
    kinds, _, _ = bind.load_kinds(manifest, file.parent)
    model, found = bind.read(file, file.parent, kinds[KIND])
    if model and model.frontmatter.get("type") != KIND:
        found.append(Violation(model.path, "kind-mismatch", f"the frontmatter does not say `type: {KIND}`, so `substrate check` would skip this file", f"add `type: {KIND}`"))
    ctx = validate.Context.of(kinds, [model] if model else [], manifest.discriminator)
    return model, found + (validate.validate([model], ctx) if model else [])


def kinds_of(model: Instance) -> set[str]:
    """The kinds of the repository the model describes: those its nearest manifest registers, whatever Substrate wrote it."""
    source = (model.file.parent / str(model.fields.get("source", "."))).resolve()
    for folder in (source, *source.parents):
        path = folder / ".substrate" / "manifest.md"
        if path.is_file():
            return {row.get("name", "") for row in parse.read_document(path).table("Kinds") or ()}
    return set()


def report(model: Instance, kinds: set[str]) -> str:
    """What the tables say when read together. `kinds` are the repository's own."""
    steps = {row["#"]: row for row in model.fields["steps"]}
    starts = {n: validate.listed(row["starts"]) for n, row in steps.items()}
    reads = [(n, *needed) for n, row in steps.items() for needed in validate.documents(row["reads"])]
    # A document named without a state is meant in every state.
    picked_up = {n for n, row in steps.items() for d, state in validate.documents(row["moves"])
                 if any(m != n and d == needed and (state == at or not state or not at) for m, needed, at in reads)}

    handed: dict[tuple[str, str], list[str]] = {}
    for n, row in steps.items():
        for actor in dict.fromkeys(steps[m]["actor"] for m in starts[n]):
            if actor != row["actor"]:
                to = ", ".join(m for m in starts[n] if steps[m]["actor"] == actor)
                handed.setdefault((row["actor"], actor), []).append(f"{row['result']} ({n} starts {to})")
    handoffs = [f"{giver} -> {taker}: " + "; ".join(what) for (giver, taker), what in handed.items()]
    untyped = [d for d in model.fields.get("documents") or () if d["type"] not in kinds]
    missing = [f"{d['document']} ({d['states']}): " + ("no type" if d["type"] in ("", "none") else f"`{d['type']}` is no kind of this repository")
               for d in untyped if d["states"]]
    stateless = [d["document"] for d in untyped if not d["states"]]
    dead = [f"step {n}, {row['actor']}: {row['result']}" for n, row in steps.items() if not starts[n] and n not in picked_up]
    idle = [a["actor"] for a in model.fields["actors"] if a["actor"] not in {row["actor"] for row in steps.values()}]
    return "\n".join(line for title, found in (
        ("Hand-offs: what one actor finishes that starts another actor's step", handoffs),
        ("Missing document types: a document with states that no kind of this repository covers", missing),
        ("Documents with neither a type nor states", stateless),
        ("Dead ends: a result that no other step reads or starts from", dead),
        ("Actors with no step", idle),
    ) for line in (f"{title} ({len(found)})", *(f"- {f}" for f in found), "")).rstrip("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="map", description="Check a work model, or report what its tables say together.")
    parser.add_argument("command", choices=("check", "report"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if not args.file.is_file():
        print(f"map: {args.file} is not a file", file=sys.stderr)
        return 2
    model, found = read(args.file)
    for v in found:
        print(f"{v.file}: {v.rule_id}: {v.message}. Fix: {v.fix_hint}.")
    if found or model is None:
        return 1
    if args.command == "report":
        print(report(model, kinds_of(model)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
