"""`python3 -m scripts.substrate.setup HOST [--yes PLAN] [--overwrite PATH] [--detach PATH] [--without PART] [--with PART] [--plugin ROOT]`

One command for a repository's first run and every later one. It works out what the host lacks, what
is out of date and what a person edited, and prints that as one plan a person reads. It writes
nothing unless `--yes` holds the id of the plan as it is now, so nobody gets a plan they did not see.

upgrade.py makes the plan and carries it out. A first run takes the workflow library and every
template but those `--without` names. A later run brings what the host holds up to date, puts back
each file that is gone, and takes a part the host lacks only when `--with` names it. `--overwrite` and
`--detach` say what becomes of a file a person edited, and without either it stays as it is. These two
and `--without` can come with the yes to a plan shown without them, since that plan names the choice.

After the writes it runs the host's own copy of the checker. An error in any step, or a checker that
does not run, puts every file back. Files of the host that fail their checks are no error: they are
counted under what may come next, where each line is for a person to take up or leave.

It exits 0 when the plan can go on or is done, 1 when something has to be cleared first or the yes was
for another plan, and 2 when it cannot plan or had to put the files back. Only `--yes` with the right
id ever writes.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import bind, cli, git, githooks, map_probe, materialize, migrate, parse, provenance, sidecar, systems, upgrade
from .materialize import Action, MaterializeError, Source
from .provenance import StampError, order
from .upgrade import State, UpgradeError

CHECK = (materialize.CHECKER_HOME, "check")  # the host's own copy, run from its root
TIMELESS = "1970-01-01T00:00:00Z"  # the stamp time of a plan that is only shown, so its id stays the same
MODELS = "rules/substrate-models.md"  # where setup-models keeps its choices, under a `.claude` folder
LISTED = 10  # paths named before the rest are a count
LIBRARY, PUSH = "library", "ci"  # the parts that are no template: the workflow library, and the check of each push
# The folders setup writes in, the first that holds a path, and what a person finds there.
PLACES = (
    (materialize.LIBRARY_HOME, "the workflow library, so `/workflow` runs without the plugin"),
    (materialize.CHECKER_HOME, "the checker, run as `python3 .substrate/substrate check`"),
    (materialize.KINDS_HOME, "the types of file it knows, and the steps for each"),
    (materialize.ADAPTERS_HOME, "what reaches another system, such as GitHub, once the manifest names it"),
    (".substrate", "its settings, its index and the check before each commit"),
    (materialize.SKILLS_HOME, "a small skill for each type, and the skills that check files"),
    (materialize.AGENTS_HOME, "the agents the library starts"),
    (materialize.SETTINGS, "a hook that refuses an edit that would break a typed file"),
    ("/".join(materialize.CI), "the check of each push on GitHub, which also tries your adapters"),
)


class SetupError(Exception):
    """The run cannot go on, and why."""


@dataclass(frozen=True)
class Look:
    """What a run found in a host, and the plan it shows."""

    host: Path
    plan: upgrade.Plan
    wants: str  # the plugin's version
    changes: dict[str, list[str]]  # the paths a yes would add, change and remove, by that word
    lacks: list[str]  # the paths it would add with no new part taken
    choices: tuple[str, ...]  # the flags this plan was made with, as a person would type them

    @functools.cached_property
    def id(self) -> str:
        """Names exactly this plan: every write with its bytes, and every edit a person made."""
        steps = [(s.path, s.action.value, hashlib.sha256(s.data).hexdigest()) for s in self.plan.steps]
        found = [(v.path, v.state.value, v.want, v.diff) for v in self.plan.verdicts]
        return hashlib.sha256(json.dumps([steps, found, self.changes]).encode()).hexdigest()[:8]

    @property
    def holds(self) -> str:
        """The newest version among the files the host took from Substrate, or none."""
        have = [v.have for v in self.plan.verdicts if v.factory == "substrate" and v.have and v.state is not State.AHEAD]
        return max(have, key=order, default="")

    def found(self, state: State) -> list[upgrade.Verdict]:
        return [v for v in self.plan.verdicts if v.state is state]

    @property
    def missing(self) -> list[str]:
        """The files of the version the host holds that are gone from it. In an older host nothing
        tells a file that is gone from one that is new."""
        return self.lacks if not self.plan.fresh and self.holds and provenance.same_version(self.holds, self.wants) else []

    @functools.cached_property
    def yours(self) -> list[materialize.Step]:
        """The writes to files the host owns. Each keeps what the person wrote, with lines added or moved to a new schema."""
        ours = {v.path for v in self.plan.verdicts}
        return [s for s in self.plan.steps if s.action is Action.WRITE and (self.host / s.path).is_file() and not ({s.path, *(p.as_posix() for p in PurePosixPath(s.path).parents)} & ours)]

    @functools.cached_property
    def stops(self) -> list[str]:
        """What a person has to clear before a yes can count."""
        out = [f"`{s.path}` is in the way. Substrate writes a file there, and this one is not Substrate's. Move it, then run setup again." for s in self.plan.conflicts]
        manifest = self.host / materialize.MANIFEST
        if not manifest.exists() and not self.plan.fresh and (command := restores(self.host)):
            out.append(f"`{materialize.MANIFEST}`, which says which file is of which type, is gone, and git still has it. Bring it back with `{command}`, then run setup again.")
        if manifest.exists() and not self.found(State.AHEAD):
            out += [f"`{materialize.MANIFEST}` cannot be read: {line.partition(': ')[2]}. Fix that, then run setup again." for line in upgrade._unread(self.host, self.plan.migrated.overlay)]
        return out


def templates() -> tuple[str, ...]:
    return materialize.templates(Source.at(materialize.SUBSTRATE))


def restores(host: Path) -> str:
    """The command that brings the manifest back as the last commit that had it held it."""
    last = git.line(host, "log", "-1", "--format=%h", "--diff-filter=AM", "--", materialize.MANIFEST, refused="")
    return f"git checkout {last} -- {materialize.MANIFEST}" if last else ""


def look(host: Path, plugin: Path | None = None, overwrite: tuple[str, ...] = (), detach: tuple[str, ...] = (), without: tuple[str, ...] = (), adds: tuple[str, ...] = (), now: str = TIMELESS) -> Look:
    """What a run would do, writing nothing."""
    first = (LIBRARY, *templates())  # what a first run takes unasked
    for flag, names, known in (("without", without, first), ("with", adds, (*first, PUSH))):
        for name in names:
            if name not in known:
                raise SetupError(f"--{flag} {name}: no such part. The parts are {', '.join(known)}")
    plan = functools.partial(upgrade.plan, host, plugin, overwrite=overwrite, detach=detach, now=now, ci=PUSH in adds)
    found = plan(parts=adds)
    if found.fresh:
        found = plan(parts=[p for p in first if p not in without])
    elif without:
        raise SetupError("--without is for a first run. To take a part out later, delete its files")
    choices = [f"--{flag} {p}" for flag, paths in (("overwrite", overwrite), ("detach", detach), ("without", without), ("with", adds)) for p in paths]
    changes = changed(host, found)
    lacks = changed(host, plan(parts=(), ci=False)) if adds else changes
    return Look(host, found, Source.at(materialize.SUBSTRATE).version, changes, lacks["add"], tuple(choices))


def changed(host: Path, plan: upgrade.Plan) -> dict[str, list[str]]:
    """What the plan does to which paths. The index is counted when it is gone, or when it is out of
    date and nothing else is. After other writes it may or may not read the same, so the plan says that in a line."""
    out: dict[str, list[str]] = {"add": [], "change": [], "remove": []}
    for s in plan.steps:
        if s.action in (Action.WRITE, Action.DELETE):
            out["remove" if s.action is Action.DELETE else "change" if (host / s.path).exists() else "add"].append(s.path)
    if not (host / materialize.INDEX).exists():
        out["add"].append(materialize.INDEX)
    elif not plan.steps and any(v.rule_id == "index-stale" for v in cli.check(host, host / materialize.MANIFEST).violations):
        out["change"].append(materialize.INDEX)
    return out


def proof(host: Path) -> None:
    """Run the host's own checker, which has to work with no plugin. Files that fail their checks are not its failure."""
    done = subprocess.run([sys.executable, "-B", *CHECK], cwd=host, capture_output=True, text=True)
    if done.returncode not in (0, 1):
        raise SetupError(f"the checker this wrote does not run here: {(done.stderr or done.stdout).strip()[-600:] or f'it exits {done.returncode}'}")


