"""Answer Substrate about the issues of a Jira Cloud site, in version 3 of Jira's REST API."""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

KEY = re.compile(r"([A-Z][A-Z0-9_]*)-\d+")
FIELDS = ["summary", "status", "issuetype", "priority", "assignee", "labels", "duedate", "parent", "issuelinks", "updated"]
MOST = 100  # the issues Jira gives for one question


class NoAnswer(Exception):
    """Jira did not say, and why. `again` when it may later."""

    def __init__(self, why, again=False):
        super().__init__(why)
        self.again = again


def ask(path, body=None, **query):
    """What Jira answers to one question: a status, and what it holds."""
    if saved := os.environ.get("SUBSTRATE_SAVED"):
        return from_saved(saved, path, body, query)
    site = os.environ["JIRA_SITE"].rstrip("/")
    if not re.match(r"https://|http://(127\.0\.0\.1|localhost)[:/]", site):
        raise NoAnswer("JIRA_SITE is no site. Write it as in https://shop.atlassian.net")
    who = base64.b64encode(f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_TOKEN']}".encode()).decode()
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "substrate", "Authorization": f"Basic {who}"}
    asked = urllib.request.Request(f"{site}/rest/api/3/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else ""), json.dumps(body).encode() if body else None, headers)
    try:
        with urllib.request.urlopen(asked, timeout=20) as said:
            return said.status, read(said.read())
    except urllib.error.HTTPError as e:
        return e.code, read(e.read())
    except OSError as e:
        raise NoAnswer(f"Jira did not answer: {getattr(e, 'reason', e)}", again=True) from None


def from_saved(saved, path, body, query):
    """The same from a file that holds each page of a search, in a try."""
    try:
        with open(f"{saved}/jira.json", encoding="utf-8") as file:
            pages = json.load(file)
    except OSError as e:
        raise NoAnswer(f"no saved answer: {e}") from None
    if path == "search/jql":
        return pages[int(query.get("nextPageToken", 0))]
    there = {i["key"]: i for _, page in pages for i in page.get("issues", [])}
    if path == "issue/bulkfetch":
        return 200, {"issues": [there[k] for k in body["issueIdsOrKeys"] if k in there]}
    kind, name = path.split("/")
    if kind == "project":
        return (200, {"key": name}) if any(k.startswith(f"{name}-") for k in there) else (404, {})
    return (200, there[name]) if name in there else (404, {})


def read(body):
    try:
        held = json.loads(body)
    except ValueError:
        held = None
    return held if isinstance(held, dict) else {}


def no(status, said):
    """What to tell a person when Jira gives no answer to work with."""
    words = " ".join(said.get("errorMessages") or [])
    if status in (401, 403):
        return NoAnswer(f"Jira does not let JIRA_EMAIL and JIRA_TOKEN in, with status {status}. {words}".strip())
    return NoAnswer(f"Jira answered with status {status}: {words or 'no reason'}", again=status == 429 or status >= 500)


def tell(issue, id=""):
    """The line that tells of one issue. One that moved to another project is told by the key it was asked for, which its link still has."""
    f, id = issue["fields"], id or issue["key"]
    parts = {
        "title": f.get("summary"),
        "issue-type": (f.get("issuetype") or {}).get("name"),
        "priority": (f.get("priority") or {}).get("name"),
        "assignee": (f.get("assignee") or {}).get("displayName"),
        "labels": f.get("labels"),
        "due": f.get("duedate"),
        "parent": (f.get("parent") or {}).get("key"),
        "blocked-by": [x["inwardIssue"]["key"] for x in f.get("issuelinks") or [] if "inwardIssue" in x and x["type"]["inward"] == "is blocked by"],
    }
    changed = datetime.strptime(f["updated"], "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(timezone.utc)
    print(json.dumps({
        "id": id, "type": "issue", "state": f["status"]["name"], "version": f["updated"], "changed": changed.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "link": f"{issue['self'].split('/rest/')[0]}/browse/{id}", "text": f.get("summary") or "", "fields": {k: v for k, v in parts.items() if v},
    }))


def every():
    """Tell of each issue JIRA_QUERY finds, a page at a time. Returns the last line."""
    page = {}
    while True:
        try:
            status, said = ask("search/jql", jql=os.environ["JIRA_QUERY"], fields=",".join(FIELDS), maxResults=MOST, **page)
            if status != 200:
                raise no(status, said)
        except NoAnswer as e:
            return {"said": "some" if page else "not known", "why": f"{'Only the first pages came. ' if page else ''}{e}", "again": e.again}
        for issue in said["issues"]:
            tell(issue)
        if not said.get("nextPageToken"):
            return {"said": "all"}
        page = {"nextPageToken": said["nextPageToken"]}


def these(ids):
    """Tell of each of these issues. Returns the last line."""
    asked = [i for i in ids if KEY.fullmatch(i)]
    seen = {}  # whether whoever asks may see a project, by its key
    for n in range(0, len(asked), MOST):
        some = asked[n:n + MOST]
        status, said = ask("issue/bulkfetch", {"issueIdsOrKeys": some, "fields": FIELDS})
        if status != 200:
            raise no(status, said)
        found = {i["key"]: i for i in said["issues"]}
        for id in some:
            if id in found:
                tell(found[id])
                continue
            status, said = ask(f"issue/{id}")  # it may have moved to another project
            if status == 200:
                tell(said, id)
            elif status != 404:
                raise no(status, said)
            else:
                project = KEY.fullmatch(id)[1]
                if project not in seen:
                    seen[project] = ask(f"project/{project}")[0] == 200
                if not seen[project]:
                    print(json.dumps({"id": id, "said": "not known", "why": f"Jira shows no project {project} to JIRA_EMAIL"}))
    return {"said": "all"}


asked = json.load(sys.stdin)
try:
    last = every() if asked["ability"] == "list" else these(asked["ids"])
except NoAnswer as e:
    last = {"said": "not known", "why": str(e), "again": e.again}
print(json.dumps(last))
