"""The commands of `substrate`: what each takes, prints and exits with.

`python3 -m scripts.substrate.cli check [paths] [--root DIR] [--manifest FILE] [--base REV] [--staged] [--json]`
`python3 -m scripts.substrate.cli check --as KIND PATH... [--root DIR] [--manifest FILE] [--json]`
`python3 -m scripts.substrate.cli index [--root DIR] [--manifest FILE]`
`python3 -m scripts.substrate.cli routes [--root DIR] [--manifest FILE]`
`python3 -m scripts.substrate.cli render [--root DIR] [--manifest FILE]`
`python3 -m scripts.substrate.cli guard`      (a Claude Code PreToolUse hook: guard.py)
`python3 -m scripts.substrate.cli commit-check [--root DIR]`                             (githooks.py)
`python3 -m scripts.substrate.cli bring-in --kind KIND [PATH...] | bring-in --apply DRAFT` (bring_in.py)
`python3 -m scripts.substrate.cli supersession scan|fix --portfolio ROOT [--type KIND]`   (supersession.py)
`python3 -m scripts.substrate.cli contradiction --portfolio ROOT [...]`                   (contradiction.py)
`python3 -m scripts.substrate.cli plan next|claim|land|release|done FILE [...]`           (steps.py)
`python3 -m scripts.substrate.cli parts [PATH...] [--words | --tested WHERE | --same WHY]`  (parts.py)
`python3 -m scripts.substrate.cli try [NAME] [--live]`                                   (try_adapter.py)
`python3 -m scripts.substrate.cli hear [NAME] [--event FILE [--live]] [--json]`          (hear.py)
`python3 -m scripts.substrate.cli agent [ID] | start [FILE] | send ID [FILE] | stop ID`   (agent.py)
`python3 -m scripts.substrate.cli inherit --marker FILE --portfolio ROOT [...]`           (inherit.py)

`check` prints one line per violation (file, rule id, message, fix hint), then one per note, a
correct state worth saying such as a new kind with no file yet. It exits 1 when there is any
violation, 0 when there is none, and 2 when it cannot run. A thing that is behind what it is made
from, written from or tested with gets a note, or fails where a rule refuses it (behind.py). A status change is measured
from the files at REV (default HEAD, skipped when the root has no git history). Against HEAD it is one move of the type's life
cycle, since a commit is one, and against any other REV a chain of moves. `--staged` checks
the files as the index holds them, which is what the pre-commit hook runs, and ends a failing run
with a line on stderr that counts the failing files the commit changes and those it does not.
`--as KIND` checks each PATH against that kind alone, inside the root or outside it, whatever binds
it, and reports nothing else (D92). It exits 2 on a kind the host does not register or a path that
is not a file. Where the host registers its own kind under a name the library ships, it prints a
note per file, checks nothing and exits 0, since the file follows the library's template, not the
host's kind (D91). `index` writes the disclosure
index beside the manifest, and again each type's skill that is behind its type, and exits 0, or 2 when the manifest does not load. `routes` writes the
routing table beside the manifest the same way. `render` writes the library as each of the
manifest's target adapters reads it, a folder per target beside the manifest (rendered.py).
`supersession` and `contradiction` are the lint skill's scanners, which its bundle's scripts run.
`inherit` prints the fields a new file takes from its parent, for a kind's `After: create` hook.
`plan` says which steps of a plan can start now, and records who holds each and where it landed.
`parts` shows how the types, skills, playbooks and files fit together, and which texts to try again.
`parts --words` says what each part is, in nine words (dictionary.py).
`try` starts an adapter's programs on their saved answers, and writes the run down. `check`
refuses an adapter with no passing run of its present text, and starts none of its programs (systems.py).
`hear` starts them on the systems themselves, about the things the files link to and those of each type a row binds to a
system, and writes down what each said. No other command asks: `check`, `parts`, `changed` and `plan` read that (heard.py).
`agent` starts an agent, sends it a prompt, stops it and says how it is, in whichever harness the manifest names. Only a
person or an agent types it. Nothing of Substrate's runs it.
`commit-check` makes git run `check --staged` before each commit in this clone, unless the clone has hooks of its own.
`guard` reads its folder from CLAUDE_PROJECT_DIR, as Claude Code sets it for a hook, else the current
folder.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from . import behind, bind, bring_in, changed, children, contradiction, enrich, git, githooks, guard, harness, heard, index, inherit, kindskill, parts, provenance, rendered, routes, steps, supersession, systems, validate
from .git import Git, GitError
from .model import ANY_KIND, BUILTIN, LIBRARY_KINDS, TESTED, WORKFLOW_KINDS, Behind, Instance, Kind, Link, Manifest, Note, Violation

# Each command and what it does, as `--help` and the dictionary (dictionary.py) print it.
COMMANDS = {
    "check": "report every violation, one per line",
    "index": "write the disclosure index beside the manifest, and again each type's skill that is behind",
    "routes": "write the routing table beside the manifest",
    "render": "write the library as each target adapter reads it, a folder per target beside the manifest",
    "guard": "the PreToolUse hook: refuse an edit that breaks its file's kind, and an agent started without the operator's rules (reads the hook's JSON on stdin)",
    "commit-check": "run the check before each commit in this clone, unless it has git hooks of its own",
    "supersession": "scan or fix the supersedes and superseded-by links",
    "contradiction": "group the files that may contradict each other, as JSON",
    "inherit": "print the fields a new file takes from the parent a spawn marker names",
    "enrich": "propose values for a kind's link fields, and apply the confirmed ones",
    "bring-in": "make files written without Substrate files of a kind, with their content kept",
    "plan": "say which steps of a plan can start, record who holds each and where it landed, and give the goal its proof once all have",
    "parts": "show how the types, their skills, playbooks and files fit together, what each part is, and which texts to try again",
    "try": "hold an adapter to what every adapter must do, on its saved answers, and write down that it did",
    "hear": "ask the systems the manifest names what is there, or take an event, and say what changed and what that sets off",
    "agent": "start an agent, send it a prompt, stop it, and say how each one is, in whichever harness the manifest names",
    "changed": "show what differs from a commit, and what each difference sets off",
}


@dataclass(frozen=True)
class Report:
    violations: tuple[Violation, ...]
    instances: tuple[Instance, ...]
    links: tuple[Link, ...]
    manifest: Manifest | None = None
    kinds: dict[str, Kind] = field(default_factory=dict)
    notes: tuple[Note, ...] = ()
    heard: heard.Heard | None = None  # what other systems last said, which is read only when somebody looks
    outside: tuple[Instance, ...] = ()  # the things in other systems that are of a type here
    unfit: dict[str, tuple[Violation, ...]] = field(default_factory=dict)  # by the path of such a thing, how it breaks its type. No file here is at fault, so it fails nothing
    behind: tuple[Behind, ...] = ()  # each thing here whose link has another end that changed since (behind.py)

    @property
    def things(self) -> tuple[Instance, ...]:
        """Every thing of a type, wherever it is."""
        return (*self.instances, *self.outside)

    def lines(self) -> list[str]:
        """What `check` prints: a line per violation, then a line per note."""
        return [f"{v.file}: {v.rule_id}: {v.message}. Fix: {v.fix_hint}." for v in self.violations] + [f"{n.file}: note: {n.message}." for n in self.notes]


class NoPath(Exception):
    """A path given to `check` does not exist, so nothing under it was checked."""


def check(root: Path, manifest_path: Path, paths: tuple[Path, ...] = (), base: str | None = None, told: heard.Heard | None = None) -> Report:
    """Check every instance under the root, and report the ones under `paths` (all when empty).

    Definition violations (manifest, kinds, collections) and host violations (index, budget)
    are always reported, and so are notes. Status changes, and whether a kind with an empty
    collection is new, are measured from git revision `base`, or from HEAD when git has one.
    Raises NoPath when one of `paths` does not exist, and GitError when git cannot read a `base`
    given here. `told`, when given, is what other systems said, in place of what was written down.
    """
    root = root.resolve()
    missing = next((p for p in paths if not p.exists()), None)
    if missing:
        raise NoPath(bind.display(missing.resolve(), root))
    then = Git(root, base or "HEAD")
    if base:  # read here, since the rules below read it only when a file or a collection needs it
        then.commit()
    manifest, found = bind.load_manifest(manifest_path.resolve(), root)
    if manifest is None:
        return Report(tuple(sorted(found)), (), ())
    kinds, definitions, found = bind.load_kinds(manifest, root)
    links: list[Note] = []
    instances, scanned, empty = bind.scan(root, manifest, kinds, {manifest.path, index.path(manifest), routes.path(manifest)} | set(manifest.kinds.values()), links)
    targets, unread = bind.load_targets(manifest, root, kinds, instances)
    hosted = children.globs(manifest, kinds)
    unmatched, notes = bind.unmatched(root, manifest, [c for c in empty if (c.glob, c.kind) not in hosted], instances, base, kinds)  # a host may have no child yet
    named, unfound = validate.references(root, definitions)
    notes = [*notes, *warnings(root, manifest, kinds), *unfound]
    before = then.get(*(i.path for i in instances if kinds.get(i.kind) and kinds[i.kind].lifecycle))
    told = told or heard.of(root, manifest, kinds)
    outside = told.instances()
    ctx = validate.Context.of({**BUILTIN, **kinds}, definitions + instances + targets + outside, manifest.discriminator, before, then.rev, [t.path for t in targets], told.meant, one=not (base or git.joining(root)), look=told.look)
    wanted = [p.resolve() for p in paths] or [root]

    def under(file: str) -> bool:
        return any((root / file).is_relative_to(p) for p in wanted)

    late, waiting = behind.written(root, bind.display(manifest.path, root), instances, ctx)
    notes += [n for n in waiting if under(n.file) or n.file == bind.display(manifest.path, root)]
    notes += [n for n in links if under(n.file)]
    picked = [i for i in instances if under(i.path)]
    reported = [v for v in scanned if v.rule_id == "collection-unmatched" or under(v.file)]
    violations = found + unread + reported + unmatched + named + validate.validate(picked + targets, ctx) + index.violations(root, manifest, kinds, instances) + kindskill.violations(root, manifest, kinds) + kindskill.untyped(root, manifest, kinds, instances)
    late += behind.made(root, manifest, kinds, instances)
    reached, record = systems.typed(kinds, instances), bind.display(bind.beside(manifest.path, "tested.json"), root)
    try:
        book = parts.Book.beside(manifest.path)
    except ValueError as e:  # two branches each wrote a run, and the merge left both
        wrong, mend = f"it does not read as JSON: {e}", "keep each line that a merge marked, and take its marks out"
        if reached:
            violations.append(Violation(record, "adapter-untried", wrong, mend))
        else:
            notes.append(Note(record, f"{wrong}. {mend.capitalize()}"))
    else:
        never, old = systems.untried(root, manifest, reached, book.adapters, {v.file for v in violations}) if reached else ([], [])
        violations += never
        late += [*old, *behind.tested(root, manifest, kinds, instances, book)]
    refused, told_of = behind.reported(b for b in late if b.how != TESTED and (b.rule or under(b.path)))
    violations += refused
    notes += told_of
    violations += [v for v in told.violations(instances) if under(v.file)] + list(told.wrong(bind.display(manifest.path, root)))
    unfit: dict[str, tuple[Violation, ...]] = {}
    for v in validate.validate(outside, ctx):
        unfit[v.file] = (*unfit.get(v.file, ()), v)
    notes += told.unfit(bind.display(manifest.path, root), outside, unfit)
    notes += told.unasked(bind.display(manifest.path, root), picked)
    return Report(tuple(sorted(violations)), tuple(instances), tuple(validate.links([*instances, *outside], ctx)), manifest, kinds, tuple(sorted(notes)), told, tuple(outside), unfit, tuple(late))


class NotChecked(Exception):
    """`check --as` cannot run: its kind is not one the host has loaded."""


def check_as(root: Path, manifest_path: Path, name: str, paths: tuple[Path, ...]) -> Report:
    """Check each file in `paths` against kind `name`, wherever it sits and whatever binds it.

    Its links resolve against the host's instances, as `check` resolves them. A status is compared
    with the file at HEAD, and one outside the root, or with no git, has nothing to compare. Where the host registers its
    own kind under a name the library ships, the report holds only a clash note per file (D91).
    Raises NotChecked when the host registers no kind `name`, or registers one that does not load.
    """
    root = root.resolve()
    manifest, found = bind.load_manifest(manifest_path.resolve(), root)
    if manifest is None:
        return Report(tuple(sorted(found)), (), ())
    kinds, definitions, found = bind.load_kinds(manifest, root)
    kind = {**BUILTIN, **kinds}.get(name)
    if kind is None:
        why = "does not load; run `check` to see why" if name in manifest.kinds else "is not a kind this host registers"
        raise NotChecked(f"`{name}` {why}")
    files = [p.resolve() for p in paths]
    clash = _clash(root, manifest, name)
    if clash:
        return Report((), (), (), manifest, kinds, tuple(Note(bind.display(f, root), clash) for f in files))
    instances, _, _ = bind.scan(root, manifest, kinds, {manifest.path, index.path(manifest), routes.path(manifest)} | set(manifest.kinds.values()))
    targets, _ = bind.load_targets(manifest, root, kinds, instances)
    checked, violations = [], []
    for file in files:
        inst, read = bind.read(file, root, kind)
        violations += read
        checked += [inst] if inst else []
    others = [i for i in instances if i.file.resolve() not in files]
    before = Git(root).get(*(i.path for i in checked if kind.lifecycle and i.file.resolve().is_relative_to(root)))
    told = heard.of(root, manifest, kinds)
    ctx = validate.Context.of({**BUILTIN, **kinds}, definitions + others + targets + checked + told.instances(), manifest.discriminator, before, targets=[t.path for t in targets], elsewhere=told.meant, one=not git.joining(root), look=told.look)
    return Report(tuple(sorted(violations + validate.validate(checked, ctx))), tuple(checked), (), manifest, kinds)


def _clash(root: Path, manifest: Manifest, name: str) -> str | None:
    """The note for a host that registers its own kind under a name the library ships (D91).
    The library's copy is the file materialize stamped beside the manifest, in kinds/. A workflow
    kind's copy is not written where the host keeps its own (materialize), so for one of those the
    marker is the library itself: the host holds it, and its kind of that name is not the library's."""
    library = (manifest.path.parent / "kinds" / f"{name}.md").resolve()
    own = manifest.kinds.get(name)
    if own is None or own == library and _shipped(library, name):
        return None
    if own != library and _shipped(library, name):
        return f"`{name}` is this host's own kind, {bind.display(own, root)}, not the library's {bind.display(library, root)}, so this file is not checked"
    if name in WORKFLOW_KINDS and validate.libraries(root) and not _shipped(own, name) and own != (root / "library" / "kinds" / f"{name}.md").resolve():
        return f"`{name}` is this host's own kind, {bind.display(own, root)}, not the one the library ships, so this file is not checked"
    return None


