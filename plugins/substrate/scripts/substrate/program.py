"""An adapter whose abilities are programs, and the only module that starts one.

A program starts once for each question. It reads one line of JSON and prints one for each thing or change, then a last
line that says what the answer is. `library/kinds/adapter.md` has the form of each. Whatever else happens, such as an
exit code, no output, or a last line that never comes, is an answer of `not known` that says what the program did. So
nobody takes a broken program for a system with nothing in it, or a message that may have arrived for one that did not.
An act that never began is `refused`, since nothing can have come of it.

A program gets PATH, HOME, the language settings, how this machine reaches the network, and the keys its typed file
names, with those it can do without where they are set. In a try on saved answers it gets made-up keys, and is not told
how to reach the network. It may print CAP bytes and run for
`wait` seconds. Past either, it stops, and so does all it started. What it says is data, and nothing here acts on it.
"""
from __future__ import annotations

import contextlib
import json
import os
import selectors
import signal
import subprocess
import tempfile
import time
from collections.abc import Iterator, Mapping
from dataclasses import MISSING, fields, replace
from pathlib import Path

from .adapter import Adapter, Answer, Event, Found, Item, Receipt, Said, Sent
from .systems import CONTRACT, System

CAP = 10_000_000  # bytes
GIVEN = ("PATH", "HOME", "LANG", "LANGUAGE")  # and each LC_ variable
WAY_OUT = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS")  # how this machine reaches the network, in capitals or not
SAVED = "SUBSTRATE_SAVED"  # in a try, the folder of saved answers to read in place of the system
LAST = {"said": "str", "why": "str", "again": "bool", "next": "str"}  # what the last line holds
ACT = {"said": "str", "why": "str", "do": "str"}  # the same, of an act
OWN = {"id": "str", "said": "str", "why": "str", "again": "bool"}  # what a line holds that answers for one id of several
OWN_SAID = (Said.NOT_THERE.value, Said.NOT_KNOWN.value)
SORTS = {"str": (str, "a text"), "str | None": ((str, type(None)), "a text"), "bool": (bool, "true or false"), "Mapping[str, object]": (dict, "an object")}
START = {
    FileNotFoundError: "This machine has no such program, or lacks the one its first line names",
    PermissionError: "Run `chmod +x` on it, or name what reads it first, as in `sh tickets.sh`",
}


class Broken(Exception):
    """A program gave no answer that can be read. It says what the program did, for a person to act on. `began` is false for
    one that never ran."""

    def __init__(self, why: str, again: bool = False, began: bool = True) -> None:
        super().__init__(why)
        self.again, self.began = again, began


