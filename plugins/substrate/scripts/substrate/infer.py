"""Guess what a frontmatter field holds from its values and their git history: states, a link, or text.

proposals.py asks this for each field of a type it proposes, and the owner corrects the guess in the
draft. Every guess passes the files it came from: a set of states holds every value they have, and a
field is a link only when each of its values names a file as `check` resolves one (validate.py).

Where the rules come from:

    states   only a field named like a status is held to a list of values, when at least half of the
             different ones come up twice or more, counting each time a file took one. For any other field
             the draft says which values repeat, by quicktype's rule: at least 10 values, fewer different
             ones than the square root of that, and not all of them numbers (isOwnEnum in
             quicktype-core/src/rewrites/ExpandStrings.ts). Held too, `owner: alice, bob` refused the next
             person, and each of six agents that read such a draft had to undo it.
    moves    the directly-follows graph of process mining (pm4py's discover_dfg): each file is a case, and
             the values its status took are its events. A move is counted each time it was made, and so is
             each value a file began with. One seen once is as likely a slip, so it is left out, unless it is the
             only way into a state.
    follows  only a sentence of the repository's own that names the field and says that a file depends on what it
             names there. How often both files change in one commit cannot say it: in Python's PEPs that is
             21 times more often than by chance along `Requires`, 27 along `Superseded-By` and 37 along `Replaces`
             (D232).
"""
from __future__ import annotations

import functools
import itertools
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import events, git, parse, validate
from .map_probe import FRONTMATTER
from .model import ANY_KIND, Lifecycle

LEAST = 10
NEARLY = 0.8  # a field is worth a word when this share of its values names files and the rest do not
STATUS = (events.STATUS, "state", "stage")  # what a status field is called, the likeliest first
NUMERIC = re.compile(r"[-+]?\d[\d.:/-]*")  # a number, a date, a time or a version
UNFIT = re.compile(r"[,|`\\\n]|^\s|\s$|\s\s")  # what an enum's value cannot hold, or a kind's table would read back another way
VERB = r"(?:depend(?:s|ed|ent)?|rel(?:y|ies|ied)|buil(?:d|ds|t)|based|derived?|translated?|written|generated|copied)"
NEVER = r"(?<!\bnot )(?<!n't )(?<!\bnever )"
# `the papers this one depends on`, `on which it depends` and `relied upon by this one`. Not `papers that depend on this one`.
RELIES = re.compile(rf"{NEVER}\b{VERB} (?:on|upon|from)\b(?! (?:this|it|the current)\b)|\b(?:on|upon|from) which\b[^.]*{NEVER}\b{VERB}\b", re.I)
FENCED = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1|\Z)", re.M | re.S)
BLOCK = re.compile(r"\n\s*\n|\n(?=\s*(?:[-*+|]|#+|\d+\.) )")  # a paragraph, an item, a row or a heading ends here
SENTENCE = re.compile(r"(?<=[.!?]) +(?=[A-Z`*])")
TEXTS = 1000  # how many old versions are in memory at once


@dataclass(frozen=True)
class Trace:
    """The values one file's status took in git history, oldest first."""

    values: tuple[str, ...] = ()
    began: str | None = ""  # the commit that added the file, empty for one git does not hold yet, None when a shallow clone ends first


@dataclass(frozen=True)
class Seen:
    """What a status field's values and history show, over every file of a type."""

    values: Counter[str] = field(default_factory=Counter)  # how often a file took each value
    starts: Counter[str] = field(default_factory=Counter)  # the value each file began with
    births: Counter[str] = field(default_factory=Counter)  # the same, once for all files one commit added
    moves: Counter[tuple[str, str]] = field(default_factory=Counter)


def status_field(names: Iterable[str]) -> str | None:
    """Which of a type's text fields is its status."""
    by_name = {n.casefold(): n for n in names}
    return next((by_name[s] for s in STATUS if s in by_name), None)