def _shipped(path: Path, name: str) -> bool:
    """Whether the file is the library's kind `name` as a host holds it: stamped from library/kinds/."""
    stamp = provenance.peek(path)
    return stamp is not None and stamp.source == f"library/kinds/{name}.md"


def warnings(root: Path, manifest: Manifest, kinds: dict[str, Kind]) -> list[Note]:
    """What a kind says that loads but does nothing yet: a link or a child that names a kind the
    host does not define (D5: it may be defined later), a heading of its logic file that
    declares nothing, and an empty Enrichment table (D27: enrich scans with its defaults)."""
    out = []
    for name, kind in kinds.items():
        file = bind.display(manifest.kinds[name], root)
        for f in kind.links:
            if f.target not in manifest.kinds and f.target not in BUILTIN and f.target != ANY_KIND:
                out.append(Note(file, f"`{f.name}` links to `{f.target}`, which is not a kind of this host yet, so no value resolves until it is defined"))
        for c in kind.children:
            if c.kind not in manifest.kinds:
                out.append(Note(file, f"child `{c.name}` names `{c.kind}`, which is not a kind of this host yet"))
        logic = bind.display(bind.logic_file(manifest.kinds[name]), root)
        for heading in kind.logic.ignored:
            out.append(Note(logic, f"`## {heading}` is not a heading the logic file reads, so it is ignored"))
        if kind.logic.enrichment == {}:
            out.append(Note(logic, enrich.EMPTY))
        for o in kind.overrides if name not in LIBRARY_KINDS else ():  # Substrate's own say why in their files
            out.append(Note(file, f"`{name}` overrides `{o.inherited}` of `{kind.extends}`, which it extends: {o.why}"))
    return out


