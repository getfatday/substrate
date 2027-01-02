"""`substrate hear [NAME]`: ask other systems about the things this repository links to, and write down what each said.

    hear             every adapter the manifest names that has `links`, once each, about all that is linked to
    hear github      one of them

What a system said goes into `.substrate/heard/`, which git ignores (heard.py). `check`, `parts` and `plan` read it there
and ask nobody. So this runs when a person or a job runs it, and nothing here runs by itself.

It prints each thing whose state is another one than last time, and what that sets off, in the words of `changed`: the steps
that may start now, those that wait for what will not be done, and the files that link to what is gone. It is told once. It
is written down only after it was printed, so a run that is cut short tells it again.

An adapter starts only when `check` has nothing against it: a run with real keys is no place to try a program. It exits 1
when a thing got no answer, and 2 when it cannot run.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

from . import steps, systems
from .adapter import Answer, Item, Said
from .bind import beside, display
from .changed import Change, Next, told
from .heard import Heard, Outside, Told, now, row
from .program import Program
from .try_adapter import unnamed
from .validate import key


def main(argv: list[str]) -> int:
    from . import cli  # cli runs this module, so it is read only here

    parser = argparse.ArgumentParser(prog="substrate hear", description="Ask the systems the manifest names about the things the files here link to, write down what each said, and say what that sets off.")
    parser.add_argument("name", nargs="?", help="one adapter, by its name or its file (default: each that has `links`)")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = (args.manifest or root / ".substrate" / "manifest.md").resolve()
    report = cli.check(root, manifest) if manifest.is_file() else None
    if report is None or report.manifest is None:
        print(f"substrate hear: no manifest at {manifest} that loads", file=sys.stderr)
        return 2
    before: Heard = report.heard
    chosen = [s for s in before.systems if args.name in (None, s.path) or key(s.name) == key(args.name)]
    if args.name and not chosen:
        known = next((s for s in systems.typed(report.kinds, report.instances) if systems.named(report.manifest, s) and key(s.name) == key(args.name)), None)
        print("substrate hear: " + (f"{known.path} has no `links`, so no link is its own" if known else unnamed(root, manifest, report, args.name)), file=sys.stderr)
        return 2
    if not chosen:
        print("No adapter the manifest names holds links, so nothing was asked." + _spare(before, report))
        return 0
    linked: dict[str, dict[str, Outside]] = {}
    for _, it in before.linked(report.instances):
        linked.setdefault(it.system.name, {}).setdefault(it.id, it)
    record = display(beside(manifest, "tested.json"), root)
    said: dict[str, Mapping[str, Told]] = {}
    silent = False
    for s in chosen:
        about = linked.get(s.name, {})
        folder = s.path.removesuffix(".md") + "/"
        if faults := [v for v in report.violations if v.file in (s.path, record) or v.file.startswith(folder)]:
            print("\n".join([f"{s.name}: not asked, since there is something to mend first.", *(f"  {v.file}: {v.message}. Fix: {v.fix_hint}." for v in faults)]))
            silent = True
            continue
        answers, when = Program(s).get(*about), now()
        said[s.name] = {i: it.told.then(answers[i], when) for i, it in about.items()}
        silent = _answered(s.name, about, answers, said[s.name]) or silent
    after = before.having(said)
    found = list(_changes(linked, said))
    print("\n".join(told(found, _next(report, before, after, found))) if found else "Nothing changed.", flush=True)
    for s in chosen:
        if s.name in said:
            after.save(s)
    return 1 if silent else 0


def _spare(heard: Heard, report) -> str:
    """Which adapter beside the manifest would have links that are here, if the manifest named it."""
    others = Heard(report.manifest.path, heard.others())
    count: dict[str, set[str]] = {}
    for _, it in others.linked(report.instances):
        count.setdefault(it.system.name, set()).add(it.id)
    return "".join(f" {s.path} holds {len(count[s.name])} that {'is' if len(count[s.name]) == 1 else 'are'} here: add the row `{row(s)}` at the top of `## Collections`." for s in others.systems if s.name in count)


def _answered(name: str, about: Mapping[str, Outside], answers: Mapping[str, Answer[Item]], said: Mapping[str, Told]) -> bool:
    """Print how much one system told, and each reason it gave for what it did not. Returns whether it left anything out."""
    if not about:
        print(f"{name}: nothing here links to it.")
        return False
    lacks: dict[str, list[str]] = {}
    for i, answer in answers.items():
        if answer.said is not Said.NOT_THERE and not answer.found:
            lacks.setdefault(said[i].why, []).append(about[i].link)
    print(f"{name}: asked about {len(about)} thing{'s' * (len(about) != 1)}, and told of {len(about) - sum(map(len, lacks.values()))}.")
    for why, links in lacks.items():
        more = f" and {len(links) - 1} more" * (len(links) > 1)
        print(f"  No answer about {links[0]}{more}: {why.rstrip('. ')}.")
    return bool(lacks)


def _changes(linked: Mapping[str, Mapping[str, Outside]], said: Mapping[str, Mapping[str, Told]]) -> Iterator[Change]:
    """Each thing that is in another state than it was last heard to be in."""
    def state(t: Told) -> str:
        return "gone" if t.gone else t.state or "there" if t.at else "not checked"

    for name, things in said.items():
        for i, t in things.items():
            it = linked[name][i]
            if (was := state(it.told)) != (is_ := state(t)):
                yield Change(it.link, t.type or it.told.type or "link", f"{was} -> {is_}")


def _next(report, before: Heard, after: Heard, found: list[Change]) -> Iterator[Next]:
    """What each change sets off: in the plans that run, and in the files that link to what is gone."""
    links = [c.path for c in found]
    waited = set()
    for i in report.instances:
        kind = report.kinds.get(i.kind)
        if not kind or steps.RULE not in kind.rules or i.fields.get("status") not in steps.RUNS:
            continue
        plan = steps.read(i.prose)
        was, is_ = steps.order(plan, before.look), steps.order(plan, after.look)
        for s in plan:
            mine = [it for link in s.links if (it := after.find(link)).link in links]
            if is_[s.id][0] == "ready" != was[s.id][0] and mine:
                yield Next(mine[-1].link, f"PR {s.id} of `{i.path}` may start", f"run `python3 .substrate/substrate plan next {i.path}`")
            for it in mine if is_[s.id][0] == "waiting" else ():
                if it.means in ("given up", "gone"):
                    waited.add((i.path, it.link))
                    yield Next(it.link, f"PR {s.id} of `{i.path}` waits for it, and it {'will not be done' if it.means == 'given up' else 'is not there'}", "change its `Depends on:` line, or drop the PR")
    for path, it in after.linked(report.instances):
        if it.told.gone and it.link in links and (path, it.link) not in waited:
            yield Next(it.link, f"`{path}` still names it", "change that link", True)
