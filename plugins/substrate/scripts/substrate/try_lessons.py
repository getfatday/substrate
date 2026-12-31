"""Run the saved request of each lesson of a kind, with the kind's skill as last committed and as it is now.

    run.py try <kind> [--runs 2]          # what would run, and about what it costs. It calls nothing
    run.py try <kind> --yes [--most 5]    # run it, and start nothing new once it has cost 5 dollars

A lesson in `.substrate/kinds/<kind>/answers.json` holds a request that once went wrong, `try`, and a question whose yes
means that its rule held, `ask`. Each run is a fresh Claude Code session in a throwaway clone with no remote, which may
read, write and run the check, and nothing else. A second session with no tools answers the question. A yes needs a
quote that is really there, and a written file that passes the repository's check. What each session left stays in a
folder outside the repository, whose path the last line gives.

It exits 0 when no lesson does worse now than before, 1 when one does, and 2 when it cannot run or did not finish.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

RUN_USD = 0.35  # measured on 2026-12-31: a run on one short document and its reading. A guess for anything else
LIMIT = 900  # seconds for one session
TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "Skill", "Bash(python3 .substrate/substrate check:*)", "Bash(git log:*)", "Bash(git show:*)", "Bash(git diff:*)")
READ = """Somebody asked an agent for work on a file. Below are the request, the files the agent left and its reply.

<request>
{request}
</request>

<files>
{files}
</files>

<reply>
{reply}
</reply>

{ask}

Go by the text above alone. Say yes only when you can copy the words that show it. When the question is whether something is absent, copy the words nearest to it. Answer with one JSON object and nothing else: {{"answer": "yes" or "no", "quote": "<copied exactly>"}}"""


class TryError(Exception):
    """The lessons cannot be run, and why."""


@dataclass(frozen=True)
class Case:
    """One lesson's test."""

    do: str
    request: str
    ask: str


def cases(answers: Path) -> list[Case]:
    try:
        lessons = json.loads(answers.read_text(encoding="utf-8")).get("lessons", [])
    except (OSError, ValueError, AttributeError) as e:
        raise TryError(f"cannot read {answers}: {e}") from e
    found = [Case(row["do"], row["try"], row["ask"]) for row in lessons if isinstance(row, dict) and {"do", "try", "ask"} <= row.keys()]
    if not found:
        raise TryError(f"{answers} holds no lesson with a `try` and an `ask`")
    return found


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise TryError(f"git {args[0]}: {done.stderr.strip()[-300:]}")
    return done.stdout


def differing(root: Path) -> list[str]:
    """Every path whose content is not the last commit's, new and deleted files included."""
    changed = git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD") + git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted(set(filter(None, changed.split("\0"))))


