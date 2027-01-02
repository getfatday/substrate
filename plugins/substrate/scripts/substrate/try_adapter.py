"""`substrate try [NAME] [--live]`: hold an adapter to what every adapter must do, and write down that it did.

    try tickets          on the saved answers beside it. When nothing fails, the run goes into `tested.json` beside the manifest
    try tickets --live   then on the system itself too, with the keys set here. It only asks, and it writes nothing down
    try                  each adapter the manifest names, on its saved answers. A repository's CI job does this

CHECKS holds the whole test, once, for the adapters that are built in too (tests/contract/test_adapters.py). A check asks
an adapter in a moment: before a change, after it, with nothing there, with a part that did not come, and with nothing
that answers. A Bench says how to get an adapter into each, and what is there then. Saved answers hold the moments of a
system nobody may change for a test. An adapter that starts agents, sends them prompts or stops them does so on those
alone, and never with `--live`, where it would spend somebody's money.

A check holds, fails with what the adapter answered, or is skipped for a reason: the adapter has no such ability, or its
typed file says why the moment never comes. A run with a failure is not written down. `check` refuses an adapter with no
written run of its present text, and starts nothing itself (systems.py).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from . import parts, systems
from .adapter import ACTS, ASKS, STATES, Adapter, Answer, Event, Receipt, Said, Sent, one_line
from .bind import beside, display
from .program import Program
from .systems import System, Thing
from .validate import key

UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
SAVE = {
    "before": "what the system says with three things in it or more",
    "after": "what it says later, when one of them has another text or state, one is gone, one is as it was and one is new",
    "empty": "what it says when nothing matches",
    "part": "what it says when only a part of the answer comes",
}


class Fails(Exception):
    """An adapter does not hold: what it answered, and what to do about it."""

    def __init__(self, got: str, do: str) -> None:
        super().__init__(f"{got}. {do}")
        self.got, self.do = got, do


class Skipped(Exception):
    """A check does not apply, and why."""


@dataclass(frozen=True)
class Bench:
    """An adapter in each moment a check may ask it in."""

    at: Callable[[str], Adapter]  # raises Skipped for a moment that never comes
    things: Mapping[str, tuple[Thing, ...]]  # what is there in each
    types: Mapping[str, tuple[str, ...]]  # the types each ability is of. What is there of another type must not come along
    id_of: Callable[[str], str | None] | None = None  # the id of the thing a link leads to, for an adapter that says which links are its own

    def there(self, ability: str, moment: str) -> dict[str, Thing]:
        return {t.id: t for t in self.things.get(moment, ()) if t.type in self.types.get(ability, ())}

    def ids(self, ability: str, what: str) -> list[str]:
        """The things that are edited, gone, new or kept between before and after. One at least."""
        then, now = self.there(ability, "before"), self.there(ability, "after")
        found = {
            "edited": [i for i in then if i in now and now[i] != then[i]],
            "kept": [i for i in then if now.get(i) == then[i]],
            "gone": [i for i in then if i not in now],
            "new": [i for i in now if i not in then],
        }[what]
        if not found:
            raise Fails(f"nothing in the Saved table is {what} in `after`", f"Save {SAVE['after']}, and give each a row")
        return found

    def list(self, moment: str) -> Answer:
        return self.at(moment).list(*self.types["list"])


@dataclass(frozen=True)
class Check:
    run: Callable[[Bench], None]
    needs: tuple[str, ...]  # abilities
    acts: bool  # whether it is about what an adapter does to an agent, which most systems have none of
    live: bool  # whether a real system can be asked it, where nothing may be changed and nobody wrote down what is there

    @property
    def says(self) -> str:
        return self.run.__name__.replace("_", " ").capitalize().replace(" utc", " UTC")


CHECKS: dict[str, Check] = {}


def check(*needs: str, acts: bool = False, live: bool = False):
    def keep(f: Callable[[Bench], None]) -> Callable[[Bench], None]:
        CHECKS[f.__name__] = Check(f, needs, acts, live)
        return f
    return keep


def hold(name: str, bench: Bench) -> str | None:
    """Run one check. None when it holds, and why it does not apply when it does not. Raises Fails."""
    it, adapter = CHECKS[name], bench.at("before")
    lacks = next((n for n in it.needs if n not in adapter.can()), None)
    if lacks:
        return f"{adapter.name} has no `{lacks}`"
    try:
        it.run(bench)
    except Skipped as e:
        return str(e)
    return None


def _shown(answer: Answer) -> str:
    """An answer in words: what it said, what came with it, and why."""
    found = [f"{x.subject} {x.type}" if isinstance(x, Event) else x.id for x in answer.found]
    more = f" and {len(found) - 5} more" * (len(found) > 5)
    return f"it said `{answer.said.value}`, with {', '.join(found[:5]) or 'nothing'}{more}" + (f". Its reason: {answer.why}" if answer.why else "")


def _is(answer: Answer | None, *said: Said, do: str) -> Answer:
    if answer is None or answer.said not in said:
        raise Fails("it gave no answer" if answer is None else _shown(answer), do)
    return answer


NO_ANSWER = "When the system does not answer, say `not known`, and why"


@check("list")
def a_list_is_all_there_is(b: Bench) -> None:
    types = b.types["list"]
    for moment in ("before", "after"):
        for asked in dict.fromkeys([*((t,) for t in types), types]):
            want = sorted(i for i, t in b.there("list", moment).items() if t.type in asked)
            answer = b.at(moment).list(*asked)
            if answer.said is not Said.ALL or sorted(x.id for x in answer.found) != want or {x.type for x in answer.found} - {*asked}:
                raise Fails(f"asked for each {' and '.join(asked)} {moment} the change, {_shown(answer)}", f"Say `all`, with {', '.join(want) or 'nothing'}, which is what is there then")


@check("list")
def an_empty_list_is_all_too(b: Bench) -> None:
    answer = b.list("empty")
    if answer.said is not Said.ALL or answer.found:
        raise Fails(_shown(answer), "The system answered, and has nothing of that type. Say `all`, with nothing before it")


@check("list")
def a_list_nobody_could_read_is_not_known(b: Bench) -> None:
    _is(b.list("down"), Said.NOT_KNOWN, do=NO_ANSWER)


@check("list")
def a_part_says_it_is_a_part(b: Bench) -> None:
    answer, want = b.list("part"), sorted(b.there("list", "part"))
    if answer.said is not Said.SOME or sorted(x.id for x in answer.found) != want:
        raise Fails(_shown(answer), f"Say `some`, with {', '.join(want) or 'nothing'}, and what is missing in `why`")


@check("get", live=True)
def each_id_gets_its_own_answer(b: Bench) -> None:
    there = b.there("get", "before")
    missing = b.ids("get", "new") if "after" in b.things else []  # real ids, which the system does not have yet
    answers = b.at("before").get(*missing, *_some(there))
    for i in _some(there):
        item, thing = _is(answers.get(i), Said.ALL, do=f"Say what {i} says, which is there").found[0], there[i]
        if (item.id, item.type) != (i, thing.type):
            raise Fails(f"asked for {i}, a {thing.type}, it told of {item.id}, a {item.type}", "Tell of a thing by the id it was asked for, and the type it is listed by")
        said = " ".join((item.text or "").split())
        if thing.text is not None and said != " ".join(thing.text.split()):
            raise Fails(f"it gave {i} the text \"{said[:80]}\"", f"The Saved table has \"{' '.join(thing.text.split())[:80]}\". Mend the one that is wrong")
    for i in missing:
        _is(answers.get(i), Said.NOT_THERE, do=f"Tell nothing of {i}, which is not there before the change, and end with `all`, or say `not there`")


def _some(there: Mapping[str, Thing]) -> list[str]:
    """Three of the things, which is enough to ask of a system that may hold thousands."""
    if not there:
        raise Skipped("nothing is there to ask for")
    return list(there)[:3]


@check("get")
def each_state_is_the_one_written_down(b: Bench) -> None:
    there = {moment: [t for t in b.there("get", moment).values() if t.state is not None] for moment in ("before", "after")}
    if not any(there.values()):
        raise Skipped("the Saved table gives no states")
    for moment, things in there.items():
        answers = b.at(moment).get(*(t.id for t in things)) if things else {}
        for t in things:
            told = _is(answers.get(t.id), Said.ALL, do=f"Say what {t.id} says, which is there").found[0].state
            if told != t.state:
                raise Fails(f"{moment} the change, it gave {t.id} the state `{told}`", f"The Saved table has `{t.state}`. Mend the one that is wrong")


@check("get")
def a_link_leads_back_to_its_thing(b: Bench) -> None:
    if b.id_of is None:
        raise Skipped("its file has no `links`")
    there = b.there("get", "before")
    for i, answer in b.at("before").get(*there).items():
        link = answer.found[0].link if answer.found else ""
        if b.id_of(link) != i:
            raise Fails(f"it gave {i} the link `{link}`, which `links` reads as {f'the link to {b.id_of(link)}' if b.id_of(link) else 'no link of its own'}", "Mend the pattern in `links`, or the `link` it tells of")


@check("get", live=True)
def a_close_name_finds_nothing(b: Bench) -> None:
    there = b.there("get", "before")
    first = _some(there)[0]
    for name, answer in b.at("before").get(*(n for n in (first[:-1], first + "x", f"x{first}", f"deep/{first}") if n and n not in there)).items():
        if answer.found:
            raise Fails(f"asked for `{name}`, which is no id, {_shown(answer)}", "Compare the whole id")


@check("get")
def a_thing_nobody_could_read_is_not_known(b: Bench) -> None:
    first = _some(b.there("get", "before"))[0]
    _is(b.at("down").get(first).get(first), Said.NOT_KNOWN, do=NO_ANSWER)


@check("get")
def a_version_changes_when_the_thing_does(b: Bench) -> None:
    edited, kept = b.ids("get", "edited")[0], b.ids("get", "kept")[0]
    then, now = ({i: next((x.version for x in a.found), "") for i, a in b.at(moment).get(edited, kept).items()} for moment in ("before", "after"))
    if not then[edited] or then[edited] == now[edited]:
        raise Fails(f"after an edit, the version of {edited} went from `{then[edited]}` to `{now[edited]}`", "Give `version` another value each time the thing changes, such as the time of its last change")
    if then[kept] != now[kept]:
        raise Fails(f"with no edit, the version of {kept} went from `{then[kept]}` to `{now[kept]}`", "Give `version` a value that stays for as long as the thing does")


def _bookmark(b: Bench) -> str:
    answer = b.list("before")
    if not answer.next:
        raise Fails(f"its list came with no bookmark: {_shown(answer)}", "End `list` with a `next` that `changes` can go on from")
    return answer.next


def _since(b: Bench, bookmark: str, moment: str = "after") -> Answer[Event]:
    return _is(b.at(moment).changes(bookmark), Said.ALL, Said.SOME, do="It has that bookmark from its own last answer. Say what changed since")


@check("list", "changes")
def a_bookmark_gives_what_came_after_it(b: Bench) -> None:
    edited, new, gone = (b.ids("changes", what) for what in ("edited", "new", "gone"))
    start = _bookmark(b)
    for bookmark in (start, _since(b, start, "before").next):
        answer = _since(b, bookmark)
        told: dict[str, set[str]] = {}
        for e in answer.found:
            told.setdefault(e.subject, set()).add(e.type)
        if told.keys() - {*gone} != {*edited, *new} or any("new" not in told[i] for i in new) or any(told[i] & {"new", "gone", "moved"} for i in edited):
            raise Fails(_shown(answer), f"Tell of {', '.join(edited)} as `edited`, of {', '.join(new)} as `new`, and of no other thing that is there")
        if {e.source for e in answer.found} != {b.at("after").name}:
            raise Fails(f"its changes come from {', '.join(sorted({e.source for e in answer.found}))}", "Name the adapter as their source")


@check("list", "changes")
def a_removal_is_told(b: Bench) -> None:
    gone, answer = b.ids("changes", "gone"), _since(b, _bookmark(b))
    told = {e.subject: e.type for e in answer.found if e.subject in gone}
    if not told and answer.said is Said.SOME:
        raise Skipped(answer.why)
    if told != dict.fromkeys(gone, "gone"):
        raise Fails(_shown(answer), f"Tell of {', '.join(gone)} as `gone`. Where the system keeps no word of that, say `some`, and so in `why`")


@check("list", "changes")
def the_newest_bookmark_gives_nothing(b: Bench) -> None:
    start = _bookmark(b)
    for moment in ("before", "after"):
        answer = _since(b, _since(b, start, moment).next, moment)
        if answer.found or not answer.next:
            raise Fails(f"asked again at once, {_shown(answer)}", "Nothing changed since. Say `all` with nothing before it, and a `next`")


@check("list", "changes")
def a_change_told_twice_has_one_id(b: Bench) -> None:
    start = _bookmark(b)
    first, again = _since(b, start), _since(b, start)
    ids, twice = (sorted(e.id for e in a.found) for a in (first, again))
    if ids != twice or len(set(ids)) != len(ids):
        raise Fails(f"its changes had the ids {', '.join(ids)}, and then {', '.join(twice)}", "Make the `id` of a change from the thing's id and its version, so that each has one of its own")
    versions = {x.id: x.version for x in b.list("after").found}
    for subject in {e.subject: e for e in first.found}:
        mine = [e.id for e in first.found if e.subject == subject]
        if subject in mine or not any(versions.get(subject, "") in i for i in mine):
            raise Fails(f"the change to {subject} has the id `{mine[-1]}`", f"Put the thing's version in it, as in `{subject}@{versions.get(subject) or '7'}`, so that its next change gets another")


@check("changes")
def changes_nobody_could_read_are_not_known(b: Bench) -> None:
    bookmark = _bookmark(b) if "list" in b.at("before").can() else ""
    _is(b.at("down").changes(bookmark), Said.NOT_KNOWN, do=NO_ANSWER)


@check("changes", live=True)
def a_bookmark_the_system_does_not_know_is_not_known(b: Bench) -> None:
    _is(b.at("before").changes("no-such-bookmark"), Said.NOT_KNOWN, do="It was asked what came after `no-such-bookmark`. Say `not known`, and that there is no such bookmark")


def _act(adapter: Adapter, act: str, id: str) -> Receipt:
    """One act, on saved answers alone, so no agent reads the prompt."""
    text = "Count the chairs."
    with tempfile.TemporaryDirectory(prefix="substrate-act-") as at:
        (file := Path(at) / "prompt.txt").write_text(text, encoding="utf-8")
        return adapter.start(text, "agent-0", at, str(file)) if act == "start" else adapter.send(id, text, at, str(file)) if act == "send" else adapter.stop(id, at)


def _acts(b: Bench, *of: str) -> list[str]:
    """Those of these acts that the adapter has. One at least."""
    if not (has := [a for a in of if a in b.at("before").can()]):
        raise Skipped(f"{b.at('before').name} has no {' and no '.join(f'`{a}`' for a in of)}")
    return has


def _receipt(receipt: Receipt) -> str:
    return f"it said `{receipt.said.value}`" + (f", with {receipt.agent.id}" if receipt.agent else "") + (f". Its reason: {receipt.why}" if receipt.why else "")


@check("start", acts=True)
def a_start_names_an_agent_that_is_there_after_it(b: Bench) -> None:
    new, receipt = b.ids("start", "new"), _act(b.at("before"), "start", "")
    if not receipt.took or receipt.agent is None or receipt.agent.id not in new:
        raise Fails(f"asked to start an agent, {_receipt(receipt)}", f"Say `delivered` or `queued`, with the agent it started. The Saved table has {', '.join(new)} as new in `after`")


@check(acts=True)
def each_receipt_is_the_one_written_down(b: Bench) -> None:
    for act in _acts(b, "send", "stop"):
        want = [(moment, t.id, getattr(t, act)) for moment in ("before", "after") for t in b.there(act, moment).values() if getattr(t, act)]
        if not want:
            raise Fails(f"the Saved table does not say what a `{act}` comes to", f"Give it a column `{act}`, and write there what the receipt says for one agent at least")
        for moment, id, said in want:
            receipt = _act(b.at(moment), act, id)
            if receipt.said.value != said:
                raise Fails(f"{moment} the change, asked to `{act}` to {id}, {_receipt(receipt)}", f"The Saved table has `{said}`. Mend the one that is wrong")


@check(acts=True)
def an_agent_that_is_not_there_gets_nothing(b: Bench) -> None:
    for act in _acts(b, "send", "stop"):
        if (receipt := _act(b.at("before"), act, "no-such-agent")).said is not Sent.REFUSED:
            raise Fails(f"asked to `{act}` to `no-such-agent`, {_receipt(receipt)}", "Say `refused`, and that there is no such agent")


@check(acts=True)
def an_act_nobody_answered_is_not_told_as_done(b: Bench) -> None:
    for act in _acts(b, *ACTS):
        if (receipt := _act(b.at("down"), act, next(iter(b.there(act, "before")), "x"))).took:
            raise Fails(f"asked to `{act}`, {_receipt(receipt)}", "When the system does not answer, say `not known`, and why. Say `refused` only when nothing can have come of it")


@check("start", "get", acts=True)
def an_agent_is_in_a_state_that_has_a_word_here(b: Bench) -> None:
    for moment in ("before", "after"):
        for id, answer in b.at(moment).get(*b.there("start", moment)).items():
            state = answer.found[0].state if answer.found else ""
            if state not in STATES:
                raise Fails(f"{moment} the change, it gave {id} the state `{state}`", f"Say {', '.join(STATES[:-1])} or {STATES[-1]}, so that a command knows how an agent is, whichever harness it is in")


@check(live=True)
def an_ability_it_lacks_answers_cannot(b: Bench) -> None:
    adapter = b.at("before")
    asked = {"list": lambda: adapter.list(*b.types.get("list", ())), "get": lambda: adapter.get("x")["x"], "changes": lambda: adapter.changes("")}
    for ability in ASKS:
        answer = asked[ability]()
        if (answer.said is Said.CANNOT) != (ability not in adapter.can()):
            raise Fails(f"asked to `{ability}`, {_shown(answer)}", "Say `cannot` for an ability the system does not have, and for no other")
    for act in ACTS:  # one that it has would act, so only one that it lacks is asked
        if act not in adapter.can() and (receipt := _act(adapter, act, "x")).said is not Sent.CANNOT:
            raise Fails(f"asked to `{act}`, {_receipt(receipt)}", "Say `cannot` for an ability the system does not have")


@check(live=True)
def what_it_tells_is_data_with_its_times_in_utc(b: Bench) -> None:
    adapter = b.at("before")
    told = [*adapter.list(*b.types.get("list", ())).found, *(x for a in adapter.get(*list(b.there("get", "before"))[:3]).values() for x in a.found)]
    if {"list", "changes"} <= adapter.can() and "after" in b.things:
        told += _since(b, _bookmark(b)).found
    for x in told:
        try:
            same = json.loads(json.dumps(asdict(x))) == asdict(x)
        except TypeError:
            same = False
        if not same:
            raise Fails(f"it told of {x.id} as {x}", "Tell only what JSON can hold, so that an answer that is kept reads the same later")
        when = x.time if isinstance(x, Event) else x.changed
        if when and not UTC.fullmatch(when):
            raise Fails(f"it gave {x.id} the time `{when}`", "Write it in UTC, as in 2027-01-02T03:04:05Z")


# ---------------------------------------------------------------- one adapter of a repository


@contextmanager
def on_saved(system: System) -> Iterator[Bench]:
    """The system as its saved answers have it."""
    saved = system.folder / "saved"
    shown = f"{system.folder.name}/saved"

    def at(moment: str) -> Adapter:
        folder = saved / moment
        if not (folder.is_dir() and any(folder.iterdir())):
            if system.notes.get(moment) and moment != "before":
                raise Skipped(system.notes[moment])
            raise Fails(f"there is no {shown}/{moment}/", f"Save there {SAVE[moment]}" + ("" if moment == "before" else f". When that never comes, give `{moment}` a row in `## Saved` with no `id`, and say why in `note`"))
        if moment != "empty" and not system.things[moment]:
            raise Fails(f"the Saved table has no row for what is there in `{moment}`", f"Give it a row for each thing in {shown}/{moment}/")
        return Program(system, folder)

    with tempfile.TemporaryDirectory(prefix="substrate-down-") as down:
        yield Bench(lambda moment: Program(system, Path(down)) if moment == "down" else at(moment), system.things, {name: a.of for name, a in system.abilities.items()}, system.id_of if system.links else None)


def on_live(system: System, linked: Collection[str]) -> tuple[Bench, Answer]:
    """The system itself, with what it lists now as what is there, and that list. Nobody wrote it down, so no check holds the
    list to it. One that has no list is asked about `linked`, the things that the repository's files link to."""
    adapter, types = Program(system), {name: a.of for name, a in system.abilities.items()}
    if "list" in types:
        answer = adapter.list(*types["list"])
    else:
        told = list(adapter.get(*linked).values())
        found = tuple(x for a in told for x in a.found)
        answer = Answer(Said.ALL if found else told[0].said, found, why="" if found else told[0].why)
    return Bench(lambda _: adapter, {"before": tuple(Thing(x.id, x.type, None) for x in answer.found)}, types), answer