def project() -> Path:
    """The folder a hook works in: the project Claude Code names, else the current folder."""
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def ended(run: Callable[[], int]) -> int:
    """What a command exits with. A reader that stops early, such as `head`, ends it without a trace, and with 1 when it had more to do."""
    code = 1
    try:
        code = run()
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # else python tries to write the rest again as it exits
    return code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["guard"]:  # before argparse: its exit 2 on a stray argument would read as a refusal
        return guard.main(project(), sys.stdin, sys.stdout, sys.stderr)
    if argv[:1] == ["commit-check"]:
        return githooks.main(argv[1:])
    if argv[:1] == ["supersession"]:
        return supersession.main(argv[1:])
    if argv[:1] == ["contradiction"]:
        return contradiction.main(argv[1:])
    if argv[:1] == ["inherit"]:  # its own flags and exit codes, as a kind's hook runs it
        return inherit.main(argv[1:])
    if argv[:1] == ["plan"]:  # its own flags and exit codes, as the playbooks that run a plan use it
        return steps.main(argv[1:])
    if argv[:1] == ["enrich"]:  # its own flags, as the enrich skill runs it
        return enrich.main(argv[1:])
    if argv[:1] == ["bring-in"]:  # its own flags, as the bring-in skill runs it
        return bring_in.main(argv[1:])
    if argv[:1] == ["parts"]:
        return parts.main(argv[1:])
    if argv[:1] == ["changed"]:
        return changed.main(argv[1:])
    if argv[:1] == ["try"]:
        from . import try_adapter  # read only here, so that no other command holds what starts an adapter's program

        return try_adapter.main(argv[1:])
    if argv[:1] == ["hear"]:
        from . import hear  # the same

        return hear.main(argv[1:])
    if argv[:1] == ["agent"]:
        from . import agent  # the same

        return agent.main(argv[1:])
    parser = argparse.ArgumentParser(prog="substrate", description="Check a repository's files against their kinds.")
    sub = parser.add_subparsers(dest="command", required=True)
    host = argparse.ArgumentParser(add_help=False)
    host.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    host.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    run = sub.add_parser("check", parents=[host], help=COMMANDS["check"])
    run.add_argument("paths", nargs="*", type=Path, help="report only files under these paths (default: the whole root)")
    run.add_argument("--json", action="store_true", help="print the violations as JSON")
    run.add_argument("--base", help="the git revision status changes are measured from (default: HEAD)")
    run.add_argument("--staged", action="store_true", help="check the files as the index holds them, as a commit will record them")
    run.add_argument("--as", dest="kind", metavar="KIND", help="check each path against this kind, inside the root or outside it, and nothing else")
    for name, does in COMMANDS.items():
        if name in ("index", "routes", "render"):
            sub.add_parser(name, parents=[host], help=does)
        elif name != "check":  # each reads its own flags, above
            sub.add_parser(name, help=does + (f" ({name} --help)" if name != "guard" else ""))
    args = parser.parse_args(argv)

    manifest = args.manifest or args.root / ".substrate" / "manifest.md"
    if not manifest.is_file():
        print(f"substrate: no manifest at {manifest}", file=sys.stderr)
        return 2
    if args.command == "index":
        return write_index(args.root, manifest)
    if args.command == "routes":
        return write_routes(args.root, manifest)
    if args.command == "render":
        return write_render(args.root, manifest)
    if args.kind is not None:
        return run_as(args, manifest)
    outside = [p for p in args.paths if not p.resolve().is_relative_to(args.root.resolve())]
    if outside:
        print(f"substrate: {outside[0]} is outside the root {args.root}", file=sys.stderr)
        return 2
    try:
        report = staged(args, manifest) if args.staged else check(args.root, manifest, tuple(args.paths), args.base)
        if report and args.base and not args.staged:
            report = _linked(args.root, manifest, report, args)
    except NoPath as e:
        print(f"substrate: {e} does not exist{' in the index' if args.staged else ''}", file=sys.stderr)
        return 2
    except GitError as e:
        print(f"substrate: {f'cannot read --base {args.base}' if args.base else '--staged needs a git work tree'}: {e}", file=sys.stderr)
        return 2
    except Exception:  # exit 1 means violations, which a pre-commit hook refuses
        print(f"substrate: check failed to run:\n{traceback.format_exc()}", file=sys.stderr)
        return 2
    if report is None:
        print(f"substrate: the index holds no manifest at {bind.display(manifest, args.root.resolve())}", file=sys.stderr)
        return 2
    return emit(args, report)


