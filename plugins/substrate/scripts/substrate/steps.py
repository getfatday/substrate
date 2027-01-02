"""`python3 -m scripts.substrate.cli plan next FILE`
`python3 -m scripts.substrate.cli plan claim FILE STEP --by WHO [--branch BRANCH] [--push]`
`python3 -m scripts.substrate.cli plan land FILE STEP --at URL|COMMIT [--push]`
`python3 -m scripts.substrate.cli plan release FILE STEP --why TEXT [--push]`
`python3 -m scripts.substrate.cli plan done FILE`

Runs an approved plan's steps in order. A step is a `## PR <id>` section. The plan file holds all
of the state, so a session that starts cold needs nothing else to go on:

    Held by: <who>, on `<branch>`, since <date>     somebody is working on it
    Left: `<branch>`, <why>                         somebody stopped, and their work is on the branch
    Landed: <url or commit>                         it arrived there
    Dropped: "<the owner's words>"                  the owner took it out, written by hand

A step is done when every box is checked and nobody holds it, or when it is dropped. One whose `Landed:` link leads
to what its system said is not merged is not done yet. `next` says
which steps can start side by side: each one whose `Depends on:` steps are done, and whose `Files:`
share nothing with a step that runs or comes before it in the list. A link on a `Depends on:` line is
waited for too, such as a pull request of another repository. Whether that wait is over is read from
what `hear` last wrote down (heard.py), and nothing here asks for it. The other commands change the
file. With `--push`, which works only on the plan's own branch, `plan/<slug>`, they put the file as
it stands, edits not yet committed included, on the remote as one commit. Nothing here changes until
the remote has it, so a push that fails leaves nothing to undo. Git refuses the push when another
session moved first.

A step's `Delivers: #12` names a part of the plan's goal that is there once the step has landed, as `Closes #12` in a pull
request does for an issue. A `#12` anywhere else is a mention. `done` ends a plan, and only when each step that nobody
dropped has landed: its link leads to what `hear` heard is merged, or its commit is on trunk. It then writes the link of
each step that delivers a part into that part's `Proof`. It writes no proof over another, so it can run again.

It exits 0 when done, 1 when the plan or another session refuses, and 2 when it cannot run.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fnmatch
import functools
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from pathlib import Path

from . import git, parse
from .git import GitError
from .model import Instance

try:
    import fcntl
except ImportError:  # Windows has none, so two commands in one work tree there may trip over each other
    fcntl = None

# A plan's section for one PR, and the line in it that names the PRs it waits for: with or without a
# checkbox or bold, and run on over indented lines.
STEP = re.compile(r"^## PR[ -]#?([\w.-]+)", re.M)
WAITS = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?(?:\[[ xX]\][ \t]*)?\**Depends on\**:\**[ \t]*(.*(?:\n[ \t]+[^\s*+-].*)*)", re.M | re.I)
WAITS_FOR_NONE = frozenset(("trunk", "main", "master", "nothing", "none", "-", "\N{EN DASH}", "\N{EM DASH}"))
FILES = re.compile(WAITS.pattern.replace("Depends on", "Files"), re.M | re.I)
DELIVERS = re.compile(WAITS.pattern.replace("Depends on", "Delivers"), re.M | re.I)
BOX = re.compile(r"^[ \t]*[-*+][ \t]+\[([ xX])\][ \t]*(.*(?:\n[ \t]+[^\s*+-].*)*)", re.M)
LINK = re.compile(r"\[(?P<text>[^\]\n]*)\]\(<?(?P<url>https?://[^\s<>)]+)>?[^)\n]*\)|<?(?P<bare>https?://[^\s<>()\[\]`*\"'|,;]*[^\s<>()\[\]`*\"'|,;.:!?])>?")
ASIDE = re.compile(r"(?<!\])\((?:[^()]|\([^()]*\))*\)")  # words in brackets, which may hold a link
MARK = re.compile(r"^(Held by|Left|Landed|Dropped): *(\S.*)$", re.M)
HELD = re.compile(r"(.+), on `([^`]+)`, since \S+")
LEFT = re.compile(r"`([^`]+)`")
RUNS = ("approved", "in-progress")
NO_GO = "nobody is named in its `approved-by`, so nobody has given the go"
RULE = "depends-on"  # a type that lists this rule keeps steps in its files
ME = "python3 .substrate/substrate plan"
Look = Callable[[str], tuple[bool | None, str]]  # for a link: whether the wait for it is over, None when nobody knows, and what was last heard of it


class Refused(Exception):
    """The plan does not allow the change, or another session made one first."""


class CannotRun(Exception):
    """The file is no plan, or the repository's hook refused the change."""