def run(bench: Bench, names: list[str]) -> int:
    """Print a line for each check as it ends, then how many hold, fail and are skipped. Returns how many fail."""
    try:
        bench.at("before")
    except Fails as e:
        print("\n".join(["  No check can start.", *_told(e)]))
        return 1
    count, seen = {"hold": 0, "fail": 0, "skipped": 0}, set()
    for name in names:
        says = CHECKS[name].says
        try:
            why = hold(name, bench)
        except Fails as e:
            count["fail"] += 1
            print(f"  fails    {says}" + (", as above" if str(e) in seen else "\n" + "\n".join(_told(e))), flush=True)
            seen.add(str(e))
            continue
        count["skipped" if why else "hold"] += 1
        print(f"  skipped  {says}: {_ended(why)}" if why else f"  holds    {says}", flush=True)
    print(f"{', '.join(f'{n} {what}' for what, n in count.items())}.")
    return count["fail"]


def _told(e: Fails) -> list[str]:
    return [f"           {e.got[:1].upper()}{_ended(e.got[1:])}", f"           To mend it: {e.do[:1].lower()}{_ended(e.do[1:])}"]


def _ended(text: str) -> str:
    """One line with its full stop. A system's own words may be in it."""
    return one_line(text).rstrip(". ") + "."


