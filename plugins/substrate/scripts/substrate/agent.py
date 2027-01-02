"""`substrate agent`: start an agent, send it a prompt, stop it, and say how each one is, whichever harness it is in.

    agent start job.md           an agent here, with the text of job.md as its first prompt
    agent                        each agent that was started here, and how it is now
    agent ID                     one of them
    agent send ID more.md        another prompt, for an agent that has ended its turn
    agent start --for PLAN job.md    the same, and what it works for
    agent stop ID                the end of what it is doing, and of each agent that it started
    agent stop PLAN              the end of each agent that works for it. `agent PLAN` shows them

A run is no thing of its own. Each agent's record links to what started it and to what it works for, as a Kubernetes
object names its owner, and a run is all that those links lead to. `by` is the session in which somebody typed `start`. The
adapter says which variable holds that, and the harness says the same id of an agent, so an agent that starts another is
known with nobody saying so.

A stop goes to the owner first, since one at work may start more, and reads the records again after each until no agent is
left. One that its harness has no more has stopped.

The text comes from a file or from standard input. It is never an argument, since every user of the machine can read
those. Which harness it is, the manifest says: an adapter with these abilities and a row of its own (systems.py).

Each act prints a receipt (adapter.Receipt): `delivered`, `queued`, `refused`, `cannot` or `not known`. It runs once.
Nothing sends a text again by itself, whatever the receipt says. `cannot` comes with what whoever asked can do in its
place, for an agent that can call a tool where no program can reach.

An agent is written down before it is started, so that one whose start gave no answer is found again by its name:

    .substrate/agents/agent-1a2b3c4d.json       in the main work tree, so that it outlives a linked one
    .substrate/agents/agent-1a2b3c4d-x1.txt     in the folder where it works, each text it was given

Git ignores both folders, and only this user can open them. They hold what an agent was given, where
`.substrate/heard/` holds what can be asked for again.

The first line of its first prompt names `worker.md`, the operator's rules, where the repository has the workflow library.

It starts an agent only when a person or an agent types the command: no check, hook or event does. The agent gets the
permissions that one started there by hand would get. It exits 0 when the harness took the act, 1 when it did not or
nobody knows, and 2 when nothing was asked of it.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import git, steps, systems, validate
from .adapter import ACTS, Answer, Item, Receipt, Said, Sent, one_line
from .bind import beside, display
from .hear import faults
from .heard import ago, now, row, since
from .program import Program
from .systems import System
from .try_adapter import unnamed
from .validate import key

FOLDER = ".substrate/agents"
ME = "python3 .substrate/substrate agent"
TYPED = f"Name a file that holds the text, or send it on standard input, as in `{ME} {{act}} < job.md`. It is no argument, since every user of this machine can read those"
CUT = Receipt(Sent.NOT_KNOWN, why="the command that asked for it did not end")


class No(Exception):
    """Nothing was asked of any harness, and why."""


@dataclass
class Agent:
    """One agent that was started here."""

    name: str  # what it is called here, and the name its harness was given
    adapter: str
    at: str  # the folder it works in
    title: str  # how its first prompt begins
    started: str  # in UTC
    ids: list[str] = field(default_factory=list)  # its harness's own, the last one now. A harness may go on with a copy
    sessions: list[str] = field(default_factory=list)  # what the variable that its adapter names holds in it, for each of those
    by: str = ""  # what that variable held where somebody typed its start. Empty for a person at a terminal
    serves: str = ""  # the file it works for, such as a plan, from the root
    link: str = ""
    tree: str = ""  # the folder that its harness moved it to, when that is another
    last: dict[str, str] = field(default_factory=dict)  # the last act: what it was, when, and its receipt

    @property
    def id(self) -> str:
        return self.ids[-1] if self.ids else ""

    @property
    def names(self) -> tuple[str, ...]:
        return (self.name, *self.ids, *self.sessions)

    def after(self, act: str, receipt: Receipt) -> None:
        """Take down what came of an act. CUT stands there first, for a command that does not live to hear it."""
        self.last = {"act": act, "at": now(), "said": receipt.said.value, "why": receipt.why}
        if receipt.agent:
            self.saw(receipt.agent)

    def saw(self, item: Item) -> None:
        self.link = item.link or self.link
        if (folder := str(item.extra.get("folder") or "")) not in ("", self.at):
            self.tree = folder
        if item.id != self.id:
            self.ids.append(item.id)
        if (session := str(item.extra.get("session") or "")) not in ("", *self.sessions):
            self.sessions.append(session)


class Book:
    """The agents that were started in a repository, a file each, so that two starts at once lose neither."""

    def __init__(self, root: Path) -> None:
        self.folder = _main(root) / FOLDER

    def all(self) -> list[Agent]:
        found = []
        for file in self.folder.glob("*.json"):
            try:
                found.append(Agent(**json.loads(file.read_text(encoding="utf-8"))))
            except (OSError, ValueError, TypeError):  # one that somebody edited
                print(f"substrate agent: {file} does not read, so it is left out", file=sys.stderr)
        return sorted(found, key=lambda a: a.started)

    def find(self, name: str) -> Agent:
        all_ = self.all()
        if found := next((a for a in all_ if name in a.names), None):
            return found
        raise No(f"no agent that was started here is called `{one_line(name)}`. " + (f"`{ME}` lists them" if all_ else "None was started here"))

    def run(self, what: str, file: str) -> list[Agent]:
        """The agent called `what`, or each that the session `what` started or that works for `file`. Then each that one
        of these started, after the one that did."""
        all_ = self.all()
        found = [a for a in all_ if what in a.names] or [a for a in all_ if what == a.by or file == a.serves] or [self.find(what)]
        for a in found:  # it grows on the way
            found += [b for b in all_ if b.by in a.names and b not in found]
        return found

    def file(self, agent: Agent) -> Path:
        return self.folder / f"{agent.name}.json"

    def keep(self, agent: Agent) -> None:
        """Write one down, whole or not at all."""
        part = private(self.folder, f"{agent.name}-", ".part", json.dumps(asdict(agent), indent=1, ensure_ascii=False) + "\n")
        os.replace(part, self.file(agent))


def _main(root: Path) -> Path:
    """The same folder in the repository's main work tree, which is still there when a linked one is gone."""
    common = (root / git.line(root, "rev-parse", "--git-common-dir", refused="")).resolve()
    return common.parent / git.line(root, "rev-parse", "--show-prefix") if common.name == ".git" else root