# --- what a person reads -----------------------------------------------------------------------


def count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def listing(items: Iterable[str]) -> list[str]:
    items = list(items)
    return [f"- {i}" for i in items[:LISTED]] + ([f"- and {len(items) - LISTED} more"] if len(items) > LISTED else [])


def place(path: str) -> str:
    return next((p for p, _ in PLACES if path == p or path.startswith(p + "/")), path)


def size(data: int) -> str:
    return f"{data / 1e6:.1f} MB" if data >= 1e6 else f"{max(data // 1000, 1)} KB"


def table(changes: dict[str, list[str]]) -> list[str]:
    """One row for each folder a yes writes in, with a column for each thing that happens there."""
    verbs = [v for v, paths in changes.items() if paths]
    tally = {v: Counter(map(place, changes[v])) for v in verbs}
    about = dict(PLACES)
    places = [*about, *sorted({p for c in tally.values() for p in c} - about.keys())]
    rows = [f"| `{p}` | " + " | ".join(str(tally[v][p]) for v in verbs) + f" | {about.get(p, 'yours, see below')} |" for p in places if any(tally[v][p] for v in verbs)]
    return ["| Where | " + " | ".join(v.capitalize() for v in verbs) + " | What it is |", "|---|" + "---|" * (len(verbs) + 1), *rows]


