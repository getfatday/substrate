"""Answer Substrate about pull requests and issues on GitHub."""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ID = re.compile(r"([\w.-]+/[\w.-]+)/(pull|issues)/(\d+)")


class NoAnswer(Exception):
    """GitHub did not say, and why. `again` when it may later."""

    def __init__(self, why, again=False):
        super().__init__(why)
        self.again = again


def ask(path):
    """What GitHub answers to one question: a status, and what it holds."""
    if saved := os.environ.get("SUBSTRATE_SAVED"):
        try:
            with open(f"{saved}/github.json", encoding="utf-8") as file:
                return json.load(file).get(path, [404, {"message": "Not Found"}])
        except OSError as e:
            raise NoAnswer(f"no saved answer: {e}") from None
    return through_gh(path) or over_the_web(path)


def through_gh(path):
    """The answer `gh` gets, or None where there is no `gh`, or it is not signed in."""
    try:
        gh = subprocess.run(["gh", "api", "--hostname", "github.com", "--include", path], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    head, _, body = gh.stdout.replace("\r\n", "\n").partition("\n\n")
    if status := re.match(r"HTTP/\S+ (\d+)", head):
        return int(status[1]), read(body)
    if gh.returncode == 4:  # its word for not signed in
        return None
    raise NoAnswer((gh.stderr.strip().splitlines() or ["gh said nothing"])[0], again=True)


def over_the_web(path):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "substrate", **({"Authorization": f"Bearer {token}"} if token else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/{path}", headers=headers), timeout=20) as said:
            return said.status, read(said.read())
    except urllib.error.HTTPError as e:
        return e.code, read(e.read())
    except OSError as e:
        raise NoAnswer(f"GitHub did not answer: {getattr(e, 'reason', e)}", again=True) from None


def read(body):
    try:
        held = json.loads(body)
    except ValueError:
        held = None
    return held if isinstance(held, dict) else {}


def about(id):
    """The line that tells of one pull request or issue."""
    known = ID.fullmatch(id)
    if not known:
        return {"id": id, "said": "not there"}
    repository, kind, number = known.groups()
    try:
        status, it = ask(f"repos/{repository}/issues/{number}")  # GitHub answers for a pull request here too
        if status in (404, 410) and kind == "pull":
            status, it = ask(f"repos/{repository}/pulls/{number}")  # a repository that keeps no issues still has these
        if status == 200 and it.get("state"):
            return tell(id, it)
        if status == 410:  # somebody deleted it
            return {"id": id, "said": "not there"}
        if status == 404:
            status, it = ask(f"repos/{repository}")
            if status == 200:
                return {"id": id, "said": "not there"}
            if status == 404:
                raise NoAnswer(f"GitHub shows no repository {repository} to whoever asks here. It may be private. Sign in with `gh auth login`, or set GH_TOKEN")
        if status == 401:
            raise NoAnswer("GitHub does not know the token it was given. Sign in with `gh auth login`, or set another GH_TOKEN")
        busy = status == 429 or "rate limit" in str(it.get("message")).lower()
        raise NoAnswer(f"GitHub answered with status {status}: {it.get('message') or 'no reason'}", again=busy or status >= 500)
    except NoAnswer as e:
        return {"id": id, "said": "not known", "why": str(e), "again": e.again}


def tell(id, it):
    pull = it.get("pull_request") or ("merged_at" in it and it)
    state = it["state"]
    if state == "closed" and pull:
        state = "merged" if pull.get("merged_at") else "closed"
    elif state == "closed" and it.get("state_reason") in ("not_planned", "duplicate"):
        state = it["state_reason"].replace("_", " ")
    return {"id": id, "type": "pull request" if pull else "issue", "state": state, "version": it["updated_at"], "changed": it["updated_at"], "link": it["html_url"], "text": it["title"]}


with ThreadPoolExecutor(8) as several:
    for line in several.map(about, json.load(sys.stdin)["ids"]):
        print(json.dumps(line))
print(json.dumps({"said": "all"}))
