"""Answer Substrate about the background sessions of Claude Code, and start, tell and stop one."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

SAVED = os.environ.get("SUBSTRATE_SAVED")
ENDED = ("done", "stopped", "failed")
LOOK = 15  # seconds for a list
ACT = 30  # and for an act, which may start the service that holds the sessions
SETTLE = 10  # and for what an act did to show in the list
POINT = "Your instructions are in `{}`. Read the whole file first, then do what it says."


class NoAnswer(Exception):
    """Claude Code did not say, and why."""


class Claude:
    """The `claude` command, or what it once said."""

    def __init__(self):
        self.held = None
        if SAVED:
            try:
                with open(f"{SAVED}/claude.json", encoding="utf-8") as file:
                    self.held = json.load(file)
            except OSError as e:
                raise NoAnswer(f"no saved answer: {e.strerror}") from None

    def sessions(self):
        """Each background session, by its id. One in a terminal has none, and no command stops it or goes on with it."""
        if self.held:
            rows = self.held["agents"]
        else:
            code, out, err = self._run(["agents", "--json", "--all"], LOOK)
            try:
                rows = json.loads(out) if code == 0 else None
            except ValueError:
                rows = None
            if not isinstance(rows, list):
                raise NoAnswer(f"`claude agents --json --all` gave no list: {(err or out).strip()[:300] or 'it said nothing'}")
        return {row["id"]: row for row in rows if row.get("kind") == "background" and row.get("id")}

    def does(self, *words, at=None):
        """Whether an act ended well, and all it said. None when it did not end in time."""
        if self.held:
            told = self.held[" ".join(words[:2])]
            self.held["agents"] = told["agents"]
            return told["code"] == 0, told["said"]
        try:
            code, out, err = self._run(words, ACT, at)
        except NoAnswer as e:
            return None, str(e)
        return code == 0, f"{out}\n{err}".strip()

    def _run(self, words, seconds, at=None):
        # Files and no pipes, since the service it may start would hold a pipe open.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                code = subprocess.run(["claude", *words], stdin=subprocess.DEVNULL, stdout=out, stderr=err, cwd=at, timeout=seconds).returncode
            except FileNotFoundError:
                raise NoAnswer("this machine has no `claude` on its PATH") from None
            except (OSError, subprocess.TimeoutExpired) as e:
                raise NoAnswer(f"`claude {words[0]}` {'did not end in time' if isinstance(e, subprocess.TimeoutExpired) else f'did not start: {e}'}") from None
            out.seek(0)
            err.seek(0)
            return code, *(f.read().decode("utf-8", "replace") for f in (out, err))

    def settled(self, fits, well=True):
        """The first session for which `fits` holds, once there is one. None when none shows in time, or no list comes. After
        an act that failed it looks once."""
        end = time.monotonic() + (0 if well is False else SETTLE)
        while True:
            try:
                found = next(filter(fits, self.sessions().values()), None)
            except NoAnswer:
                found = None
            if found or self.held or time.monotonic() >= end:
                return found
            time.sleep(0.5)


def tell(row):
    """The line that tells of one session."""
    about = {"as": row.get("name"), "session": row.get("sessionId"), "folder": row.get("cwd"), "waits for": row.get("waitingFor")}
    started = row.get("startedAt")
    about["started"] = datetime.fromtimestamp(started / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if started else None
    about = {k: v for k, v in about.items() if v}
    line = {"id": row["id"], "type": "agent", "state": row.get("state", ""), "text": row.get("name") or "", "link": f"claude attach {row['id']}", "extra": about}
    return {**line, "version": hashlib.sha256(json.dumps(line, sort_keys=True).encode()).hexdigest()[:12]}


def given(row, well, said, was=""):
    """The receipt for a prompt that `claude` was run with. `row` is the session that took it, and `was` the one it was for."""
    said = said or "Claude Code said nothing"
    if row is None:
        return None, "refused" if well is False else "not known", said if well is False else f"Claude Code does not show a session that took it. It said: {said}"
    id, state = row["id"], row.get("state")
    copy = f"It went on in {id}, a copy of {was}. " + " ".join(line for line in said.splitlines() if line.startswith("note:")) if was and id != was else ""
    if state in ("working", "done"):
        return row, "delivered", copy
    if state == "blocked":
        return row, "queued", f"{copy} It waits for a person: {row.get('waitingFor') or 'it does not say for what'}".strip()
    return row, "not known", f"{copy} It was {state} right after. `claude logs {id}` shows what it said".strip()


def start(claude, asked):
    claude.sessions()  # so that nothing starts where nobody could say what became of it
    well, said = claude.does("--bg", "--name", asked["as"], POINT.format(asked["file"]), at=asked["at"])
    id = printed(said)
    return given(claude.settled(lambda r: r["id"] == id or r.get("name") == asked["as"], well), well, said)


def send(claude, asked):
    row = claude.sessions().get(asked["id"])
    if not row:
        return None, "refused", f"Claude Code lists no background session `{asked['id']}`"
    id, name = row["id"], row.get("name") or row["id"]
    if row.get("state") not in ENDED or row.get("status") in ("busy", "waiting"):
        return (row, "cannot", f"{id} is {row.get('state')}, and a program can give a session a prompt only once its turn has ended",
                f"An agent in Claude Code can tell it now, with the SendMessage tool, where ListAgents calls it `{name}`. A person can run `claude attach {id}` and type. Or send this again once it is done")
    if not row.get("sessionId"):
        return row, "refused", f"Claude Code does not tell the full session id of {id}, which it needs to go on"
    if "pid" in row:  # while its process lives, Claude Code would start a copy
        claude.does("stop", id)
        if not claude.settled(lambda r: r["id"] == id and "pid" not in r):
            return row, "refused", f"{id} has ended its turn and its process did not stop, so it was not given the prompt"
    well, said = claude.does("--resume", row["sessionId"], "--bg", POINT.format(asked["file"]), at=asked["at"])
    new = printed(said) or id
    return given(claude.settled(lambda r: r["id"] == new and ("pid" in r or r.get("state") not in ENDED), well), well, said, id)  # it had no process before, so one that has came with the prompt


def stop(claude, asked):
    row = claude.sessions().get(asked["id"])
    if not row:
        return None, "refused", f"Claude Code lists no background session `{asked['id']}`"
    id = row["id"]
    if row.get("state") in ENDED and "pid" not in row:
        return row, "delivered", "It had ended before"
    well, said = claude.does("stop", id)
    if ended := claude.settled(lambda r: r["id"] == id and "pid" not in r and r.get("state") in ENDED):
        return ended, "delivered", f"Commands and subagents it had running in the background may go on. `claude rm {id}` ends those too, and takes it off the list"
    if well:
        return row, "queued", "It was told to stop, and has not ended yet"
    return row, "refused" if well is False else "not known", said or "Claude Code said nothing"


def printed(said):
    found = re.search(r"backgrounded\W+(\w+)", said)
    return found and found[1]


asked = json.loads(sys.stdin.readline())
act = {"start": start, "send": send, "stop": stop}.get(asked["ability"])
try:
    if asked["ability"] in ("start", "send") and not SAVED and not os.path.isdir(asked["at"]):
        raise NoAnswer(f"the folder {asked['at']} is not there")
    if act:
        row, said, why, *do = act(Claude(), asked)
        if row:
            print(json.dumps(tell(row)))
        print(json.dumps({"said": said, "why": why, "do": "".join(do)}))
    else:
        there = Claude().sessions()
        for id in asked.get("ids", there):
            if id in there:
                print(json.dumps(tell(there[id])))
        print(json.dumps({"said": "all"}))
except NoAnswer as e:
    print(json.dumps({"said": "refused" if act else "not known", "why": str(e)}))