@functools.cache
def _value(line: str, key: str) -> str | None:
    try:
        value = parse.parse_frontmatter(line, []).get(key)  # loose values read as text, as check reads them
    except parse.ParseError:
        return None
    return value if isinstance(value, str) else None


def _held(text: str | None, key: str) -> str | None:
    """The value of `key` in one old version of a file, or None when it has none `check` could read."""
    head = FRONTMATTER.match(text or "")
    line = re.search(rf"^{re.escape(key)}[ \t]*:[^\r\n]*", head[1], re.M) if head else None
    return _value(line[0], key) if line else None


def traces(root: Path, keys: Mapping[str, str]) -> dict[str, Trace]:
    """Each file's Trace, by path. `keys` holds the status field of each file to follow. A file is
    followed back through its renames. Empty when git cannot say."""
    now, began, versions = {path: path for path in keys}, {}, []
    held: dict[str, list[str]] = {}
    try:
        cut = git.shallow(root)
        for sha, changes in events.log(root):
            for change, file in [(c, now.pop(c.path)) for c in changes if c.path in now]:
                versions.append((file, sha, change.path))
                if change.status[0] in "AC":
                    began[file] = None if sha in cut else sha
                else:
                    now[change.old or change.path] = file
        for some in (versions[i:i + TEXTS] for i in range(0, len(versions), TEXTS)):
            for (file, _, _), text in zip(some, events.texts(root, [(sha, f"./{path}") for _, sha, path in some])):
                value = _held(text, keys[file])
                if value and not UNFIT.search(value):
                    held.setdefault(file, []).append(value)
    except git.GitError:
        return {}
    return {file: Trace(tuple(reversed(values)), began.get(file)) for file, values in held.items()}


def seen(now: Mapping[str, str], past: Mapping[str, Trace]) -> Seen:
    """What a status field's values show, from the value each file holds now and the files' traces."""
    out, births = Seen(), set()
    for path, value in now.items():
        trace = past.get(path, Trace())
        steps = [v for v, _ in itertools.groupby((*trace.values, value))]
        out.values.update(steps)
        out.moves.update(itertools.pairwise(steps))
        if trace.began is not None:
            out.starts[steps[0]] += 1
            births.add((steps[0], trace.began))
    out.births.update(value for value, _ in births)
    return out


def is_states(values: Counter[str], status: bool) -> bool:
    """Whether a field that took these values, each as often as counted, holds states and not free text."""
    count, cases = values.total(), len(values)
    if cases < 2 or any(UNFIT.search(v) for v in values) or all(NUMERIC.fullmatch(v) for v in values):
        return False
    if status:
        return 2 * sum(n > 1 for n in values.values()) >= cases
    return count >= LEAST and cases ** 2 < count


def lifecycle(key: str, values: Iterable[str], seen: Seen) -> dict | None:
    """define's `lifecycle` from the moves seen between `values`, or None when there are none. The start
    that the most commits began a file with comes first, since define's create template takes that one,
    and an import adds many files at once, whatever their state. A move seen once is left out, unless a
    state has no other way in. A state that no start leads to, as in a shallow clone, is a start."""
    values = list(values)
    ranked = [m for m, _ in seen.moves.most_common() if set(m) <= set(values)]
    moves = [m for m in ranked if seen.moves[m] > 1]
    entered = {to for _, to in ranked}
    starts = sorted((s for s in seen.starts if s in values), key=lambda s: (-seen.births[s], s in entered, s))
    while lost := [v for v in values if v not in (there := Lifecycle(key, (*((None, s) for s in starts), *moves)).reachable(None))]:
        way = next((m for m in ranked if m[0] in there and m[1] in lost), None)
        if way:
            moves.append(way)
        else:
            starts.append(min(lost, key=lambda v: v in entered))
    return {"field": key, "start": starts, "moves": [{"from": a, "to": b} for a, b in moves]} if moves else None