def unheard(link: str) -> tuple[bool | None, str]:
    """What a caller that cannot tell says of a link."""
    return None, "not checked"


def outside(line: str, known: Collection[str]) -> tuple[str, list[str]]:
    """A `Depends on:` line with the links to things outside the plan taken out, and those links. A link whose text names a
    PR of the plan, as `[PR 2](https://...)` does, is that PR, and an aside in brackets is waited for by nobody."""
    links: list[str] = []

    def take(m: re.Match[str]) -> str:
        if m["text"] and any(i in known for i in waits(m["text"], known)):
            return m["text"]
        links.append(m["url"] or m["bare"])
        return ""

    line = ASIDE.sub(lambda m: LINK.sub("", m[0]), line)
    return LINK.sub(take, line), list(dict.fromkeys(links))


def waits(line: str, known: Collection[str]) -> Iterator[str]:
    """The ids a `Depends on:` line names. A word is one when it is a PR of the plan or follows `PR`. A
    word alone is one too when it looks like an id, with a capital, a digit or a hyphen in it, so that a
    typing error is found. The rest is prose, and so is a list that a phrase begins, such as "the
    owner's answers to Q1 and Q2". `#26` is a pull request outside the plan, and a link leads out of it too (outside())."""
    by_case = {i.casefold(): i for i in known}
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", outside(line, known)[0])
    for phrase in re.split(r"[,;\n]", re.sub(r"\([^)]*\)", "", re.sub(r"[`*\"]", "", line))):
        prose = False
        for part in re.split(r"[&+/]|\band\b|\bor\b", phrase.replace("n/a", "none").replace("N/A", "none")):
            words = [w.rstrip(".:") for w in part.split()]
            for n, raw in enumerate(words):
                word = re.sub(r"^PR-", "", raw).lstrip("#")
                alone = len(words) == 1 and not prose
                if word in known:
                    yield word
                elif alone and word.casefold() in by_case:
                    yield by_case[word.casefold()]
                elif word and word.casefold() not in WAITS_FOR_NONE and not re.fullmatch(r"#\d+", raw) and (
                    n > 0 and words[n - 1] in ("PR", "PRs") or alone and re.search(r"[A-Z\d-]", word)
                ):
                    yield word
            prose = prose or len(words) > 1 and words[0] not in ("PR", "PRs")


@dataclass(frozen=True)
class Step:
    id: str
    subject: str
    waits: tuple[str, ...]  # the ids its `Depends on:` line names, in the plan or not
    says: str  # that line's text
    files: tuple[str, ...]  # the paths and globs its `Files:` line names
    boxes: tuple[tuple[bool, str], ...]
    marks: dict[str, str]  # Held by, Left, Landed, Dropped
    start: int  # the prose line of its heading
    end: int  # the prose line after its last box, where a mark goes
    links: tuple[str, ...] = ()  # the things outside the plan that its `Depends on:` line links to
    delivers: tuple[str, ...] = ()  # the parts of the goal, by number, that are there once it has landed

    @property
    def unchecked(self) -> list[str]:
        return [text.partition(":")[0].strip("* ") for checked, text in self.boxes if not checked]

    @property
    def settled(self) -> bool:
        return "Dropped" in self.marks or bool(self.boxes) and not self.unchecked and "Held by" not in self.marks


def paths(line: str) -> tuple[str, ...]:
    """The paths and globs a `Files:` line names: a word with a slash in it or a file's ending, one in
    backticks, or one that stands alone between commas, such as `Makefile`."""
    found = []
    for part in re.split(r"[,;\n]", re.sub(r"(`[^`]*`)", r" \1 ", line)):
        words = part.split()
        for raw in words:
            w = raw.strip("`\"'()[]").rstrip(".,;:").strip("`\"'()[]").removeprefix("./")
            if not w or "://" in w or w.casefold() in WAITS_FOR_NONE:
                continue
            if raw[0] == raw[-1] == "`" or len(words) == 1 or re.search(r"\w/|/\w", w) or re.fullmatch(r"[\w*.-]*\.[A-Za-z]\w{0,9}", w):
                found.append(w)
    return tuple(dict.fromkeys(found))


def shared(a: Step, b: Step) -> str | None:
    """A path both steps may touch: the same one, one inside the other's folder, or one a glob matches."""
    for x in a.files:
        for y in b.files:
            if x == y or fnmatch.fnmatchcase(x, y) or fnmatch.fnmatchcase(y, x) or x.startswith(y.rstrip("/") + "/") or y.startswith(x.rstrip("/") + "/"):
                return max(x, y, key=len)
            if "*" in x and "*" in y:
                left, right = x.partition("*")[0], y.partition("*")[0]
                if left.startswith(right) or right.startswith(left):
                    return max(x, y, key=len)
    return None