def run_as(args: argparse.Namespace, manifest: Path) -> int:
    if args.staged or args.base:
        print("substrate: --as checks files as they are on disk, so it takes no --staged or --base", file=sys.stderr)
        return 2
    if not args.paths:
        print("substrate: --as needs a path to check", file=sys.stderr)
        return 2
    missing = [p for p in args.paths if not p.is_file()]
    if missing:
        print(f"substrate: {missing[0]} is not a file", file=sys.stderr)
        return 2
    try:
        report = check_as(args.root, manifest, args.kind, tuple(args.paths))
    except NotChecked as e:
        print(f"substrate: {e}", file=sys.stderr)
        return 2
    except Exception:  # exit 1 means violations
        print(f"substrate: check failed to run:\n{traceback.format_exc()}", file=sys.stderr)
        return 2
    return emit(args, report)


def emit(args: argparse.Namespace, report: Report) -> int:
    """Print the report as `check` prints it, and return its exit code."""
    if args.json:
        print(json.dumps({"violations": [asdict(v) for v in report.violations], "notes": [asdict(n) for n in report.notes], "instances": len(report.instances)}, indent=2))
        if args.staged:
            return 1 if {v.file for v in report.violations} & githooks.changed(args.root) else 0
        return 1 if report.violations else 0
    if not args.staged:
        for line in report.lines():
            print(line)
        return 1 if report.violations else 0
    # A commit is refused for a file it changes, as the document plugin's hook refused only a staged
    # document (D140), and it lists only those files: the rest are a count, so a host that starts with
    # thousands of failing files can still commit good ones and read what the hook says.
    staged = githooks.changed(args.root)
    mine = Report(tuple(v for v in report.violations if v.file in staged), report.instances, report.links,
                  notes=tuple(n for n in report.notes if n.file in staged))
    for line in mine.lines():
        print(line)
    if report.violations:
        sys.stdout.flush()  # a hook's two streams share git's stderr: keep the count after the lines
        print(tally({v.file for v in report.violations}, staged), file=sys.stderr)
    return 1 if mine.violations else 0