def relied(name: str, texts: Iterable[tuple[str, str]]) -> tuple[str, str] | None:
    """Where a text says that a file depends on what it names in the field `name`: the text's path, and the shortest
    sentence that says so. `texts` holds each text with its path."""
    form = re.compile(rf"(?:`+|\*\*){re.escape(name)}:?(?:`+|\*\*)|(?<![\w-]){re.escape(name)} (?:header|field|key|property)\b")
    found = []
    for path, text in texts:
        for block in BLOCK.split(FENCED.sub("", text)) if name in text else ():
            line = re.sub(r"^(?:[-*+]|#+|\d+\.) ", "", " ".join(block.split()))
            found += [(path, said.rstrip(".")) for said in SENTENCE.split(line) if form.search(said) and RELIES.search(said)]
    return min(found, key=lambda f: len(f[1]), default=None)


def link(values: list[tuple[str, str]], ctx: validate.Context) -> tuple[str | None, list[tuple[str, str]]]:
    """The type whose files all of `values` name, each with the path of the file that holds it, ANY_KIND
    when they are of several, and the values that name no file. None when the field names no files: too
    few of its values do, or one names the file it is in, as a title does."""
    if sum(validate.asked(v) is not None for _, v in values) >= NEARLY * len(values):
        return _numbered(values, ctx)
    found, lost = [], []
    for path, value in values:
        target = ctx.resolve(ANY_KIND, value, path)
        if target is None:
            lost.append((path, value))
            if len(lost) > (1 - NEARLY) * len(values):
                return None, []
        elif target.path == path or validate.key(value) == validate.key(PurePosixPath(path).stem):
            return None, []
        else:
            found.append((path, value, target.kind))
    for kind in dict.fromkeys(k for _, _, k in found):
        if all(ctx.resolve(kind, value, path) for path, value, _ in found):
            return kind, lost
    return ANY_KIND if found else None, lost


def _numbered(values: list[tuple[str, str]], ctx: validate.Context) -> tuple[str | None, list[tuple[str, str]]]:
    """`link` for values that are numbers: the one type whose files carry them. None when two types'
    files do, since a number alone does not say which, or when a file gives its own number."""
    fits = []
    for kind in ctx.index:
        named = [(path, v, ctx.resolve(kind, v)) for path, v in values]
        lost = [(path, v) for path, v, target in named if target is None]
        if len(lost) <= (1 - NEARLY) * len(values):
            fits.append((kind, lost, any(target and target.path == path for path, _, target in named)))
    return (None, []) if len(fits) != 1 or fits[0][2] else fits[0][:2]


def states(now: Counter[str], seen: Seen | None) -> list[str]:
    """Every value the field has or had, the one most files hold first."""
    had = seen.values if seen else Counter()
    return sorted({*now, *had}, key=lambda v: (-now[v], -had[v], v))


def guess(texts: list[tuple[str, str]], type_: str, seen: Seen | None, ctx: validate.Context) -> tuple[dict, str, str | None]:
    """A field's type as define's answers hold it, what the owner may want to know of one left as text,
    that its values mostly name files or that few values repeat, and the type those files are of.
    `texts` holds each text the field has, with the path of its file, `type_` is the type the values have
    on their face, and `seen` is given for the status field."""
    now = Counter(v for _, v in texts)
    if seen and is_states(seen.values, status=True):
        return {"type": "enum", "values": states(now, seen)}, "", None
    if type_ not in ("string", "list") or not texts:
        return {"type": type_}, "", None
    target, lost = link(texts, ctx)
    if target and not lost:
        one = type_ == "string" and len({path for path, _ in texts}) == len(texts)
        return {"type": "link" if one else "links", "target": target}, "", target
    if target:
        of = "files" if target == ANY_KIND else f"{target} files"
        return {"type": type_}, f"{len(texts) - len(lost)} of {len(texts)} values name {of}, and `{lost[0][1]}` in {lost[0][0]} names no file", target
    if type_ == "string" and is_states(now, status=False):  # said and not held: two owners so far are no list of who may be one
        return {"type": type_}, f"{len(texts)} files use {len(now)} values: {', '.join(f'{v} {now[v]}' for v in states(now, None))}", None
    return {"type": type_}, "", None