def read(prose: str) -> list[Step]:
    """The plan's steps in the order it lists them, from its body with fenced code blanked out."""
    starts = list(STEP.finditer(prose))
    ends = [h.start() for h in re.finditer(r"^## ", prose, re.M)] + [len(prose)]
    known = {m[1] for m in starts}
    found = []
    for m in starts:
        end = next(e for e in ends if e > m.start())
        text = prose[m.end():end]
        says = " ".join(line.strip() for line in WAITS.findall(text) if line.strip())
        boxes = list(BOX.finditer(text))
        last = m.end() + (re.compile(r"(?:\n[ \t]+\S.*)*").match(text, boxes[-1].end()).end() if boxes else 0)
        found.append(Step(
            id=m[1],
            subject=text.partition("\n")[0].lstrip(": ").strip(),
            waits=tuple(dict.fromkeys(i for line in WAITS.findall(text) for i in waits(line, known))),
            says=says,
            files=tuple(p for line in FILES.findall(text) for p in paths(line)),
            boxes=tuple((b[1] != " ", b[2]) for b in boxes),
            marks={k[1]: k[2].strip() for k in MARK.finditer(text)},
            start=prose.count("\n", 0, m.start()),
            end=prose.count("\n", 0, last) + 1,
            links=tuple(dict.fromkeys(link for line in WAITS.findall(text) for link in outside(line, known)[1])),
            delivers=tuple(dict.fromkeys(n for line in DELIVERS.findall(text) for n in re.findall(r"#(\d+)\b", line))),
        ))
    return found


def order(steps: list[Step], look: Look = unheard) -> dict[str, tuple[str, str]]:
    """What each step is, and why: `done`, `dropped`, `running`, `ready` or `waiting`."""
    away = {s.id: f"{at}: {says}" for s in steps if s.settled and "Dropped" not in s.marks and "://" in (at := s.marks.get("Landed", "")) for over, says in [look(at)] if over is False}
    settled = {s.id for s in steps if s.settled and s.id not in away}
    known = {s.id for s in steps}
    out: dict[str, tuple[str, str]] = {}
    busy = [s for s in steps if "Held by" in s.marks and not s.settled]
    for s in steps:
        first = [i for i in s.waits if i in known and i not in settled]
        heard = [] if s.settled or "Held by" in s.marks else [(link, *look(link)) for link in s.links]
        still = [", ".join(first)] * bool(first) + [f"{link}: {says}" for link, over, says in heard if not over]
        if s.id in away:
            out[s.id] = ("waiting", f"for its own landing, {away[s.id]}")
        elif s.settled:
            out[s.id] = ("dropped", s.marks["Dropped"]) if "Dropped" in s.marks else ("done", s.marks.get("Landed", "no `Landed:` line"))
        elif "Held by" in s.marks:
            out[s.id] = ("running", s.marks["Held by"] + ("" if s.unchecked else ", and every box is checked"))
        elif not s.says:
            out[s.id] = ("waiting", "its `Depends on:` line does not say for what")
        elif still:
            out[s.id] = ("waiting", f"for {'; '.join(still)}")
        elif clash := next(((b, path) for b in busy if (path := shared(s, b))), None):
            out[s.id] = ("waiting", f"for {clash[0].id}, which touches {clash[1]} too")
        else:
            busy.append(s)
            out[s.id] = ("ready", ". ".join([*_notes(s, known), *(f"{link}: {says}" for link, _, says in heard)]))
    return out


def _notes(s: Step, known: Collection[str]) -> Iterator[str]:
    """What a person or an agent must read before the step starts, since no rule can settle it."""
    if "Left" in s.marks:
        yield f"go on from {s.marks['Left']}"
    rest = re.sub(r"[\w.-]+", lambda w: "" if w[0] in known or w[0].casefold().strip(".-") in {*WAITS_FOR_NONE, "", "pr", "prs", "and"} else w[0], outside(s.says, known)[0])
    if re.search(r"\w", rest):
        yield f"first see to: {s.says}"
    if not s.files:
        yield "its `Files:` line names no path, so nothing says what may run beside it"