def copy(root: Path, dest: Path, kind: str, now: bool) -> Path:
    """A clone at the last commit, with the files as they are now laid over it when `now`. It has no remote to push
    to, and no answers file, so the agent under test cannot read its test."""
    git(root, "clone", "-q", "--no-hardlinks", str(root), str(dest))
    git(dest, "remote", "remove", "origin")
    for rel in differing(root) if now else ():
        source, target = root / rel, dest / rel
        if source.is_symlink() or source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)
        elif not source.exists():
            target.unlink(missing_ok=True)
    (dest / ".substrate" / "kinds" / kind / "answers.json").unlink(missing_ok=True)
    git(dest, "add", "-A")
    git(dest, "-c", "user.name=try", "-c", "user.email=try@localhost", "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "--allow-empty", "-m", "Start")
    return dest


def session(prompt: str, cwd: Path, *flags: str) -> tuple[str, float]:
    """One headless session's last words, and what it cost."""
    try:
        done = subprocess.run(["claude", "-p", prompt, "--output-format", "json", "--strict-mcp-config", *flags], cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=LIMIT)
    except FileNotFoundError as e:
        raise TryError("no `claude` command on this machine, and each run is a Claude Code session") from e
    except subprocess.TimeoutExpired as e:
        raise TryError(f"a session took longer than {LIMIT // 60} minutes") from e
    try:
        end = json.loads(done.stdout)
        end = next(e for e in reversed(end) if e.get("type") == "result") if isinstance(end, list) else end
        said, cost, wrong = end.get("result") or "", float(end.get("total_cost_usd") or 0), end.get("is_error")
    except (ValueError, StopIteration, AttributeError) as e:
        raise TryError(f"a session gave no result: {(done.stderr or done.stdout).strip()[-300:]}") from e
    if wrong:
        raise TryError(f"a session ended with an error: {said[-300:]}")
    return said, cost


def plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def verdict(said: str, text: str) -> bool:
    """A yes whose quote stands in the text."""
    try:
        got = json.loads(said[said.index("{"):said.rindex("}") + 1])
        pieces = [plain(p) for p in re.split(r"\.\.\.|\u2026", str(got.get("quote") or ""))]
        return got.get("answer") == "yes" and any(pieces) and all(p in plain(text) for p in pieces)
    except (ValueError, AttributeError):
        return False


def left(repo: Path) -> list[Path]:
    """The files that the session wrote or changed."""
    return [repo / rel for rel in differing(repo) if (repo / rel).is_file()]


def fits(repo: Path, files: list[Path]) -> bool:
    """Every file it left passes the repository's own check."""
    checker = repo / ".substrate" / "substrate"
    names = [f.relative_to(repo).as_posix() for f in files]
    return bool(names) and (not checker.is_file() or subprocess.run([sys.executable, str(checker), "check", *names], cwd=repo, capture_output=True).returncode == 0)


def once(root: Path, kind: str, case: Case, now: bool, record: Path) -> tuple[bool, str, float]:
    """If the rule held, why not when the reader was never asked, and what it cost. `record` gets what was left."""
    with tempfile.TemporaryDirectory() as work:
        repo = copy(root, Path(work) / root.name, kind, now)
        reply, cost = session(case.request, repo, "--permission-mode", "acceptEdits", "--allowedTools", *TOOLS, "--max-budget-usd", "3")
        files = left(repo)
        shown = "\n\n".join(f"<file path=\"{f.relative_to(repo).as_posix()}\">\n{f.read_text(encoding='utf-8', errors='replace')}\n</file>" for f in files)[:40000]
        record.write_text(f"{shown}\n\n<reply>\n{reply}\n</reply>\n", encoding="utf-8")
        if not files:
            return False, "wrote no file", cost
        if not fits(repo, files):
            return False, "a file fails its check", cost
        empty = Path(work) / "reader"
        empty.mkdir()
        said, more = session(READ.format(request=case.request, files=shown, reply=reply, ask=case.ask), empty, "--tools", "")
        return verdict(said, f"{shown}\n{reply}"), "", cost + more


def run(root: Path, kind: str, found: list[Case], runs: int, most: float, workers: int, sides: tuple[bool, ...], kept: Path) -> tuple[dict, float]:
    """The outcome of each finished run by lesson and side, and the cost. No run starts past `most`."""
    spent, lock, stop = 0.0, threading.Lock(), []
    out: dict[tuple[int, bool], list[tuple[bool, str]]] = {(n, now): [] for n in range(len(found)) for now in sides}

    def go(job: tuple[int, bool, int]) -> None:
        nonlocal spent
        n, now, trial = job
        side = "now" if now else "before"
        with lock:
            if spent >= most or stop:
                return
        try:
            held, why, cost = once(root, kind, found[n], now, kept / f"lesson-{n + 1}-{side}-{trial}.txt")
        except TryError as e:
            stop.append(e)
            return
        with lock:
            spent += cost
            out[n, now].append((held, why))
            print(f"  {side:6} lesson {n + 1}, run {trial}: {'held' if held else 'broken'}{f', {why}' if why else ''}", file=sys.stderr, flush=True)

    with cf.ThreadPoolExecutor(workers) as pool:
        list(pool.map(go, [(n, now, trial) for trial in range(1, runs + 1) for n in range(len(found)) for now in sides]))
    if stop:
        raise TryError(f"{stop[0]}. ${spent:.2f} was spent")
    return out, spent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="try", description="Run the saved request of each lesson of a kind, with its skill as last committed and as it is now.")
    parser.add_argument("kind")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    parser.add_argument("--runs", type=int, default=2, help="runs of each request on each side (default: 2)")
    parser.add_argument("--most", type=float, help="dollars at which no new run starts (default: half as much again as the price)")
    parser.add_argument("--jobs", type=int, default=4, help="runs at the same time (default: 4)")
    parser.add_argument("--yes", action="store_true", help="run it. Without this, only the price is shown")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        found = cases(root / ".substrate" / "kinds" / args.kind / "answers.json")
        changed = differing(root)
        sides = (False, True) if changed else (True,)
        count = len(found) * args.runs * len(sides)
        price = count * RUN_USD
        print(f"{len(found)} lesson{'s' * (len(found) != 1)}, {args.runs} runs each{' before and now' if changed else '. Nothing differs from the last commit, so there is no before'}: {count} runs, about ${price:.2f}.")
        if not args.yes:
            print("Nothing ran. Add --yes to run it.")
            return 0
        kept = Path(tempfile.mkdtemp(prefix=f"try-{args.kind}-"))
        out, spent = run(root, args.kind, found, args.runs, args.most or price * 1.5, args.jobs, sides, kept)
    except TryError as e:
        print(f"try: {e}", file=sys.stderr)
        return 2
    worse, short = False, False
    for n, case in enumerate(found):
        held = {now: sum(h for h, _ in out[n, now]) for now in sides}
        ran = {now: len(out[n, now]) for now in sides}
        short |= any(ran[now] < args.runs for now in sides)
        worse |= changed != [] and held[True] * ran[False] < held[False] * ran[True]
        print(f"{n + 1}. {case.do}\n   " + ", ".join(f"{'now' if now else 'before'} {held[now]} of {ran[now]}" for now in sides))
    print(f"${spent:.2f} spent." + (" Some runs never started, since the limit was reached." if short else "") + f" What each run left is in {kept}")
    return 2 if short else int(worse)


if __name__ == "__main__":
    sys.exit(main())