def added_to(seen: Look, step: materialize.Step) -> str:
    if step.path in seen.plan.migrated.files:
        return "moves to the form the new version reads"
    if step.path == materialize.SETTINGS:
        return "Substrate's hook goes in beside yours"
    if step.path == materialize.MANIFEST:
        return "the types new in this version, and where their files go"
    return step.note or "a line goes in"


def opening(seen: Look) -> str:
    would = [f"{verb} {count(len(paths), 'file')}" for verb, paths in seen.changes.items() if paths]
    if seen.plan.fresh:
        here = "Substrate is not set up in this repository yet."
    elif not seen.holds:
        here = "This repository holds part of Substrate."
    elif provenance.same_version(seen.holds, seen.wants):
        here = f"This repository holds Substrate {seen.holds}, as the plugin does."
    else:
        here = f"This repository holds Substrate {seen.holds}, and the plugin holds {seen.wants}."
    if not would:
        return f"Nothing to do. {here}"
    gone = f" {count(len(seen.missing), 'file')} of it {'is' if len(seen.missing) == 1 else 'are'} missing." if seen.missing else ""
    bulk = f" That is {size(sum(len(s.data) for s in seen.plan.steps))}." if seen.plan.fresh else ""
    return f"{here}{gone} A yes would {' and '.join(filter(None, [', '.join(would[:-1]), would[-1]]))}.{bulk}"