def main(argv: list[str]) -> int:
    from . import cli  # cli runs this module, so it is read only here

    parser = argparse.ArgumentParser(prog="substrate try", description="Hold an adapter to what every adapter must do, on its saved answers, and write down that it did.")
    parser.add_argument("name", nargs="?", help="the adapter's name, or its file (default: each one the manifest names)")
    parser.add_argument("--live", action="store_true", help="then ask the system itself too, with the keys set here. It only asks")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = (args.manifest or root / ".substrate" / "manifest.md").resolve()
    report = cli.check(root, manifest) if manifest.is_file() else None
    if report is None or report.manifest is None:
        print(f"substrate try: no manifest at {manifest} that loads", file=sys.stderr)
        return 2
    named = {s.path: s for s in systems.typed(report.kinds, report.instances) if systems.named(report.manifest, s)}
    if args.name is None and args.live:
        print("substrate try: `--live` asks a system itself, so name the one adapter to ask through", file=sys.stderr)
        return 2
    if args.name is None and not named:
        print("The manifest names no adapter with a program, so nothing was started.")
        return 0
    chosen = [s for _, s in sorted(named.items()) if args.name in (None, s.path) or key(s.name) == key(args.name)]
    if not chosen:
        print("substrate try: " + unnamed(root, manifest, report, args.name), file=sys.stderr)
        return 2
    ends = []
    for n, system in enumerate(chosen):
        print("\n" * (n > 0), end="", flush=True)
        ends.append(_saved(system, root, manifest, report, named))
        if args.name is None or ends[-1] == 2:
            continue
        if args.live:
            ends.append(_live(system, sorted({it.id for _, it in report.heard.linked(report.instances) if it.system and it.system.name == system.name})))
        else:
            keys = f", with {' and '.join(system.keys)} set" if system.keys else ""
            print(f"The system itself was not asked. `--live` asks it too{keys}.")
    return max(ends)