class Plan:
    """A plan file: its text, its status and its steps."""

    def __init__(self, text: str) -> None:
        try:
            doc = parse.parse_document(text)
        except parse.ParseError as e:
            raise CannotRun(str(e)) from e
        said = doc.frontmatter or {}
        self.status = str(said.get("status", ""))
        self.unsigned = self.status == "approved" and said.get("type") == "plan" and not str(said.get("approved-by") or "").strip()
        self.steps = read(doc.prose)
        if not self.steps:
            raise CannotRun("it has no `## PR <id>` section")
        ids = [s.id for s in self.steps]
        if twice := next((i for i in ids if ids.count(i) > 1), None):
            raise Refused(f"two sections are `## PR {twice}`: give each an id of its own")
        self.lines = text.split("\n")
        self.first = len(self.lines) - len(doc.prose.split("\n"))  # the body's first line

    def step(self, id: str) -> Step:
        found = next((s for s in self.steps if s.id == id), None)
        if found is None:
            raise Refused(f"it has no `## PR {id}` section, only {', '.join(s.id for s in self.steps)}")
        return found

    def runs(self) -> None:
        if self.status not in RUNS:
            raise Refused(f"its status is `{self.status or 'not set'}`, and only an approved plan runs")
        if self.unsigned:
            raise Refused(NO_GO)

    def marked(self, step: Step, name: str, value: str) -> str:
        """The text with the step's mark set, in place of the ones it had."""
        lines, start, at = list(self.lines), self.first + step.start, self.first + step.end
        until = next((n for n in range(at, len(lines)) if lines[n].startswith("## ")), len(lines))
        above, kept = ([line for line in part if not MARK.match(line)] for part in (lines[start:at], lines[at:until]))
        while kept and not kept[0].strip():
            kept.pop(0)
        lines[start:until] = [*above, "", f"{name}: {value}", "", *kept]
        return "\n".join(lines)

    def begun(self) -> Plan:
        """The plan as `in-progress`, which its first claim makes it."""
        if self.status == "approved":
            at = next(n for n in range(1, self.first) if self.lines[n].startswith("status:"))
            self.lines[at] = "status: in-progress"
        return self


def held(file: Path) -> list[Step]:
    """The steps of a plan that somebody holds. None for a file that is no plan."""
    try:
        return [s for s in Plan(_read(file)).steps if "Held by" in s.marks and not s.settled]
    except (OSError, UnicodeDecodeError, CannotRun, Refused):
        return []


def claim(text: str, id: str, who: str, branch: str | None, today: str, look: Look = unheard) -> str:
    plan = Plan(text)
    plan.runs()
    step = plan.step(id)
    state, why = order(plan.steps, look)[id]
    if state == "running" and (held := HELD.fullmatch(step.marks["Held by"])) and held[1] == who and branch in (None, held[2]):
        return text
    if state != "ready":
        raise Refused(f"PR {id} is {state}{' by' if state == 'running' else ''}{': ' if state in ('done', 'dropped') else ' '}{why}")
    left = LEFT.match(step.marks.get("Left", ""))
    branch = branch or left and left[1]
    if not branch:
        raise Refused(f"name the branch PR {id}'s work goes to with --branch, so that another session can find it")
    if "`" in branch + who or "\n" in branch + who:
        raise Refused("a name holds no backtick and no line break")
    return plan.begun().marked(step, "Held by", f"{who}, on `{branch}`, since {today}")


def land(text: str, id: str, at: str) -> str:
    plan = Plan(text)
    plan.runs()
    step = plan.step(id)
    if step.settled and step.marks.get("Landed") == at:
        return text
    if "Held by" not in step.marks and (not step.settled or "Dropped" in step.marks):  # a proven one may still say where it landed, or say it right
        raise Refused(f"nobody holds PR {id}, so claim it first")
    if not step.boxes or step.unchecked:
        raise Refused(f"PR {id} is not proven: check {', '.join(step.unchecked) or 'a box'} once you have seen it hold")
    return plan.marked(step, "Landed", at)


def release(text: str, id: str, why: str) -> str:
    plan = Plan(text)
    step = plan.step(id)
    if "Held by" not in step.marks:
        raise Refused(f"nobody holds PR {id}")
    held = HELD.fullmatch(step.marks["Held by"])
    return plan.marked(step, "Left", f"{f'`{held[2]}`' if held else step.marks['Held by']}, {' '.join(why.split())}")


def rows(steps: list[Step], states: dict[str, tuple[str, str]]) -> list[str]:
    """A line for each step: what it is, and why."""
    return [f"{states[s.id][0]:<8} {s.id}  {s.subject}" + (f"  ({states[s.id][1]})" if states[s.id][1] else "") for s in steps]