def adapters(seen: Look) -> str:
    """Which adapters with a program the repository holds after this plan, and which of them the manifest names, without
    which none runs. A row is the person's to write, and setup writes none."""
    def reaches(text: bytes) -> bool:
        try:
            return any(row.get("runs") for row in parse.parse_document(text.decode("utf-8")).table("Abilities") or [])
        except (UnicodeDecodeError, parse.ParseError):  # `check` says so
            return False

    manifest = materialize.host_manifest(seen.host, seen.plan.migrated.overlay)
    rows = {c.glob for c in manifest.collections if c.kind == systems.KIND} if manifest else set()
    files = {p: seen.host / p for p in (*rows, *(f"{materialize.ADAPTERS_HOME}/{f.name}" for f in (seen.host / materialize.ADAPTERS_HOME).glob("*.md")))}
    texts = {p: f.read_bytes() for p, f in files.items() if f.is_file()} | {s.path: s.data for s in seen.plan.steps if s.action is Action.WRITE and PurePosixPath(s.path).match(f"{materialize.ADAPTERS_HOME}/*.md")}
    found = sorted((p for p, text in texts.items() if reaches(text)), key=lambda p: PurePosixPath(p).stem)
    stems = Counter(PurePosixPath(p).stem for p in found)
    on, off = ([p if stems[stem] > 1 else stem for p in found for stem in [PurePosixPath(p).stem] if (p in rows) is named] for named in (True, False))
    if not off:
        return f"Adapters here: {materialize.names_of(on)}, all of them on" if on else ""
    first = next(p for p in found if p not in rows)
    said = f"{materialize.names_of(on)} {'are' if len(on) > 1 else 'is'} on, and {materialize.names_of(off)} {'are' if len(off) > 1 else 'is'} not" if on else f"{materialize.names_of(off)}, none of them on"
    return f"Adapters here: {said}. `{materialize.MANIFEST}` turns one on with a row at the top of `## Collections`, such as `| {first} | {systems.KIND} |`"


def notes(plan: upgrade.Plan, seen: Look) -> list[str]:
    """What the run leaves alone, and why, when a person may want to act on it."""
    own = len(seen.found(State.DETACHED))
    return [
        *filter(None, [adapters(seen)]),
        *(f"`{v.path}` comes from a newer version than the plugin's, and stays. Update the plugin" for v in seen.found(State.AHEAD)),
        *([f"{own} that you took over {'stays' if own == 1 else 'stay'} yours"] if own else []),
        *(f"`{path}` stays as it is: {why}" for path, _, why in (line.partition(": ") for line in plan.malformed)),
        *(f"`{line.partition(':')[0]}` came from another plugin. `--plugin <its folder>` updates it" for line in plan.others),
        *(plan.targets.unconfigured if plan.targets else ()),
        *plan.left_out,
        *plan.warnings,
    ]