def private(folder: Path, prefix: str, suffix: str, text: str) -> Path:
    """A new file that only this user can read, in a folder that git is told to ignore."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (ignore := folder / ".gitignore").is_file():
        ignore.write_text("# The agents that `substrate agent` started from here, and what each was told.\n*\n", encoding="utf-8")
    handle, name = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=folder)
    with open(handle, "w", encoding="utf-8") as out:
        out.write(text)
    return Path(name)


def kickoff(root: Path, text: str) -> str:
    """The first prompt of an agent: the operator's rules on its first line, where there are any, and then the text."""
    rules = validate.find(root, validate.OPERATOR)
    first = validate.hand_on(root, rules) if rules else ""
    return text if not first or text.startswith(first) else f"{first}\n\n{text}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="substrate agent", description="Start an agent, send it a prompt, stop it, and say how each one is, whichever harness it is in.", usage="substrate agent [ID | PLAN] | start [FILE] [--for PLAN] [--with ADAPTER] | send ID [FILE] | stop ID | stop PLAN  [--json] [--root ROOT] [--manifest MANIFEST]")
    parser.add_argument("words", nargs="*", metavar="start | send | stop | ID", help="what to do. With none, or with an agent's id or a plan alone, say how each is. `stop` takes all that it started along. FILE holds the text, and is standard input when left out")
    parser.add_argument("--with", dest="adapter", metavar="ADAPTER", help="with start: the adapter of the harness to start it in (default: the one that the manifest names and that can)")
    parser.add_argument("--for", dest="serves", metavar="PLAN", help="with start: the file it works for, such as a plan, so that `stop PLAN` finds it")
    parser.add_argument("--json", action="store_true", help="print it as JSON")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    args = parser.parse_intermixed_args(argv)
    act, *rest = args.words if args.words[:1] and args.words[0] in ACTS else ("", *args.words)
    most = {"": 1, "start": 1, "send": 2, "stop": 1}[act]
    try:
        if len(rest) > most or act in ("send", "stop") and not rest:
            raise No(f"`{act}` takes the id of an agent" + (f". {TYPED.format(act='send ID')}" if act == "send" else "") if act in ("send", "stop") else TYPED.format(act="start") if act else "name one agent, or none for all of them")
        if args.adapter and act != "start":
            raise No("`--with` goes with `start`. Any other agent is where it was started")
        if args.serves and act != "start":
            raise No(f"`--for` goes with `start`. `{ME} {act or 'stop'} {args.serves}` takes the file as it is")
        desk = Desk(args.root.resolve(), args.manifest, args.json)
        if act == "start":
            return desk.start(args.adapter, _text("start", rest), args.serves)
        if act == "stop":
            return desk.stop(rest[0])
        return desk.send(rest[0], _text("send ID", rest[1:])) if act else desk.tell(rest)
    except No as e:
        print(f"substrate agent: {e}.", file=sys.stderr)
        return 2