def tally(failing: set[str], changed: set[str]) -> str:
    """The line that ends a failing `--staged` run: how many failing files this commit changes, and how many it does not."""
    def fail(n: int, which: str = "") -> str:
        return f"{n} file{which} fails" if n == 1 else f"{n} files{which} fail"

    mine, rest = len(failing & changed), len(failing - changed)
    if not rest:
        return f"substrate: {fail(mine, ' this commit changes')} the check."
    if not mine:
        return f"substrate: {fail(rest)} the check, and this commit changes none of them."
    return f"substrate: {fail(mine, ' this commit changes')} the check, and {rest} file{'' if rest == 1 else 's'} it does not change."


def _linked(root: Path, manifest: Path, report: Report, args: argparse.Namespace) -> Report:
    """The report with what the change at hand sets off: each link it left leading nowhere, in whatever form a text names
    a thing, and a note with each next step. A gap that was there before is left out, so it never stops another change."""
    if report.manifest is None or args.paths:
        return report
    known = {(v.file, v.rule_id) for v in report.violations}
    lost, next_ = changed.at_hand(root.resolve(), manifest.resolve(), report, args.base or "HEAD")
    new = [v for v in lost if (v.file, v.rule_id) not in known]
    return replace(report, violations=tuple(sorted({*report.violations, *new})), notes=(*report.notes, *next_))