class Program(Adapter):
    """A system reached through the programs its typed file names. `saved` is the folder of saved answers, in a try."""

    def __init__(self, system: System, saved: Path | None = None) -> None:
        self.name, self.system, self.saved = system.name, system, saved

    def can(self) -> frozenset[str]:
        return frozenset(self.system.abilities)

    def list(self, *types: str) -> Answer[Item]:
        known = self.system.abilities["list"].of if "list" in self.can() else types
        other = next((t for t in types if t not in known), None)
        if other is not None:
            return Answer(Said.CANNOT, why=f"{self.name} lists {', '.join(known)}, and no `{other}`")
        return self._ask("list", Item, types=types)[0]

    def get(self, *ids: str) -> dict[str, Answer[Item]]:
        if not ids:
            return {}
        answer, own = self._ask("get", Item, ids=ids)
        found = own | {x.id: Answer(Said.ALL, (x,)) for x in answer.found}
        rest = answer
        if answer.said is Said.ALL:
            rest = Answer(Said.NOT_THERE)
        elif answer.said is Said.SOME:
            rest = Answer(Said.NOT_KNOWN, why=answer.why, again=answer.again)
        return {i: found.get(i, rest) for i in ids}

    def changes(self, since: str) -> Answer[Event]:
        return self._ask("changes", Event, since=since)[0]

    def start(self, text: str, name: str, at: str, file: str) -> Receipt:
        return self._act("start", text=text, **{"as": name}, at=at, file=file)

    def send(self, id: str, text: str, at: str, file: str) -> Receipt:
        return self._act("send", id=id, text=text, at=at, file=file)

    def stop(self, id: str, at: str) -> Receipt:
        return self._act("stop", id=id, at=at)

    def _cannot(self, ability: str) -> Answer:
        why = self.system.cannot.get(ability)
        return Answer(Said.CANNOT, why=why) if why else super()._cannot(ability)

    def _act(self, act: str, **about: object) -> Receipt:
        """What became of an act. The program runs once, whatever comes of it."""
        if act not in self.can():
            return self._never(act)
        secret: dict[str, str] = {}
        try:
            agent, last = _took(self._said(act, about, secret), act)
        except Broken as e:
            return Receipt(Sent.NOT_KNOWN if e.began else Sent.REFUSED, why=_hidden(f"`{' '.join(self.system.abilities[act].runs)}`: {e}", secret))
        return Receipt(Sent(last["said"]), agent, *(_hidden(last.get(k, ""), secret) for k in ("why", "do")))

    def _ask(self, ability: str, form: type[Found], **about: object) -> tuple[Answer[Found], dict[str, Answer[Found]]]:
        """The answer to a question, and the answer that is an id's own where a program gave it one."""
        if ability not in self.can():
            return self._cannot(ability), {}
        secret: dict[str, str] = {}
        try:
            found, own, last = _read(self._said(ability, about, secret), form, ability)
            if stranger := next((i for i in (*(x.id for x in found), *own) if ability == "get" and i not in about["ids"]), None):
                raise Broken(f"it told of `{stranger}`, which nobody asked for")
        except Broken as e:
            return Answer(Said.NOT_KNOWN, why=_hidden(f"`{' '.join(self.system.abilities[ability].runs)}`: {e}", secret), again=e.again), {}
        said, whole = last["said"], last["said"] in (Said.ALL, Said.SOME)
        if form is Event:
            found = [replace(x, source=self.name) for x in found]
        return (Answer(said, tuple(found) if whole else (), _hidden(last["why"], secret), last["again"], last["next"] if whole else ""),
                {i: replace(a, why=_hidden(a.why, secret)) for i, a in own.items()})

    def _said(self, ability: str, about: Mapping[str, object], secret: dict[str, str]) -> bytes:
        """What the ability's program printed. Each value that nobody may see goes into `secret`, by its name."""
        out = {} if self.saved else {k: v for k, v in os.environ.items() if k.upper() in WAY_OUT}
        keys = {k: os.environ.get(k, "") if self.saved is None else f"made-up-{k}" for k in self.system.keys}
        may = {} if self.saved else {k: os.environ[k] for k in self.system.may if os.environ.get(k)}
        secret |= keys | may | {k: v for k, v in out.items() if "@" in v}  # a proxy's address may hold a password
        if unset := [k for k, value in keys.items() if not value]:
            raise Broken(f"{' and '.join(unset)} {'is' if len(unset) == 1 else 'are'} not set here. Set what {self.name} needs, then ask again", began=False)
        return self._run(self.system.abilities[ability].runs, {"contract": CONTRACT, "ability": ability, **about}, out | keys | may)

    def _run(self, runs: tuple[str, ...], question: Mapping[str, object], given: Mapping[str, str]) -> bytes:
        """What a program prints. Raises Broken for one that does not start, end in time, or end well."""
        env = {k: v for k, v in os.environ.items() if k in GIVEN or k.startswith("LC_")} | given | ({SAVED: str(self.saved)} if self.saved else {})
        end = time.monotonic() + self.system.wait
        with tempfile.TemporaryFile() as asked:  # a file, so a program that never reads it holds nothing up
            asked.write(json.dumps(question).encode() + b"\n")
            asked.seek(0)
            try:
                program = subprocess.Popen(runs, stdin=asked, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.system.folder, env=env, start_new_session=True)
            except OSError as e:
                raise Broken(f"it did not start: {e.strerror}. {START.get(type(e), 'Name what reads it first, as in `sh tickets.sh`')}", began=False) from None
        try:
            out, err = _hear(program, end)
            code = program.wait(max(0.0, end - time.monotonic()))
        except BaseException as e:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(program.pid, signal.SIGKILL)  # it has a group of its own, so what it started stops too
            program.wait()
            if isinstance(e, subprocess.TimeoutExpired):
                raise Broken(f"it still ran after {self.system.wait} seconds, so it was stopped. When the system needs longer, raise `wait`", again=True) from None
            raise
        finally:
            program.stdout.close()
            program.stderr.close()
        if code:
            words = err.decode("utf-8", "replace").strip().rsplit("\n", 1)[-1][:300]
            raise Broken((f"it ended with exit code {code}" if code > 0 else f"signal {-code} stopped it") + (f". It said: {words}" if words else " and did not say why"))
        return out


def _hear(program: subprocess.Popen, end: float) -> tuple[bytes, bytes]:
    """All a program prints, and the end of what it writes to standard error. Raises TimeoutExpired, and Broken past CAP."""
    out, err = bytearray(), bytearray()
    with selectors.DefaultSelector() as open_:
        open_.register(program.stdout, selectors.EVENT_READ, out)
        open_.register(program.stderr, selectors.EVENT_READ, err)
        while open_.get_map():
            left = end - time.monotonic()
            if left <= 0:
                raise subprocess.TimeoutExpired(program.args, 0)
            for key, _ in open_.select(left):
                some = os.read(key.fd, 1 << 16)
                if not some:
                    open_.unregister(key.fileobj)
                key.data.extend(some)
                del err[:-4096]
                if len(out) > CAP:
                    raise Broken(f"it printed more than {CAP // 1_000_000} MB, so it was stopped. Print only what was asked for")
    return bytes(out), bytes(err)


def _hidden(text: str, keys: Mapping[str, str]) -> str:
    """The text with each key's value taken out, since a person reads it and a log may keep it."""
    for name, value in keys.items():
        text = text.replace(value, f"({name})") if value else text
    return text