def report(text: str, look: Look = unheard) -> list[str]:
    """What `next` prints: a line for each step, then the count and what to do."""
    plan = Plan(text)
    states = order(plan.steps, look)
    lines = rows(plan.steps, states)
    outside_ = [s.id for s in plan.steps if states[s.id][0] == "waiting" and (s.links or s.settled)]
    count = {state: [i for i, (at, _) in states.items() if at == state] for state in ("done", "dropped", "running", "ready", "waiting")}
    lines.append(f"{len(plan.steps)} steps: " + ", ".join(f"{len(ids)} {state}" for state, ids in count.items() if ids))
    if not (count["running"] or count["ready"] or count["waiting"]):
        lines.append("Every step is accounted for." + ("" if plan.status == "done" else f" To end the plan and give its goal the proof, run `{ME} done` on this file."))
    elif plan.status not in RUNS:
        lines.append(f"Start nothing: the status is `{plan.status or 'not set'}`, and only an approved plan runs.")
    elif plan.unsigned:
        lines.append(f"Start nothing: {NO_GO}.")
    elif count["ready"]:
        lines.append(f"Start now, side by side: {', '.join(count['ready'])}.")
    elif count["running"]:
        lines.append(f"Start nothing until one of these lands: {', '.join(count['running'])}.")
    elif not outside_:
        lines.append("Nothing can start: the steps wait for each other, or do not say for what. `check --as plan` names them.")
    if outside_:
        lines.append("To ask again about what is outside the plan, run `python3 .substrate/substrate hear`.")
    return lines


def _looks(file: Path) -> Look:
    """What was last heard of a link in this plan. The repository's adapters are read only once a step has one."""
    @functools.cache
    def near():
        from . import heard  # it reads the manifest, whose rules read this module

        return heard.near(file)

    return lambda link: near().look(link)