def _text(act: str, file: list[str]) -> str:
    """The text for an agent. Raises No when there is none."""
    try:
        if file and file[0] != "-":
            text = Path(file[0]).read_text(encoding="utf-8")
        elif sys.stdin.isatty():
            raise No(TYPED.format(act=act))
        else:
            text = sys.stdin.buffer.read().decode("utf-8")
    except OSError as e:
        raise No(f"`{one_line(file[0], 60)}` is no file to read: {e.strerror}. {TYPED.format(act=act)}") from None
    except UnicodeDecodeError:
        raise No("the text is no UTF-8") from None
    if not text.strip():
        raise No("the text is empty")
    return text


class Desk:
    """What one repository's manifest lets a command do with agents."""

    def __init__(self, root: Path, manifest: Path | None, as_json: bool) -> None:
        from . import cli  # cli runs this module, so it is read only here

        self.root, self.as_json, self.manifest = root, as_json, (manifest or root / ".substrate" / "manifest.md").resolve()
        self.report = cli.check(root, self.manifest) if self.manifest.is_file() else None
        if self.report is None or self.report.manifest is None:
            raise No(f"no manifest at {self.manifest} that loads")
        self.book, self.named = Book(root), self.report.heard.named

    def start(self, adapter: str | None, text: str, serves: str | None) -> int:
        if serves and not (self.root / (serves := self._file(serves))).is_file():
            raise No(f"`{one_line(serves)}` is no file of this repository, so nothing can work for it")
        system = self._which(adapter)
        if "start" not in system.abilities:
            return self._say("start", None, Program(system).start("", "", "", ""))
        program = self._ready(system)
        agent = Agent(f"agent-{secrets.token_hex(4)}", system.name, str(self.root), one_line(next(line for line in text.splitlines() if line.strip()), 80), now(), by=self._here(), serves=serves or "")
        agent.after("start", CUT)
        told = kickoff(self.root, text)
        file = private(self.root / FOLDER, f"{agent.name}-", ".txt", told)
        self.book.keep(agent)  # first, so that an agent is never there with nobody knowing
        receipt = program.start(told, agent.name, agent.at, str(file))
        if receipt.took or receipt.said is Sent.NOT_KNOWN:
            agent.after("start", receipt)
            self.book.keep(agent)
            if not validate.find(self.root, validate.OPERATOR):
                print("This repository has no workflow library, so the agent was given no operator's rules.", file=sys.stderr)
        else:
            self.book.file(agent).unlink(missing_ok=True)
            file.unlink(missing_ok=True)
            agent = None
        return self._say("start", agent, receipt)

    def _file(self, what: str) -> str:
        """A file as a record names it: from the root, which is the same in each work tree."""
        file = Path(what).resolve()
        return file.relative_to(self.root).as_posix() if file.is_relative_to(self.root) else what

    def _here(self) -> str:
        """The session in which this was typed, as the variable of a harness that the manifest names holds it."""
        return next((os.environ[s.session] for s in self.named if s.session and os.environ.get(s.session)), "")

    def send(self, name: str, text: str) -> int:
        agent = self.book.find(name)
        program = self._ready(self._of(agent))
        if not agent.id:
            self._look(program, [agent])
        if not agent.id:
            raise No(f"{agent.name} has no id, since its start gave no answer and {agent.adapter} tells of no agent by that name")
        at = Path(agent.at) if Path(agent.at).is_dir() else self.root
        file = private(at / FOLDER, f"{agent.name}-", ".txt", text)
        receipt = self._do("send", agent, lambda: program.send(agent.id, text, agent.at, str(file)))
        if receipt.said in (Sent.REFUSED, Sent.CANNOT):
            file.unlink(missing_ok=True)
        return self._say("send", agent, receipt)

    def _do(self, act: str, agent: Agent, asked: Callable[[], Receipt]) -> Receipt:
        """One act, written down before and after."""
        agent.after(act, CUT)
        self.book.keep(agent)
        receipt = asked()
        agent.after(act, receipt)
        self.book.keep(agent)
        return receipt

    def stop(self, what: str) -> int:
        """Stop an agent, or each that works for a file, with all that each started. An owner that still works may start
        one more meanwhile, so the records are read again after each. An agent that types this stops itself last."""
        file, me, ended = self._file(what), self._here(), {}
        run = self.book.run(what, file)
        while agent := min((a for a in run if a.name not in ended), key=lambda a: me in a.sessions, default=None):
            receipt = self._end(agent)
            ended[agent.name] = (agent, receipt)
            if not self.as_json:
                self._say("stop", agent, receipt)
            run = self.book.run(what, file)
        left = [a.id or a.name for a, r in ended.values() if r.said is not Sent.DELIVERED]
        if self.as_json:
            _print({"agents": [_told(a, r) for a, r in ended.values()]})
        else:
            if len(ended) > 1:
                print(f"{len(ended) - len(left)} of {len(ended)} agents have stopped." + (f" Look at {', '.join(left)}, then run this again." if left else ""))
            for step in steps.held(self.root / file) if any(a.serves == file for a, _ in ended.values()) else ():
                print(f"PR {step.id} is still held. Once its work is on its branch: python3 .substrate/substrate plan release {file} {step.id} --why \"...\"")
        return 1 if left else 0

    def _end(self, agent: Agent) -> Receipt:
        """Stop one agent that may have ended, or may not have begun."""
        try:
            program = self._ready(self._of(agent))
        except No as e:
            return Receipt(Sent.REFUSED, why=str(e))
        answer = self._look(program, [agent])[agent.name]
        if answer.said is not Said.NOT_THERE and agent.id:
            return self._do("stop", agent, lambda: program.stop(agent.id, agent.at))
        who = agent.id or agent.name
        if answer.said is Said.NOT_THERE and (agent.id or since(agent.started) > program.system.wait):  # no start goes on for longer than that
            return Receipt(Sent.DELIVERED, why=f"{who} is gone, since {agent.adapter} has no such agent now")
        return Receipt(Sent.NOT_KNOWN, why=f"the start of {who} gave no answer, and {agent.adapter} tells of no agent by that name yet" if answer.said is Said.NOT_THERE else answer.why)

    def tell(self, names: list[str]) -> int:
        """How each agent is now, as its harness says."""
        agents = self.book.run(names[0], self._file(names[0])) if names else self.book.all()
        told: dict[str, Answer[Item]] = {}
        for name in dict.fromkeys(a.adapter for a in agents):
            mine = [a for a in agents if a.adapter == name]
            try:
                told |= self._look(self._ready(self._of(mine[0])), mine)
            except No as e:
                told |= {a.name: Answer(Said.NOT_KNOWN, why=str(e)) for a in mine}
        if self.as_json:
            _print({"agents": [{**_row(a), "said": (t := told[a.name]).said.value, "state": t.found[0].state if t.found else "", "why": t.why} for a in agents]})
        else:
            print("\n".join(line for a in agents for line in _how(a, told[a.name], bool(names) and a is agents[0] and names[0] in a.names)) if agents else f"No agent was started here. `{ME} start job.md` starts one.")
        return 1 if any(a.said is Said.NOT_KNOWN for a in told.values()) else 0

    def _which(self, name: str | None) -> System:
        """The adapter to start an agent in. Raises No when the manifest does not say which."""
        if name:
            mine = lambda s: name == s.path or key(s.name) == key(name)  # noqa: E731
            there = [*self.named, *self.report.heard.others(), *(systems.read(i)[0] for i in self.report.instances if i.fields.get("abilities"))]
            system = next((s for s in there if mine(s)), None)
            if system and ("start" not in system.abilities or systems.named(self.report.manifest, system)):
                return system
            raise No(unnamed(self.root, self.manifest, self.report, name))
        can = [s for s in self.named if "start" in s.abilities]
        if len(can) == 1:
            return can[0]
        if can:
            raise No(f"{' and '.join(s.name for s in can)} can each start one. Say which, as in `--with {can[0].name}`")
        spare = [s for s in self.report.heard.others() if "start" in s.abilities]
        raise No("no adapter that the manifest names can start an agent" + "".join(f". {s.path} can: add the row `{row(s)}` at the top of `## Collections` in {display(self.manifest, self.root)}" + ("" if systems.KIND in self.report.manifest.kinds else f", and `| {systems.KIND} | kinds/{systems.KIND}.md |` to `## Kinds`") for s in spare))

    def _of(self, agent: Agent) -> System:
        if system := next((s for s in self.named if s.name == agent.adapter), None):
            return system
        raise No(f"{agent.name} is in {agent.adapter}, which the manifest here does not name")

    def _ready(self, system: System) -> Program:
        """An adapter that `check` has nothing against. Raises No for any other, since a run with real keys is no place to try one."""
        if wrong := faults(system, self.report, display(beside(self.manifest, "tested.json"), self.root)):
            raise No("\n".join(wrong).rstrip("."))
        return Program(system)

    def _look(self, program: Program, agents: list[Agent]) -> dict[str, Answer[Item]]:
        """What a harness says of these agents now, by the name each has here. One with no id yet is looked for by that name."""
        ids = [a.id for a in agents if a.id]
        told = program.get(*ids) if ids else {}
        listed = program.list(*program.system.abilities["list"].of) if len(ids) < len(agents) else None
        out = {}
        for a in agents:
            answer = told.get(a.id) if a.id else None
            if answer is None:
                found = tuple(x for x in listed.found if x.extra.get("as") == a.name)[:1]
                answer = Answer(Said.ALL, found) if found else Answer(Said.NOT_THERE) if listed.said is Said.ALL else Answer(Said.NOT_KNOWN, why=listed.why)
            if answer.found:
                before = asdict(a)
                a.saw(answer.found[0])
                if asdict(a) != before:
                    self.book.keep(a)
            out[a.name] = answer
        return out

    def _say(self, act: str, agent: Agent | None, receipt: Receipt) -> int:
        """Print a receipt, and what to do next."""
        if self.as_json:
            _print(_told(agent, receipt))
            return 0 if receipt.took else 1
        who = agent.id or agent.name if agent else ""
        is_ = f"{who} is {receipt.agent.state}" if receipt.took and receipt.agent and receipt.agent.state else ""
        print(f"{receipt.said.value}: " + _ended(". ".join(x for x in (is_, one_line(receipt.why)) if x) or who))
        if receipt.do:
            print(f"  {_ended(one_line(receipt.do))}")
        if receipt.said is Sent.NOT_KNOWN:
            print(f"  Nothing is sent again by itself, since an agent told twice may act twice. `{ME} {who}` asks how it is.")
        elif receipt.took and act != "stop":
            print("".join(f"  {line}\n" for line in (f"See it: {one_line(agent.link)}" if agent.link else "", f"How it is later: {ME} {who}") if line), end="")
        return 0 if receipt.took else 1


