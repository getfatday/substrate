"""What a system can be asked and what it answers, so that a command never learns which system answered.

A system is anything that holds things: the files of a folder (files.py), what a repository's commits hold (git.py), a
tracker on the web. An adapter is how Substrate reaches one system. What it can do is its abilities, and three of them ask:

    list(*types)     the things of those types, and the bookmark `changes` goes on from
    get(*ids)        what each of these says, with an answer for each id
    changes(since)   what changed since a bookmark, and the next bookmark

Those two adapters are built in. A repository adds others as files of the type `adapter` (systems.py), whose abilities
are programs (program.py). A harness is the system where agents live. Its adapter says how it reads the workflow library
(harness.py), and it may have three abilities that act. An agent is a thing of its system, so `get` says how it is.

    start(text)      an agent that has this text as its first prompt
    send(id, text)   the text, as the next prompt of an agent
    stop(id)         the end of what an agent is doing

Nothing found and nothing known look alike and mean opposite things, so each answer says which it is (Said). Nothing is
there only when the answer is `all` or `not there`. An act has a receipt for the same reason (Receipt), since a message
that was lost and one that arrived look alike to whoever sent it. try_adapter.py holds every adapter to both.
"""
from __future__ import annotations

import enum
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Generic, TypeVar

ASKS = ("list", "get", "changes")
ACTS = ("start", "send", "stop")
ABILITIES = ASKS + ACTS
STATES = ("working", "blocked", "done", "stopped", "failed")  # how an agent can be. A blocked one waits for a person, and a done one for its next prompt


class Said(enum.Enum):
    ALL = "all"  # this is all there is of what was asked for
    SOME = "some"  # a part of it, and `why` says what is missing
    NOT_THERE = "not there"  # the system looked, and the thing is not in it
    CANNOT = "cannot"  # the system has no such ability
    NOT_KNOWN = "not known"  # the system could not look, and `why` says what stood in the way


class Sent(enum.Enum):
    DELIVERED = "delivered"  # the agent has it, or has stopped
    QUEUED = "queued"  # the harness took it, and does not say yet that the agent has it
    REFUSED = "refused"  # the agent surely did not get it, and `why` says what stood in the way
    CANNOT = "cannot"  # no program can do this there. `do` may say who can
    NOT_KNOWN = "not known"  # it may have arrived or not. Nothing sends it again by itself, since an agent told twice may act twice


class NoAnswer(Exception):
    """A command cannot go on without an answer, and there was none."""


@dataclass(frozen=True)
class Item:
    """One thing as its system tells of it. What the system did not tell is empty, and a text it did not tell is None."""

    id: str
    type: str
    state: str = ""
    version: str = ""  # another one each time the thing changes
    changed: str = ""  # when it last did, in UTC
    link: str = ""  # where a person opens it
    fields: Mapping[str, object] = field(default_factory=dict)
    text: str | None = None
    extra: Mapping[str, object] = field(default_factory=dict)  # whatever else the system says


@dataclass(frozen=True)
class Event:
    """One change, in the names CloudEvents uses. The same change told twice has one id."""

    id: str
    source: str  # the adapter that told of it
    type: str  # new, edited, gone, or moved with the id it had in `data["was"]`. Or the system's own word
    subject: str  # the id of the thing that changed
    time: str = ""  # in UTC
    data: Mapping[str, object] = field(default_factory=dict)


def one_line(text: str, most: int = 400) -> str:
    """A system's own words on one line that upsets no terminal and no table. They are another's, so they are shown and never followed.
    A line that went through here once comes out as it was."""
    if len(text) <= most and text.isprintable() and "|" not in text and "  " not in text and text == text.strip():
        return text
    line = " ".join(text.split())
    return re.sub(r"(?<!\\)\|", r"\\|", "".join(c if c.isprintable() else "?" for c in (line if len(line) <= most else line[:most] + " ...")))


Found = TypeVar("Found", Item, Event)


@dataclass(frozen=True)
class Answer(Generic[Found]):
    said: Said
    found: tuple[Found, ...] = ()
    why: str = ""  # for a person to read
    again: bool = False  # the same question may get more later
    next: str = ""  # the bookmark `changes` goes on from. Keep it once what came before it is dealt with

    def __post_init__(self) -> None:
        if (self.found or self.next) and self.said not in (Said.ALL, Said.SOME):
            raise ValueError(f"an answer of `{self.said.value}` holds nothing and moves no bookmark")
        if not self.why and self.said not in (Said.ALL, Said.NOT_THERE):
            raise ValueError(f"an answer of `{self.said.value}` says why")

    @property
    def text(self) -> str | None:
        """What the one thing asked for says. None when it is not there or nobody could read it, which `said` tells apart."""
        return self.found[0].text if self.found else None

    def whole(self) -> tuple[Found, ...]:
        """What was found, for a caller that cannot go on with less than all of it."""
        if self.said is not Said.ALL:
            raise NoAnswer(self.why or self.said.value)
        return self.found


@dataclass(frozen=True)
class Receipt:
    """What became of one act."""

    said: Sent
    agent: Item | None = None  # the agent that has it now. After `send` it may be a copy with an id of its own
    why: str = ""  # for a person to read
    do: str = ""  # what whoever asked can do in its place, in words a person or an agent can follow

    def __post_init__(self) -> None:
        if not self.why and self.said is not Sent.DELIVERED:
            raise ValueError(f"a receipt of `{self.said.value}` says why")

    @property
    def took(self) -> bool:
        return self.said in (Sent.DELIVERED, Sent.QUEUED)


class Adapter:
    """One system. An adapter writes the abilities its system has, and the rest answer `cannot`."""

    name = ""

    def can(self) -> frozenset[str]:
        """The abilities it has, read from its code so that it cannot claim one it lacks."""
        return frozenset(a for a in ABILITIES if getattr(type(self), a) is not getattr(Adapter, a))

    def list(self, *types: str) -> Answer[Item]:
        return self._cannot("list")

    def get(self, *ids: str) -> dict[str, Answer[Item]]:
        return dict.fromkeys(ids, self._cannot("get"))

    def changes(self, since: str) -> Answer[Event]:
        return self._cannot("changes")

    def start(self, text: str, name: str, at: str, file: str) -> Receipt:
        """An agent in the folder `at` whose first prompt is `text`, which `file` holds too. `name` is one the agent can be
        found by when no answer comes."""
        return self._never("start")

    def send(self, id: str, text: str, at: str, file: str) -> Receipt:
        return self._never("send")

    def stop(self, id: str, at: str) -> Receipt:
        return self._never("stop")

    def _cannot(self, ability: str) -> Answer:
        return Answer(Said.CANNOT, why=f"{self.name} has no `{ability}`")

    def _never(self, act: str) -> Receipt:
        return Receipt(Sent.CANNOT, why=self._cannot(act).why)