def render(seen: Look) -> str:
    """The plan, as a person reads it. Each section stands only when it has something to say."""
    plan, todo = seen.plan, any(seen.changes.values())
    if seen.stops:
        return "\n".join([opening(seen).split(" A yes would ")[0], "", "Nothing was written. This has to be cleared first:", "", *listing(seen.stops)]) + "\n"
    out = [f"# Setup plan {seen.id}", "", opening(seen)]
    if todo:
        out += ["", *table(seen.changes)]
        if not any(materialize.INDEX in paths for paths in seen.changes.values()):
            out += ["", f"It also writes `{materialize.INDEX}` again when these files change what it lists."]
    if seen.missing:
        out += ["", "Missing now, and put back:", "", *listing(f"`{p}`" for p in seen.missing)]
    if gone := seen.found(State.REMOVED):
        out += ["", "Removed:", "", *listing(f"`{v.path}`: {v.note.split(', removed: ', 1)[-1]}" for v in gone)]
    if todo and seen.yours:
        out += ["", "Yours, and setup adds to them. What you wrote in them stays, and so does every other file:", "", *(f"- `{s.path}`: {added_to(seen, s)}" for s in seen.yours)]
    elif todo:
        out += ["", "Yours: every other file stays as it is."]
    edits, left = seen.found(State.HAND_EDITED), seen.found(State.ORPHAN)
    if edits:
        out += ["", "Edited here. A plain yes keeps each as you have it, and the next run asks again:", ""]
        for v in edits:
            answers = f"{v.path.removesuffix('.md').removesuffix('/create').removesuffix('/edit').removesuffix('/transition')}/answers.json"
            out.append(f"- `{v.path}`" + (f". To keep the change in every later version, put it into `{answers}`" if (seen.host / answers).is_file() else ""))
        out += ["", "Or take the plugin's version with `--overwrite <path>`, or keep yours for good with `--detach <path>`."]
    if left:
        out += ["", "Left over. Substrate no longer writes these, and a yes keeps them. Delete one yourself when you have no use for it:", "", *listing(f"`{v.path}`: {v.note.split(', kept: ', 1)[-1].split('. ')[0]}" for v in left), "", "`--detach <path>` keeps one for good, and ends the question."]
    if known := notes(plan, seen):
        out += ["", "To know:", "", *listing(f"{n.rstrip('.')}." for n in known)]
    choices = "".join(f" {c}" for c in seen.choices)
    if todo and (dirty := git.line(seen.host, "status", "--porcelain", refused="").splitlines()):
        out += ["", f"{count(len(dirty), 'path')} here {'is' if len(dirty) == 1 else 'are'} not committed yet. Commit first to see setup's changes on their own."]
    if todo:
        out += ["", f"Nothing is written yet. On a yes, run this again with `--yes {seen.id}{choices}`."]
        if plan.fresh and not seen.choices:
            out += ["", f"A part can stay out, with `--without` and its name, and be added later: {', '.join(f'`{p}`' for p in (LIBRARY, *templates()))}."]
    elif edits or left:
        out += ["", f"Nothing is written yet. To settle one of these, run this again with `--yes {seen.id}{choices}` and the answer for it."]
    diffs = upgrade._diff(seen.host, seen.yours, {}) + "".join(v.diff for v in edits)
    if shown := [line for line in diffs.splitlines() if provenance.MARKER not in line]:
        out += ["", "## Differences", "", "A line with `-` is in your file now, from you or from the version that wrote it. A line with `+` is what the plugin would write.", "", "````diff", *shown, "````"]
    return "\n".join(out) + "\n"


def offers(host: Path) -> list[str]:
    """What may come next, each from something found in the host or missing from the person's settings."""
    found = cli.check(host, host / materialize.MANIFEST)
    if found.manifest is None:
        return []
    out = []
    if hook := githooks.inactive(host):
        command = re.search(r"`(git config .+?)`", hook)
        step = "The script `prepare` in `package.json` can do it, which npm runs at each install" if (host / "package.json").is_file() else "A setup script that everyone runs can do it"
        out.append(f"The check before each commit is off until git is told to run it. `{command[1]}` turns it on, for this clone. Every other clone needs the same once, since git takes no setting from a repository. {step}." if command else hook.removeprefix("Substrate: "))
    types = [p.stem for p in sorted((host / sidecar.TYPES).glob("*.md")) if not p.name.endswith(".skill.md")]
    waiting = [t for t in types if migrate.local_name(t) not in found.manifest.kinds]
    ignored = [bind.glob_regex(g) for g in [*found.manifest.ignore, f"{sidecar.TYPES.parent.as_posix()}/**"]]
    theirs = {p for p in map_probe.scan(str(host))[0] if not any(rx.fullmatch(p) for rx in ignored) and not provenance.wrote(host, p)}
    typed = {i.path for i in found.instances} & theirs
    loose, failing = theirs - typed, sorted({v.file for v in found.violations} & typed)
    if waiting:  # its files are neither untyped nor wrong: they wait for their types
        out.append(f"{count(len(waiting), 'type')} of the document plugin can move to Substrate: {', '.join(f'`{t}`' for t in waiting[:LISTED])}. `/substrate:define migrate` shows its own plan first.")
    elif loose:
        out.append(f"{count(len(loose), 'markdown file')} {'has' if len(loose) == 1 else 'have'} no type. `/substrate:map` proposes types for them, and `/substrate:bring-in` turns old notes into files of a type you have.")
    if failing and not waiting:
        out.append(f"{count(len(failing), 'file')} of yours {'fails' if len(failing) == 1 else 'fail'} the check of its type, such as `{failing[0]}`. `/substrate:bring-in` adds what is missing and keeps every line.")
    lacks = [f"`{LIBRARY}`, the workflow library"] * (not (host / materialize.LIBRARY_HOME).is_dir()) + [f"`{t}`" for t in templates() if not (host / materialize.SKILLS_HOME / t).is_dir()]
    if (host / ".github").is_dir() and not host.joinpath(*materialize.CI).is_file():
        lacks.append(f"`{PUSH}`, which checks each push on GitHub")
    if lacks:
        out.append(f"Parts this repository does not have: {', '.join(lacks)}. Setup adds one with `--with <its name>`, and shows a plan first.")
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    if not any((at / MODELS).is_file() for at in (config, host / ".claude")):
        out.append("No models are chosen for the workflows, so each uses its default. `/substrate:setup-models` changes that, for you and not for this repository.")
    return out