def _told(agent: Agent | None, receipt: Receipt) -> dict[str, object]:
    return {"said": receipt.said.value, "why": receipt.why, "do": receipt.do, "state": receipt.agent.state if receipt.agent else "", "agent": _row(agent) if agent else None}


def _row(agent: Agent) -> dict[str, object]:
    return {**asdict(agent), "id": agent.id}


def _print(value: object) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def _how(agent: Agent, answer: Answer[Item], alone: bool) -> Iterable[str]:
    """One line for an agent, and more when it is the only one asked about."""
    item = answer.found[0] if answer.found else None
    waits = f", and waits for a person: {one_line(str(w))}" if item and (w := item.extra.get("waits for")) else ""
    state = f"{item.state}{waits}" if item else f"gone, since {agent.adapter} has no such agent now" if answer.said is Said.NOT_THERE else f"not known. {one_line(answer.why)}"
    yield f"{agent.id or agent.name}: {_ended(state)} Started {ago(agent.started)}: {agent.title}"
    if alone:
        yield f"  It works in {agent.at}, in {agent.adapter}" + (f", and its work is in {one_line(agent.tree)}" if agent.tree else "") + "."
        if agent.by or agent.serves:
            yield "  " + _ended(" ".join(x for x in ("It was started", f"in session {agent.by}" if agent.by else "", f"for {agent.serves}" if agent.serves else "") if x))
        if agent.link and item:
            yield f"  See it: {one_line(agent.link)}"
        if answer.said is Said.NOT_THERE:
            yield f"  To take it off the list, delete {FOLDER}/{agent.name}.json."
        if agent.last.get("said") not in (Sent.DELIVERED.value, None):
            yield f"  The last `{agent.last['act']}`, {ago(agent.last['at'])}, was `{agent.last['said']}`: {_ended(one_line(agent.last['why']))}"


def _ended(text: str) -> str:
    return text.rstrip(". ") + "."