def _saved(system: System, root: Path, manifest: Path, report, named: Collection[str]) -> int:
    """Try one adapter on its saved answers and write down that it holds: 0, 1 when something fails, and 2 when a fault in its file kept it from starting."""
    record = display(beside(manifest, "tested.json"), root)
    faults = [v for v in report.violations if v.file == record or v.file == system.path and v.rule_id != "adapter-untried"]
    if faults:
        print("\n".join([f"substrate try: {system.name}: nothing was started, since there is something to mend first", *(f"  {v.file}: {v.message}. Fix: {v.fix_hint}." for v in faults)]), file=sys.stderr)
        return 2
    print(f"{system.name}, on its saved answers in {display(system.folder, root)}/saved/")
    files = systems.hashes(root, system)  # before the run, which may write files of its own
    with on_saved(system) as bench:
        failed = run(bench, _names(system))
    book = parts.Book.beside(manifest)
    kept = {path: row for path, row in book.adapters.items() if path in named and path != system.path}
    if not failed:
        kept[system.path] = {"on": date.today().isoformat(), "files": files}
    if kept != book.adapters:
        book.adapters = kept
        book.save()
    print("Nothing is written down, and `check` refuses this adapter until nothing fails." if failed else f"Written down in {record}. Commit it with the adapter.")
    return 1 if failed else 0