def after(host: Path) -> str:
    found = offers(host)
    return "\n".join(["", "## What may come next", "", "Each of these waits for its own yes.", "", *(f"- {o}" for o in found)]) + "\n" if found else ""


def done(seen: Look) -> str:
    """What a yes did."""
    said = [f"{count(len(paths), 'file')} {word}" for word, paths in zip(("added", "changed", "removed"), seen.changes.values()) if paths]
    return f"Done: {', '.join(said) or 'nothing to write'}. Substrate {seen.wants}'s checker runs here." + (" If a new command does not show up, start a new session." if seen.plan.fresh else "") + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="setup", description="Show what would set Substrate up in this repository or bring it up to date, and do it on a yes to that plan.")
    parser.add_argument("host", type=Path, help="the repository")
    parser.add_argument("--yes", metavar="PLAN", help="write the plan with this id, which a person saw and agreed to")
    parser.add_argument("--overwrite", action="append", default=[], metavar="PATH", help="take the plugin's version of this edited file or folder")
    parser.add_argument("--detach", action="append", default=[], metavar="PATH", help="keep this one as the repository's own from now on")
    parser.add_argument("--without", action="append", default=[], metavar="PART", help=f"leave a part out of a first run: {', '.join((LIBRARY, *templates()))}")
    parser.add_argument("--with", action="append", default=[], metavar="PART", dest="adds", help=f"add a part this repository lacks: one of those, or {PUSH}, which writes {'/'.join(materialize.CI)}")
    parser.add_argument("--plugin", type=Path, help="another plugin whose files this repository holds")
    args = parser.parse_args(argv)
    if not args.host.is_dir():
        print(f"setup: {args.host} is not a folder", file=sys.stderr)
        return 2
    host = args.host.resolve()
    picks = {"overwrite": tuple(args.overwrite), "detach": tuple(args.detach), "without": tuple(args.without), "adds": tuple(args.adds)}
    try:
        seen = look(host, args.plugin, **picks)
        # An answer may come with the yes to the plan that asked for it, so that plan's id counts too.
        known = {seen.id, look(host, args.plugin, adds=picks["adds"]).id} if args.yes else set()
    except (SetupError, UpgradeError, MaterializeError, StampError) as e:
        print(f"setup: {e}. Nothing was written.", file=sys.stderr)
        return 2
    if seen.stops or args.yes not in known:
        if args.yes and not seen.stops:
            print(f"This repository or the plugin has changed since plan {args.yes} was shown, so nothing was written. Here is the plan as it is now.\n")
        idle = not seen.stops and not any(seen.changes.values()) and not args.yes
        print(render(seen) + (after(host) if idle else ""), end="")
        return 1 if seen.stops or args.yes else 0
    try:
        upgrade.carry_out(host, look(host, args.plugin, **picks, now=materialize.utc_now()).plan, proof)
    except Exception as e:
        print(f"setup: {e if isinstance(e, SetupError) else repr(e)}\nEvery file and folder is back: they are as they were.", file=sys.stderr)
        return 2
    print(done(seen) + after(host), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