def staged(args: argparse.Namespace, manifest: Path) -> Report | None:
    """check() over the files the index holds, paths and manifest mapped into that copy. None when it holds no manifest."""
    root = args.root.resolve()
    with githooks.staged(root) as tree:
        inside = githooks.copied(manifest, root, tree)
        if not inside.is_file():
            return None
        heard.carry(manifest, inside)
        return _linked(tree, inside, check(tree, inside, tuple(tree / p.resolve().relative_to(root) for p in args.paths), args.base), args)


def write_index(root: Path, manifest_path: Path) -> int:
    report = check(root, manifest_path)
    if report.manifest is None:
        for line in report.lines():
            print(line, file=sys.stderr)
        return 2
    file = index.path(report.manifest)
    file.write_text(index.render(root.resolve(), report.manifest, report.kinds, report.instances), encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for page, _, text in list(behind.skills(root.resolve(), report.manifest, report.kinds)):
        page.write_text(provenance.again(text, page, now), encoding="utf-8")
        print(f"{bind.display(page, root.resolve())}: written again.")
    entries = sum(index.indexed(i, report.kinds) for i in report.instances)
    budget = report.manifest.budget
    limit = "" if budget is None else f" of a {budget} budget"
    print(f"{bind.display(file, root.resolve())}: {len(report.kinds) + 1} kinds, {entries} entries. Always-on: about {index.cost(report.kinds, report.instances)} tokens{limit}.")
    return 0


def write_routes(root: Path, manifest_path: Path) -> int:
    report = check(root, manifest_path)
    if report.manifest is None:
        for line in report.lines():
            print(line, file=sys.stderr)
        return 2
    file = routes.path(report.manifest)
    file.write_text(routes.render(report.kinds, report.instances, report.manifest.discriminator), encoding="utf-8")
    rows = routes.routes(report.kinds, report.instances, report.manifest.discriminator)
    count = ", ".join(f"{sum(r.group == g for r in rows)} {g.lower()}" for g in routes.GROUPS)
    print(f"{bind.display(file, root.resolve())}: {count}.")
    return 0


def write_render(root: Path, manifest_path: Path) -> int:
    report = check(root, manifest_path)
    if report.manifest is None:
        for line in report.lines():
            print(line, file=sys.stderr)
        return 2
    targets = rendered.adapters(report.manifest)
    if not targets:
        print(f"substrate: {bind.display(report.manifest.path, root.resolve())} names no target adapter to render for", file=sys.stderr)
        return 2
    for adapter in targets:
        try:
            files = rendered.tree(root, report.manifest, report.kinds, list(report.instances), adapter)
        except harness.RenderError as e:
            print(f"substrate: cannot render for {adapter.harness}: {e}", file=sys.stderr)
            return 2
        folder = rendered.path(report.manifest, adapter)
        written, removed = rendered.write(folder, files)
        print(f"{os.path.relpath(folder)}: {len(files)} files for {adapter.harness}, {written} written, {removed} removed.")
    return 0


if __name__ == "__main__":
    sys.exit(ended(main))