def _live(system: System, linked: Collection[str]) -> int:
    """Ask the system itself through it, and write nothing down."""
    print(f"\n{system.name}, on the system itself")
    lists = "list" in system.abilities
    if not lists and not linked:
        print("  It has no list, and no file of a type links to a thing of its, so nothing was asked. Link to one, then ask again.")
        return 0
    bench, told = on_live(system, linked)
    print(f"  Asked {'for its list' if lists else 'about what the files link to'}, {_ended(_shown(told))}")
    if told.said is Said.NOT_KNOWN:
        print("  So nothing more was asked of it.")
        return 1
    names = _names(system)
    wrong = run(bench, [n for n in names if CHECKS[n].live])
    print(f"The other {sum(not CHECKS[n].live for n in names)} need a system that changes, is empty or does not answer, so they ran on the saved answers alone." + " No agent was started, told anything or stopped." * _can_act(system))
    return 1 if wrong else 0


def _can_act(system: System) -> bool:
    return not system.abilities.keys().isdisjoint(ACTS)


def _names(system: System) -> list[str]:
    """The checks that are for it: those of acts only for one that acts."""
    return [n for n, c in CHECKS.items() if _can_act(system) or not c.acts]


def unnamed(root: Path, manifest: Path, report, name: str) -> str:
    """Why there is no such adapter to run, and the row that names it where its file is there."""
    file = next((i.path for i in report.instances if i.fields.get("abilities") and key(i.id) == key(name)), None) or display(manifest.parent / "adapters" / f"{name}.md", root)
    if not (root / file).is_file():
        return f"no adapter is called `{name}`, and there is no {file}"
    registered = "" if systems.KIND in report.manifest.kinds else f", and `| {systems.KIND} | kinds/{systems.KIND}.md |` to `## Kinds`"
    return f"{display(manifest, root)} does not name {file}, so it never runs. Add this row at the top of `## Collections`{registered}:\n| {file} | {systems.KIND} |"