def _checked(repo: Path, index: str) -> None:
    """Run the repository's pre-commit hook on the index, to accept or refuse it. What the hook
    stages stays out: the work tree still holds the old plan, so a hook that adds the file again would
    put that over the change. `git hook run` needs git 2.36, so the file is run itself."""
    top = git.line(repo, "rev-parse", "--show-toplevel")
    hook = Path(top, git.line(Path(top), "rev-parse", "--git-path", "hooks/pre-commit"))
    if not hook.is_file() or not os.access(hook, os.X_OK):
        return
    def start(*command: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(command, cwd=top, capture_output=True, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_INDEX_FILE": index})

    try:
        run = start(str(hook))
    except OSError:  # no `#!` line, or Windows: git runs it with sh
        run = start("sh", str(hook))
    if run.returncode:
        raise CannotRun("the pre-commit hook refused it: " + (run.stdout + run.stderr).decode(errors="replace").strip())


def _read(file: Path) -> str:
    return file.read_bytes().decode("utf-8")


def _change(change: Callable[[str], str], text: str) -> str:
    """The text changed, with the line ends it had."""
    if "\r\n" not in text:
        return change(text)
    return change(text.replace("\r\n", "\n")).replace("\n", "\r\n")


@contextlib.contextmanager
def alone(repo: Path) -> Iterator[None]:
    """Let one `plan` command at a time change this work tree, so that claims started together queue up."""
    try:
        folder = git.line(repo, "rev-parse", "--absolute-git-dir")
    except GitError:
        folder = None
    if folder is None or fcntl is None:
        yield
        return
    with open(Path(folder) / "substrate-plan.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def running(file: Path) -> tuple[str, str] | None:
    """The plan's own branch, `plan/<slug>`, and the copy on its remote, where this one is another branch's, or this branch's
    before a pull. Trunk's copy stays as it was approved while the run goes on, so nothing is read or claimed there."""
    branch = f"plan/{file.stem}"
    try:
        if git.line(file.parent, "branch", "--show-current") == branch and git.line(file.parent, "rev-list", "--count", f"HEAD..refs/remotes/origin/{branch}") == "0":
            return None
        return branch, git.line(file.parent, "show", f"refs/remotes/origin/{branch}:./{file.name}")
    except GitError:  # no git, or no such branch, or no such file on it
        return None


def newer(file: Path, text: str) -> str | None:
    """The branch of running(), when its copy is another than the one at hand, and that one is not done."""
    there = running(file)
    return None if there is None or there[1] == text.strip() or Plan(text).status == "done" else there[0]


def take_in(file: Path) -> str:
    """Bring the plan's branch level with its remote, and return the commit both are at. Refuses any
    other branch, and one with commits of its own, since a push would carry those along."""
    repo, branch = file.parent, f"plan/{file.stem}"
    now = git.line(repo, "branch", "--show-current")
    if now != branch:
        raise Refused(f"--push works on the plan's own branch, and this is {now or 'no branch'}: run `git switch {branch}` first")
    if not git.line(repo, "ls-remote", "origin", f"refs/heads/{branch}"):
        raise Refused(f"origin has no {branch} yet: run `git push -u origin {branch}` first")
    git.line(repo, "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    tip = git.line(repo, "rev-parse", f"refs/remotes/origin/{branch}")
    if git.line(repo, "rev-list", "--count", f"{tip}..HEAD") != "0":
        raise Refused(f"{branch} has commits that origin does not. Push them or take them off, since this would push them too")
    if git.line(repo, "rev-parse", "HEAD") != tip:
        try:
            git.line(repo, "merge", "--quiet", "--ff-only", tip)
        except GitError as e:
            raise Refused(f"origin/{branch} has commits this work tree cannot take in as it is. Commit or undo your changes, then `git pull`: {e}") from e
    return tip


def publish(file: Path, tip: str, change: Callable[[str], str], message: str) -> None:
    """Put the changed file on the remote as one commit on `tip`, and only then change it here."""
    repo, ref = file.parent, f"refs/heads/plan/{file.stem}"
    path = git.line(repo, "rev-parse", "--show-prefix") + file.name
    old = _read(file)
    new = _change(change, old)
    mode = (git.line(repo, "ls-tree", "--full-tree", tip, "--", path) or "100644").split()[0]
    with tempfile.TemporaryDirectory() as tmp:
        index = str(Path(tmp) / "index")  # an index of our own: what somebody staged stays out of it
        git.line(repo, "read-tree", tip, index=index)
        blob = git.line(repo, "hash-object", "-w", "--stdin", "--path", file.name, stdin=new.encode())
        git.line(repo, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}", index=index)
        tree = git.line(repo, "write-tree", index=index)
        if tree != git.line(repo, "rev-parse", f"{tip}^{{tree}}"):
            _checked(repo, index)
            commit = git.line(repo, "commit-tree", tree, "-p", tip, "-m", message)
            try:
                git.line(repo, "push", "--quiet", f"--force-with-lease={ref}:{tip}", "origin", f"{commit}:{ref}")
            except GitError as e:
                there = git.line(repo, "ls-remote", "origin", ref).partition("\t")[0]
                if there not in (tip, commit):
                    raise Refused("another session moved the plan first. Run `git pull` and `plan next` again") from e
                if there == tip:
                    raise
        else:
            commit = tip
    # The remote has it. What follows only brings this work tree level, and undoes nothing in it.
    # The file goes first: a run cut short here must not leave an old file on a new commit.
    try:
        now = _read(file)
        if now != new:
            file.write_bytes((new if now == old else _change(change, now)).encode("utf-8"))
        if commit != tip:
            git.line(repo, "update-ref", ref, commit, tip)
        git.line(repo, "reset", "--quiet", "--", file.name)
    except (CannotRun, GitError, Refused) as e:
        print(f"substrate: {file}: the remote has it, but this work tree is not level with it. Run `git reset -- {file}` before you commit anything: {e}", file=sys.stderr)


def _landing(repo: Path, at: str) -> str:
    """The proof as the plan keeps it: a URL, or the full name of a commit this repository has."""
    if re.fullmatch(r"https?://\S+", at):
        return at
    if re.fullmatch(r"[0-9a-fA-F]{7,64}", at):
        try:
            return git.line(repo, "rev-parse", "--verify", "--quiet", f"{at}^{{commit}}")
        except GitError:
            raise Refused(f"this repository has no commit {at}") from None
    raise Refused("--at takes the URL or the commit where the step landed")


def _trunk(repo: Path) -> str:
    """The branch that work lands on, as this clone last fetched it. Empty when nothing here says which."""
    names = git.line(repo, "for-each-ref", "--format=%(refname:short) %(symref:short)", "refs/remotes/origin", "refs/heads/main", "refs/heads/master", refused="").splitlines()
    head = next((to for name, _, to in (n.partition(" ") for n in names) if to), "")
    there = {n.partition(" ")[0] for n in names}
    return head or next((n for n in ("origin/main", "origin/master", "main", "master") if n in there), "")


def arrived(repo: Path, at: str, look: Look) -> tuple[bool | None, str]:
    """Whether what a `Landed:` line names has arrived, None when nobody here can tell, and how that is known."""
    if "://" in at:
        return look(at)
    trunk = _trunk(repo)
    if not trunk or git.shallow(repo) or not git.line(repo, "rev-parse", "--verify", "--quiet", f"{at}^{{commit}}", refused=""):
        return None, "not checked, since this clone does not hold both that commit and trunk"
    on = git.line(repo, "merge-base", "--is-ancestor", at, trunk, refused="no") != "no"
    return on, f"{'on' if on else 'not on'} {trunk}, as this clone last fetched it"


def missing(s: Step, repo: Path, look: Look) -> tuple[bool | None, str]:
    """What keeps a step from having landed, for a step that is checked and not dropped: True and why, None and why nobody
    can tell, or False."""
    if not (at := s.marks.get("Landed")):
        return True, f"PR {s.id} does not say where it landed"
    there, says = arrived(repo, at, look)
    return (None if there is None else not there), f"PR {s.id} landed at {at}, which is {says}"


def prove(goal: str, proofs: dict[str, str]) -> str:
    """The goal with each of these in the `Proof` of the part with its number."""
    try:
        doc = parse.parse_document(goal)
    except parse.ParseError as e:
        raise CannotRun(f"its goal does not read: {e}") from e
    lines, prose = goal.split("\n"), doc.prose.split("\n")
    column, inside = None, False
    for n, line in enumerate(prose, len(lines) - len(prose)):
        inside = line.strip() == "## Parts" if line.startswith("## ") else inside
        if not inside or not line.lstrip().startswith("|"):
            continue
        bars = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
        cells = [line[a + 1:b].strip() for a, b in zip(bars, bars[1:])]
        if column is None:
            column = next((i for i, c in enumerate(cells) if c.casefold() == "proof"), None)
        elif cells and cells[0] in proofs and column < len(cells):
            lines[n] = f"{line[:bars[column] + 1]} {proofs[cells[0]]} {line[bars[column + 1]:]}"
    return "\n".join(lines)


def finish(file: Path) -> list[str]:
    """End a plan whose steps have all landed, and give its goal the proof. What it did, a line each."""
    from . import bind, cli, validate  # they read this module

    root = next((p for p in file.parents if (p / ".substrate/manifest.md").is_file()), None)
    if root is None:
        raise CannotRun("no folder above it has a `.substrate/manifest.md`")
    report = cli.check(root, root / ".substrate/manifest.md")
    if report.manifest is None:
        raise CannotRun("this repository's manifest does not read. `check` says why")
    old = _read(file)
    plan = Plan(old.replace("\r\n", "\n"))
    if plan.status != "done":
        plan.runs()
    if other := newer(file, old.replace("\r\n", "\n")):
        raise Refused(f"this copy is not the one that runs: run `git switch {other}` and `git pull` first")
    if open_ := [f"PR {s.id} is {'still held' if 'Held by' in s.marks else 'not proven'}" for s in plan.steps if not s.settled]:
        raise Refused(f"{', '.join(open_)}. `{ME} next` says what each waits for")
    live = [s for s in plan.steps if "Dropped" not in s.marks]
    if wrong := [why for s in live for gone, why in [missing(s, file.parent, report.heard.look)] if gone is not False]:
        raise Refused("; ".join(wrong) + f". Say where a step landed with `{ME} land`, by its pull request or its commit on trunk. `python3 .substrate/substrate hear` asks about a pull request")

    kind = report.kinds.get("plan")
    inst = next((i for i in report.instances if i.file.resolve() == file), None) or kind and bind.read(file, root, kind)[0]
    ctx = validate.Context.of(report.kinds, report.instances, report.manifest.discriminator, elsewhere=report.heard.meant)
    goal, said = validate.served(inst, ctx) if inst else None, []
    away = report.heard.meant("goal", str(inst.fields["goal"])) if inst and not goal and inst.fields.get("goal") else None
    if away and away.away:  # nothing is written into another repository from here
        said = [f"{away.link}: it is in another repository, so give #{n} this as its `Proof` there: {proof}" for n, proof in _proofs(plan, None)[0].items()]
    elif goal is None and any(s.delivers for s in plan.steps):
        raise Refused("a `Delivers:` line names parts of a goal, and its `Goal:` line leads to none in this repository")
    if goal:
        said = _credit(plan, file, goal, [*validate.unproven(inst, ctx)[1]], validate.parts(goal.prose))
    if plan.status != "done":
        file.write_bytes(_change(lambda text: re.sub(r"^status:.*$", "status: done", text, count=1, flags=re.M), old).encode("utf-8"))
    return [f"{file.relative_to(root)}: every step has landed, and the plan is done", *said]


def _proofs(plan: Plan, here: str | None) -> tuple[dict[str, str], dict[str, list[str]]]:
    """By the number of each part of the goal that the plan's steps deliver, its proof, or the steps of it that were dropped.
    `here` is the plan as the goal links to it, for a commit. A goal elsewhere gets the commit's id alone."""
    gives = {n: [s for s in plan.steps if n in s.delivers] for s in plan.steps for n in s.delivers}
    short = {n: ids for n, by in gives.items() if (ids := [s.id for s in by if "Dropped" in s.marks])}
    return {n: ", ".join(dict.fromkeys(f"[merged]({at})" if "://" in at else f"[{at[:7]}]({here})" if here else at for at in (s.marks["Landed"] for s in by)))
            for n, by in gives.items() if n not in short}, short


def _credit(plan: Plan, file: Path, goal: Instance, left: list[str], parts: Collection[str]) -> list[str]:
    """Write the proof of each part in `left` that the plan's steps delivered into the goal. One whose step was dropped
    may be there in part, so its proof is for a person to write."""
    if strange := list(dict.fromkeys(f"#{n}" for s in plan.steps for n in s.delivers if n not in parts)):
        raise Refused(f"a `Delivers:` line names {', '.join(strange)}, and {goal.path} has no such part")
    found, dropped = _proofs(plan, os.path.relpath(file, goal.file.parent).replace(os.sep, "/"))
    proofs, short = ({n: of[n] for n in left if n in of} for of in (found, dropped))
    said = [f"{goal.path}: #{n} gets no proof from here, since PR {', '.join(ids)} was dropped" for n, ids in short.items()]
    if proofs:
        goal.file.write_bytes(_change(lambda text: prove(text, proofs), _read(goal.file)).encode("utf-8"))
        said.append(f"{goal.path}: wrote the proof of {', '.join('#' + n for n in proofs)}")
    rest = [f"#{n}" for n in left if n not in proofs]
    return [*said, f"{goal.path}: " + (f"no proof yet for {', '.join(rest)}" if rest else "every part has its proof. Once its owner agrees, set `status: delivered`")]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="substrate plan", description="Run an approved plan's steps in order.")
    sub = parser.add_subparsers(dest="action", required=True)
    for name, says in (("next", "say what each step is, and which can start now"), ("claim", "take a ready step"), ("land", "record where a held step arrived"), ("release", "give a held step back"), ("done", "end a plan whose steps have all landed, and give its goal the proof")):
        one = sub.add_parser(name, help=says)
        one.add_argument("file", type=Path)
        if name in ("next", "done"):
            continue
        one.add_argument("step")
        one.add_argument("--push", action="store_true", help="put the file, with its edits, on the plan's own branch at the remote first (plan/<slug>)")
        if name == "claim":
            one.add_argument("--by", required=True, help="who works on it: a session or an agent that another session can look up")
            one.add_argument("--branch", help="where its work goes (default: the branch it was left on)")
        elif name == "land":
            one.add_argument("--at", required=True, help="the URL or the commit where it landed")
        else:
            one.add_argument("--why", required=True, help="what is on the branch and what is missing")
    args = parser.parse_args(argv)
    try:
        if not args.file.is_file():
            raise CannotRun("it is not a file")
        file = args.file.resolve()  # a link to a plan is not the plan
        look = _looks(file)
        if args.action == "next":
            text = _read(file).replace("\r\n", "\n")
            print("\n".join(report(text, look)))
            if branch := newer(file, text):
                print(f"This copy is not the one that runs: run `git switch {branch}` and `git pull`, then ask again.")
            return 0
        if args.action == "done":
            with alone(file.parent):
                print("\n".join(finish(file)))
            return 0
        if args.action == "claim":
            today = datetime.date.today().isoformat()
            change = lambda text: claim(text, args.step, args.by.strip(), args.branch, today, look)  # noqa: E731
        elif args.action == "land":
            at = _landing(file.parent, args.at)
            change = lambda text: land(text, args.step, at)  # noqa: E731
        else:
            change = lambda text: release(text, args.step, args.why)  # noqa: E731
        with alone(file.parent):
            if args.push:
                publish(file, take_in(file), change, f"chore(plan): {args.action} PR {args.step} of {file.stem}")
            else:
                old = _read(file)
                if other := newer(file, old.replace("\r\n", "\n")):
                    raise Refused(f"this copy is not the one that runs: run `git switch {other}` and `git pull` first")
                file.write_bytes(_change(change, old).encode("utf-8"))
        print(f"{args.file}: PR {args.step} is {'held' if args.action == 'claim' else 'done' if args.action == 'land' else 'free'}" + (", and pushed" if args.push else ", in this work tree alone"))
        return 0
    except Refused as e:
        print(f"substrate: {args.file}: {e}", file=sys.stderr)
        return 1
    except (CannotRun, GitError, OSError, UnicodeDecodeError) as e:
        print(f"substrate: {args.file}: {e}", file=sys.stderr)
        return 2
