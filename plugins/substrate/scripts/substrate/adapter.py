"""The layer between the commands and the places where things live: what a place can be asked, and what it answers.

A place is a system that holds things: the files of a folder (files.py), what a repository's commits hold (git.py), and
whatever else an adapter reaches. A command asks one of these and never learns which place answered:

    list(*types)     the things of those types, and the bookmark `changes` goes on from
    get(*ids)        what each of these says, with an answer for each id
    changes(since)   what changed since a bookmark, and the next bookmark

Nothing found and nothing known look alike and mean opposite things, so each answer says which it is (Said). Nothing is
there only when the answer is `all` or `not there`. `tests/adapters.py` holds every adapter to this.

The name is an adapter's here and a harness's in adapt.py, which renders the workflow library for one.
"""
from __future__ import annotations

import enum
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Generic, TypeVar


class Said(enum.Enum):
    ALL = "all"  # this is all there is of what was asked for
    SOME = "some"  # a part of it, and `why` says what is missing
    NOT_THERE = "not there"  # the place looked, and the thing is not in it
    CANNOT = "cannot"  # the place has no such ability
    NOT_KNOWN = "not known"  # the place could not look, and `why` says what stood in the way


class NoAnswer(Exception):
    """A command cannot go on without an answer, and there was none."""


@dataclass(frozen=True)
class Item:
    """One thing as its place tells of it. What the place did not tell is empty, and a text it did not tell is None."""

    id: str
    type: str
    state: str = ""
    version: str = ""  # another one each time the thing changes
    changed: str = ""  # when it last did, in UTC
    link: str = ""  # where a person opens it
    fields: Mapping[str, object] = field(default_factory=dict)
    text: str | None = None
    extra: Mapping[str, object] = field(default_factory=dict)  # whatever else the place says


@dataclass(frozen=True)
class Event:
    """One change, in the names CloudEvents uses. The same change told twice has one id."""

    id: str
    source: str  # the adapter that told of it
    type: str  # new, edited, gone, or moved with the id it had in `data["was"]`. Or the place's own word
    subject: str  # the id of the thing that changed
    time: str = ""  # in UTC
    data: Mapping[str, object] = field(default_factory=dict)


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


class Adapter:
    """One place. An adapter writes the abilities its place has, and the rest answer `cannot`."""

    name = ""

    def list(self, *types: str) -> Answer[Item]:
        return self._cannot("list")

    def get(self, *ids: str) -> dict[str, Answer[Item]]:
        return dict.fromkeys(ids, self._cannot("get"))

    def changes(self, since: str) -> Answer[Event]:
        return self._cannot("changes")

    def _cannot(self, ability: str) -> Answer:
        return Answer(Said.CANNOT, why=f"{self.name} has no `{ability}`")