def _rows(printed: bytes, such: str) -> Iterator[tuple[int, dict[str, object]]]:
    """Each object a program printed, with the number of its line. Raises Broken for anything else. `such` is a last line that would do."""
    try:
        lines = [(n, line) for n, line in enumerate(printed.decode("utf-8").split("\n"), 1) if line.strip()]
    except UnicodeDecodeError as e:
        raise Broken(f"it printed bytes that are no UTF-8: {e.reason}") from None
    if not lines:
        raise Broken(f"it printed nothing. Its last line says what the answer is, such as {such}")
    last = False
    for n, line in lines:
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):  # the second for one nested too deep to read
            row = None
        if not isinstance(row, dict):
            cut = n == lines[-1][0] and not printed.endswith(b"\n")
            raise Broken(f"line {n} of what it printed {'breaks off' if cut else 'is no JSON object'}: {line[:80]}")
        if last:
            raise Broken(f"it printed line {n} after the one that holds `said`, which comes last")
        last = "said" in row and "id" not in row
        yield n, row
    if not last:
        raise Broken(f"it stopped after {len(lines)} line{'s' * (len(lines) > 1)} with no last line that holds `said`, so more may be missing")


def _took(printed: bytes, act: str) -> tuple[Item | None, dict[str, object]]:
    """The agent an act was about, where the program told of one, and its last line. Raises Broken for anything else."""
    agent, last = None, {}
    for n, row in _rows(printed, '{"said": "delivered"}'):
        if "said" in row:
            _fit(row, ACT, n, "the last line")
            last = row
        elif agent:
            raise Broken(f"line {n} tells of `{row.get('id')}`, and an act is about one agent")
        else:
            agent = _made(row, Item, n)
    said = [s.value for s in Sent]
    if last["said"] not in said:
        raise Broken(f"its last line says `{last['said']}`. For `{act}` it can say {', '.join(said)}")
    if not last.get("why") and last["said"] != Sent.DELIVERED.value:
        raise Broken(f"it said `{last['said']}` and not why")
    if act == "start" and not agent and last["said"] in (Sent.DELIVERED.value, Sent.QUEUED.value):
        raise Broken(f"it said `{last['said']}` and did not tell of the agent it started")
    return agent, last


def _made(row: Mapping[str, object], form: type[Found], n: int) -> Found:
    """The thing or change that a line tells of."""
    a, what = ("an", "event") if form is Event else ("a", "thing")
    _fit(row, {f.name: f.type for f in fields(form) if f.name != "source"}, n, f"{a} {what}")
    if lacks := next((f.name for f in fields(form) if f.default is MISSING and f.default_factory is MISSING and f.name != "source" and not row.get(f.name)), None):
        raise Broken(f"line {n} has no `{lacks}`, which each {what} needs")
    return form(**row, **({"source": ""} if form is Event else {}))


def _read(printed: bytes, form: type[Found], ability: str) -> tuple[list[Found], dict[str, Answer[Found]], dict[str, object]]:
    """The records a program printed, each answer that is one id's own, and its last line. Raises Broken for anything else."""
    found: list[Found] = []
    own: dict[str, Answer[Found]] = {}
    last: dict[str, object] = {}
    for n, row in _rows(printed, '{"said": "all"}'):
        if ability == "get" and "said" in row and "id" in row:
            _fit(row, OWN, n, "the answer about one id")
            if row["said"] not in OWN_SAID or row["said"] == Said.NOT_KNOWN.value and not row.get("why"):
                raise Broken(f"line {n} says `{row['said']}` of `{row['id']}`. Of one id it can say `not there`, or `not known` and why")
            own[row["id"]] = Answer(Said(row["said"]), why=row.get("why", ""), again=row.get("again", False))
            continue
        if "said" in row:
            _fit(row, LAST, n, "the last line")
            last = {"why": "", "again": False, "next": "", **row}
            continue
        found.append(_made(row, form, n))
    sayings = {s.value: s for s in Said if s is not Said.NOT_THERE or ability == "get"}
    if last["said"] not in sayings:
        raise Broken(f"its last line says `{last['said']}`. For `{ability}` it can say {', '.join(sayings)}")
    last["said"] = sayings[last["said"]]
    if not last["why"] and last["said"] not in (Said.ALL, Said.NOT_THERE):
        raise Broken(f"it said `{last['said'].value}` and not why")
    if found and last["said"] is Said.NOT_THERE:
        raise Broken(f"it told of `{found[0].id}`, and then said `not there`")
    return found, own, last


def _fit(row: Mapping[str, object], sorts: Mapping[str, str], n: int, what: str) -> None:
    """Raises Broken when a line holds a name `what` does not have, or a value of another sort."""
    for name, value in row.items():
        if name not in sorts:
            raise Broken(f"line {n} holds `{name}`, which {what} does not have" + (". What else the system says goes into `extra`" if what == "a thing" else ""))
        sort, called = SORTS[sorts[name]]
        if not isinstance(value, sort):
            raise Broken(f"line {n} has {json.dumps(value)[:40]} for `{name}`, which is not {called}")
