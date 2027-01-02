"""`substrate hear [NAME]`: ask other systems what is there, write down what each said, and say what changed and what that sets off.

    hear                         every adapter the manifest names that has `links`, or that a row binds a type to
    hear jira                    one of them
    hear --event FILE            what an event would set off, real or made up. It asks nobody and writes nothing down
    hear --event FILE --live     the event is real: ask its system about that one thing, and write down what it says

It asks each system once about everything the files link to. Of a type that a row binds to the system, such as
`| jira:issue | jira-issue |`, it asks for all there is: what changed since the last time where the adapter can tell, and
else the whole list, which is compared with the last one. What it is told goes into `.substrate/heard/`, which git
ignores (heard.py). `check`, `parts`, `changed` and `plan` read it there and ask nobody. So this runs when a person or a
job runs it, and nothing here runs by itself.

It prints each change and what that sets off, in the words of `changed` and from the same hooks and subscriptions. It is
told once, since only what differs from what was written down is a change, whoever announced it and however often. It is
written down only after it was printed, so a run that is cut short tells it again.

An event is one JSON object, or several, a line each, in the form an adapter's `changes` prints. Its `source` names the
adapter, `subject` is the thing's id or link, and `data` holds what the thing is now in the names a thing has, with
`before` for what it was. An event never goes into `.substrate/heard/` itself. With `--live` only the system's own answer
does, so one that somebody made up changes nothing.

An adapter starts only when `check` has nothing against it: a run with real keys is no place to try a program. It exits 1
when a thing got no answer, and 2 when it cannot run.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from . import steps
from .adapter import Answer, Item, Said, one_line
from .bind import beside, display
from .changed import Change, Next, Seen, State, follows, lost, outside, told
from .heard import Heard, Outside, Record, Told, now, row
from .model import Kind
from .program import Program
from .systems import System
from .try_adapter import unnamed
from .validate import key

WHAT = {"type": str, "state": str, "version": str, "changed": str, "link": str, "text": str, "fields": dict}  # what an event's `data` may say of its thing, in the names a thing has
WORDS = ("new", "edited", "gone", "moved")  # the types of an event. Any other is the system's own word for an edit


class Unread(Exception):
    """An event cannot be read, and why."""


@dataclass
class Asked:
    """What one system told this time, or would have."""

    record: Record  # all that is known of it now
    kept: Record  # what of that is written down
    answers: dict[str, Answer[Item]] = field(default_factory=dict)  # by the id of each thing it was asked about or told of
    lines: list[str] = field(default_factory=list)  # how much it told, and why it did not tell more
    silent: bool = False  # whether it left something out


@dataclass(frozen=True)
class Given:
    """One event somebody handed over, with whose it is."""

    system: System
    id: str
    type: str
    now: Mapping[str, object]  # what the thing is, as far as the event says
    before: Mapping[str, object]  # and what it was
    was: str = ""  # the id it had, for one that moved


def main(argv: list[str]) -> int:
    from . import cli  # cli runs this module, so it is read only here

    parser = argparse.ArgumentParser(prog="substrate hear", description="Ask the systems the manifest names what is there, write down what each said, and say what changed and what that sets off.")
    parser.add_argument("name", nargs="?", help="one adapter, by its name or its file (default: each that has `links` or a type bound to it)")
    parser.add_argument("--event", metavar="FILE", help="say what the events in this file would set off, real or made up, and ask nobody. `-` reads them from standard input")
    parser.add_argument("--live", action="store_true", help="with --event: ask the system itself about the thing, and write down what it says")
    parser.add_argument("--json", action="store_true", help="print it as JSON, with an event for each change that --event takes again")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = (args.manifest or root / ".substrate" / "manifest.md").resolve()

    def no(why: str) -> int:
        print(f"substrate hear: {why}", file=sys.stderr)
        return 2

    if args.live and not args.event:
        return no("`--live` goes with `--event`. Without an event, each system is asked anyway")
    report = cli.check(root, manifest) if manifest.is_file() else None
    if report is None or report.manifest is None:
        return no(f"no manifest at {manifest} that loads")
    before: Heard = report.heard
    chosen = [s for s in before.systems if args.name in (None, s.path) or key(s.name) == key(args.name)]
    if args.name and not chosen:
        known = next((s for s in before.named if key(s.name) == key(args.name)), None)
        return no(f"{known.path} has no `links`, so no link is its own, and no row binds a type to it" if known else unnamed(root, manifest, report, args.name))
    if not chosen:
        if args.json:
            print(json.dumps({"changes": [], "next": [], "events": []}))
        print("No adapter the manifest names holds links or has a type bound to it, so nothing was asked." + _spare(before, report), file=sys.stderr if args.json else sys.stdout)
        return 0
    when = now()
    linked: dict[str, dict[str, Outside]] = {}
    for _, it in before.linked(report.instances):
        linked.setdefault(it.system.name, {}).setdefault(it.id, it)
    try:
        given = _events(args.event, before, chosen, bool(args.name)) if args.event else []
    except Unread as e:
        return no(str(e))
    asked: dict[str, Asked] = {}
    played = bool(given) and not args.live
    if played:
        found = _played(before, given, linked, when, asked)
    else:
        for s in chosen:
            mine = [g.id for g in given if g.system is s]
            if given and not mine:
                continue
            wrong = faults(s, report, display(beside(manifest, "tested.json"), root))
            asked[s.name] = Asked(before.record(s), before.record(s), lines=wrong, silent=True) if wrong else _ask(s, before, linked.get(s.name, {}), when, mine)
        found = [seen for s in chosen if s.name in asked for seen in _found(s, before, asked[s.name], linked.get(s.name, {}))]
    after = before.having({name: a.record for name, a in asked.items()})
    then = cli.check(root, manifest, told=after)
    moved = {seen.change.path for seen in found}
    waits, waited = _plans(then, before, after, moved)
    sets_off = list(dict.fromkeys([*follows(State(root, manifest, then), [seen for seen in found if seen.outside.kind]), *waits, *lost(then, moved, waited)]))
    acts = {n.path for n in sets_off}
    found = [seen for seen in found if not seen.outside.kind or seen.outside.told.change or seen.change.path in acts]  # one of a type here that was heard of for the first time is no change, and may still end a wait
    changes = [seen.change for seen in found]
    lines = [line for a in asked.values() for line in a.lines]
    if args.json:
        print(json.dumps({"changes": [asdict(c) for c in changes], "next": [asdict(n) for n in sets_off], "events": [_event(seen) for seen in found if seen.outside.told.change]}, indent=2, ensure_ascii=False), flush=True)
        print("".join(f"{line}\n" for line in lines), end="", file=sys.stderr)
    else:
        lines += ["This is what it would set off. Nobody was asked, and nothing is written down."] * played
        lines += told(changes, sets_off, {c.path for c in changes}) if found else ["Nothing changed."]
        lines += [f"{n.message}." for n in then.notes if n not in report.notes and not played]
        print("\n".join(lines), flush=True)
    for s in chosen:
        if s.name in asked and asked[s.name].kept is not before.record(s):  # which it is for one that was not asked, and for an event that is only played
            before.having({s.name: asked[s.name].kept}).save(s)
    return 1 if any(a.silent for a in asked.values()) else 0


def _spare(heard: Heard, report) -> str:
    """Which adapter beside the manifest would have links that are here, if the manifest named it."""
    others = Heard(report.manifest.path, heard.others())
    count: dict[str, set[str]] = {}
    for _, it in others.linked(report.instances):
        count.setdefault(it.system.name, set()).add(it.id)
    return "".join(f" {s.path} holds {len(count[s.name])} that {'is' if len(count[s.name]) == 1 else 'are'} here: add the row `{row(s)}` at the top of `## Collections`." for s in others.systems if s.name in count)


def faults(s: System, report, record: str) -> list[str]:
    """Why an adapter is not run: what `check` has against it, and how to mend each."""
    folder = s.path.removesuffix(".md") + "/"
    wrong = [v for v in report.violations if v.file in (s.path, record) or v.file.startswith(folder)]
    return [f"{s.name}: not asked, since there is something to mend first.", *(f"  {v.file}: {v.message}. Fix: {v.fix_hint}." for v in wrong)] if wrong else []


# ---------------------------------------------------------------- what the systems say


@dataclass
class Word:
    """What a system tells by itself of the types bound to it, and what is left to ask about."""

    ask: Iterable[str]  # the ids to ask about, one answer each
    next: str
    listed: tuple[str, ...]
    stay: set[str]  # the ids that stay written down, whether a file links to them or not
    rest: Answer[Item]  # what is known of an id where the adapter has no `get`
    answers: dict[str, Answer[Item]] = field(default_factory=dict)  # by the id of each thing it told all about
    fresh: set[str] = field(default_factory=set)  # the ids it told of, so that one nobody heard of is new
    line: str = ""
    whole: bool = True


def _ask(s: System, before: Heard, about: Mapping[str, Outside], when: str, mine: list[str]) -> Asked:
    """Ask one system about all that is its own here: `about`, what the files link to, and each type a row binds to it.
    `mine`, when an event named them, are the only ids to ask about where the adapter has `get`."""
    system, old, types = Program(s), before.record(s), before.types(s)
    get = system.get if "get" in system.can() else None
    linked = dict.fromkeys(mine if mine and get else [*mine, *about, *_near(s, before, about)])
    word = None
    if types and not (mine and get):
        word = _since(s, system, old, types, linked) or _listed(s, system, old, types, linked)
    word = word or Word(linked, old.next, old.listed, {*old.things, *mine}, Answer(Said.NOT_KNOWN, why=f"{s.name} has no `get`"))
    word.fresh |= {*mine}
    asked = get(*word.ask) if get else dict.fromkeys(word.ask, word.rest)
    if get and not mine:
        further = _near(s, before.having({s.name: _record(old, word.answers | asked, word, when)}), about)
        asked |= get(*dict.fromkeys(i for i in further if i not in old.things and i not in word.answers and i not in asked))
    record, silent = _record(old, word.answers | asked, word, when), {i: a for i, a in asked.items() if not a.found and a.said is not Said.NOT_THERE}
    if silent.keys() & word.fresh:
        record = replace(record, next=old.next)  # so that the next time tells of that change again
    lines = [word.line] * bool(word.line)
    if asked:
        lines.append(f"{s.name}: asked about {_many(len(asked), 'thing')}, and told of {len(asked) - len(silent)}.")
    elif not types:
        lines.append(f"{s.name}: nothing here links to it.")
    why: dict[str, list[str]] = {}
    for i, a in silent.items():
        why.setdefault(one_line(a.why).rstrip(". "), []).append((about.get(i) or before.thing(s, i)).link)
    lines += [f"  No answer about {links[0]}{f' and {len(links) - 1} more' * (len(links) > 1)}: {reason}." for reason, links in why.items()]
    first = [i for i in mine if not old.things.get(i, Told()).at and record.things[i].at and not record.things[i].change]
    lines += [f"  Nobody asked about {before.having({s.name: record}).thing(s, i).link} before, so there is nothing to compare it with." for i in first]
    keep = {*about, *_near(s, before.having({s.name: record}), about)}
    kept = {i: t for i, t in record.things.items() if i in keep or types and (i in word.stay and not t.gone or t.heard == when)}
    return Asked(record, replace(record, things=kept), word.answers | asked, lines, bool(silent) or not word.whole)


def _since(s: System, system: Program, old: Record, types: tuple[str, ...], linked: Iterable[str]) -> Word | None:
    """What changed since the last time, where the system keeps count. None when it does not, or cannot tell all of it."""
    if not old.next or not {"changes", "get"} <= system.can() or not set(types) <= set(old.listed) & set(s.abilities["changes"].of):
        return None
    answer = system.changes(old.next)
    if answer.said is not Said.ALL:
        return None
    moved = dict.fromkeys(i for e in answer.found for i in (e.subject, e.data.get("was")) if isinstance(i, str) and i)
    known = {i for i, t in old.things.items() if t.at and t.type in types and not t.tried and not t.gone}
    line = f"{s.name}: told of {_many(len(moved), 'thing')} that changed since the last time."
    return Word(dict.fromkeys([*moved, *(i for i in linked if i not in known)]), answer.next or old.next, old.listed, set(old.things), answer, fresh=set(moved), line=line)


def _listed(s: System, system: Program, old: Record, types: tuple[str, ...], linked: Iterable[str]) -> Word | None:
    """All there is now of each type, to compare with what there was. None when the system cannot list them."""
    of = tuple(t for t in types if "list" in system.can() and t in s.abilities["list"].of)
    if not of:
        return None
    answer = system.list(*of)
    answers = {x.id: Answer(Said.ALL, (x,)) for x in answer.found if x.type in of}
    count = f"{s.name}: listed {_many(len(answers), 'thing')}, which is"
    if answer.said is not Said.ALL:
        why = one_line(answer.why).rstrip(". ")
        return Word([i for i in linked if i not in answers], old.next, old.listed, {*old.things, *answers}, Answer(Said.NOT_KNOWN, why=answer.why), answers, {*answers}, f"{count} not all there is: {why}." if answers else f"{s.name}: gave no list: {why}.", False)
    left = (i for i, t in old.things.items() if t.type in of and not t.gone)  # each that is not in the list may be gone, or may be there and no longer listed
    first = "" if set(of) <= set(old.listed) else " It was asked for the first time, so none of them counts as a change."
    return Word(dict.fromkeys(i for i in [*linked, *left] if i not in answers), answer.next, of, {*answers}, Answer(Said.NOT_THERE), answers, {*answers}, f"{count} all there is.{first}")


def _many(n: int, what: str) -> str:
    return f"{n} {what}{'s' * (n != 1)}"


def _record(old: Record, answers: Mapping[str, Answer[Item]], word: Word, when: str) -> Record:
    """What is known once a system gave these answers. A thing it told of that nobody heard of is new, where all the others of its type were known."""
    def then(i: str, a: Answer[Item]) -> Told:
        return old.things.get(i, Told()).then(a, when, i in word.fresh and bool(a.found) and a.found[0].type in old.listed)

    return Record({**old.things, **{i: then(i, a) for i, a in answers.items()}}, word.next, word.listed)


def _near(s: System, heard: Heard, about: Iterable[str]) -> list[str]:
    """The ids that the things in `about` name in a link field of their type, so that what a file links to says what it waits for."""
    there = (heard.thing(s, i) for i in about)
    return [x.id for it in there if it.kind and not it.told.gone for x in heard.names(heard.instance(it)) if x.system.name == s.name]


def _found(s: System, before: Heard, asked: Asked, about: Mapping[str, Outside]) -> Iterator[Seen]:
    """Each thing that is another than it was last heard to be: one of a type here in anything it says, and any other in its state."""
    after = before.having({s.name: asked.record})
    for i in asked.answers:
        it, was = after.thing(s, i, about[i].link if i in about else ""), before.told(s).get(i, Told())
        if seen := _seen(it, was, after.kinds, bool(it.told.change) and not it.told.same(was), i in about):
            yield seen


def _seen(it: Outside, was: Told, kinds: Mapping[str, Kind], news: bool, linked: bool) -> Seen | None:
    def state(t: Told) -> str:
        return "gone" if t.gone else t.state or "there" if t.at else "not checked"

    if it.kind and news:
        return outside(it, kinds)
    if linked and state(was) != state(it.told):
        return Seen(Change(it.path, it.kind or it.told.type or was.type or "link", f"{state(was)} -> {state(it.told)}"), "", outside=it)
    return None


def _plans(report, before: Heard, after: Heard, moved: set[str]) -> tuple[list[Next], set[tuple[str, str]]]:
    """What the things in `moved`, by path, set off in the plans that run, and each plan with a thing it waits for in vain."""
    out, waited = [], set()
    for i in report.instances:
        kind = report.kinds.get(i.kind)
        if not kind or steps.RULE not in kind.rules or i.fields.get("status") not in steps.RUNS:
            continue
        plan = steps.read(i.prose)
        if there := steps.running(i.file):  # the run writes there how far it is
            try:
                runs = steps.Plan(there[1])
            except (steps.CannotRun, steps.Refused):
                continue
            plan = runs.steps if runs.status in steps.RUNS else []
        was, is_ = steps.order(plan, before.look), steps.order(plan, after.look)
        for s in plan:
            mine = [it for link in s.links if (it := after.find(link)).path in moved]
            if is_[s.id][0] == "ready" != was[s.id][0] and mine:
                out.append(Next(mine[-1].path, f"PR {s.id} of `{i.path}` may start", f"run `python3 .substrate/substrate plan next {i.path}`"))
            for it in mine if is_[s.id][0] == "waiting" else ():
                if it.means in ("given up", "gone"):
                    waited.add((i.path, it.path))
                    out.append(Next(it.path, f"PR {s.id} of `{i.path}` waits for it, and it {'will not be done' if it.means == 'given up' else 'is not there'}", "change its `Depends on:` line, or drop the PR"))
    return out, waited


# ---------------------------------------------------------------- events that somebody hands over


def _events(file: str, heard: Heard, chosen: list[System], named: bool) -> list[Given]:
    """The events in a file, or on standard input: one JSON object, a list of them, one a line, or what `hear --json` printed."""
    try:
        text = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unread(f"cannot read {file}: {e.strerror if isinstance(e, OSError) else e.reason}") from None
    try:
        rows = json.loads(text)
        rows = rows if isinstance(rows, list) else rows["events"] if isinstance(rows, dict) and isinstance(rows.get("events"), list) else [rows]
    except ValueError:
        try:
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        except ValueError as e:
            raise Unread(f"{file} holds no JSON: {e}") from None
    rows = [r for r in rows if not (isinstance(r, dict) and "said" in r and "subject" not in r)]  # the last line of what `changes` prints
    if not rows:
        raise Unread(f"{file} holds no event")
    return [_given(r, f"event {n} of {file}", heard, chosen, named) for n, r in enumerate(rows, 1)]


def _given(r: object, at: str, heard: Heard, chosen: list[System], named: bool) -> Given:
    """One event, read. Raises Unread for what it cannot mean."""
    form = '{"source": "jira", "type": "edited", "subject": "SHOP-4", "data": {"state": "Done"}}'
    if not isinstance(r, dict) or not isinstance(subject := r.get("subject"), str) or not subject:
        raise Unread(f"{at} has no `subject`, the id or the link of the thing that changed. An event reads like `{form}`")
    source = r.get("source") or (chosen[0].name if named else "")
    it = heard.find(subject) if "://" in subject else None
    system = next((s for s in chosen if key(s.name) == key(str(source))), None) if source else it.system if it else None
    if system is None:
        raise Unread(f"{at} {f'comes from `{one_line(str(source), 80)}`' if source else 'does not say whose it is'}. Write one of these as its `source`: {', '.join(s.name for s in chosen)}")
    if it and it.system is not system:
        raise Unread(f"{at} names {one_line(subject)}, which is no link of {system.name}")
    data = r.get("data") or {}
    before = data.get("before") or {} if isinstance(data, dict) else {}
    type_, was = r.get("type") or "edited", data.get("was", "") if isinstance(data, dict) else ""
    if not isinstance(data, dict) or not isinstance(before, dict) or not isinstance(type_, str) or not isinstance(was, str):
        raise Unread(f"{at} is in another form. An event reads like `{form}`")
    for part, values in (("data", {k: v for k, v in data.items() if k not in ("before", "was")}), ("before", before)):
        for name, value in values.items():
            if name not in WHAT:
                raise Unread(f"{at} has `{one_line(name, 80)}` in `{part}`, which no thing has. Use {', '.join(WHAT)}, and put anything else under `fields`")
            if not isinstance(value, WHAT[name]):
                raise Unread(f"{at} has {json.dumps(value)[:40]} for `{name}` in `{part}`, which is not {'an object' if WHAT[name] is dict else 'a text'}")
    return Given(system, it.id if it else heard.exact(system, subject), type_, {k: v for k, v in data.items() if k in WHAT}, before, heard.exact(system, was) if was else "")


def _played(before: Heard, given: list[Given], linked: Mapping[str, Mapping[str, Outside]], when: str, asked: dict[str, Asked]) -> list[Seen]:
    """What each event says changed, on top of what was last heard. It fills `asked` with what would then be known, and writes nothing."""
    found: list[Seen] = []
    for g in given:
        s = g.system
        mine = asked.setdefault(s.name, Asked(before.record(s), before.record(s)))
        types, things = before.types(s), dict(mine.record.things)
        held = things.get(g.was or g.id, Told())
        was = _with(held, g.before, when) if g.before or held.at else held
        was = was if was.type or len(types) != 1 else replace(was, type=types[0])
        type_ = g.type if g.type in WORDS else "edited"
        if g.was and type_ == "moved":
            things[g.was] = replace(was, gone=True, state="", change="gone", was=was.state, heard=when, at=when)
            found += _one(before, s, g.was, things, was, linked)
            was = replace(was, link="")
        is_ = replace(was, gone=True, state="", at=when) if type_ == "gone" else _with(was, g.now, when)
        things[g.id] = replace(is_, change="new" if type_ == "moved" else type_, was=was.state, heard=when, tried="", why="")
        found += _one(before, s, g.id, things, was, linked)
        mine.record = replace(mine.record, things=things)
    return found


def _one(before: Heard, s: System, id: str, things: Mapping[str, Told], was: Told, linked: Mapping[str, Mapping[str, Outside]]) -> list[Seen]:
    there = before.having({s.name: Record(things)})
    about = linked.get(s.name, {})
    seen = _seen(there.thing(s, id, about[id].link if id in about else ""), was, before.kinds, True, True)
    return [seen] if seen else []


def _with(t: Told, parts: Mapping[str, object], when: str) -> Told:
    """What is known of a thing, with what an event says of it. Its `fields` say only what differs."""
    said = {**{"type": t.type, "state": t.state, "version": t.version, "link": t.link, "text": t.title}, **{k: v for k, v in parts.items() if k != "changed"}}
    said["fields"] = {**t.fields, **parts.get("fields", {})}
    return Told.item(Item("", **said), when)


def _event(seen: Seen) -> dict[str, object]:
    """A change as an event that `--event` takes: what the thing is, and the state it was in."""
    it, t = seen.outside, seen.outside.told
    data = {"type": t.type, "state": t.state, "version": t.version, "link": t.link, "text": t.title, "fields": dict(t.fields)}
    return {"id": f"{it.id}@{t.version or t.heard}", "source": it.system.name, "type": t.change, "subject": it.id, "time": t.heard, "data": {**{k: v for k, v in data.items() if v}, **({"before": {"state": t.was}} if t.was else {})}}
