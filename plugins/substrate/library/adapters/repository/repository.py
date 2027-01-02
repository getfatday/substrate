"""Answer Substrate about files in other repositories: what type each is there, and its state on the default branch."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve()
# The checker of the repository that asks: in a host, and where Substrate is written. Nothing of the other one's is run.
sys.path.insert(0, str(next(p for p in (HERE.parents[2], HERE.parents[3] / "scripts") if (p / "substrate/__main__.py").is_file())))
sys.dont_write_bytecode = True
from substrate import bind, parse, validate  # noqa: E402

ID = re.compile(r"([\w.-]+/[\w.-]+)/blob/([^#]+?)(?:#part-(\d+))?")
MANIFEST = ".substrate/manifest.md"
# It takes a file as its bytes are, and a symbolic link as a small file with a path in it. `gh` gives git its token, where git has none.
GIT = ("git", "-c", "core.symlinks=false", "-c", f"core.hooksPath={os.devnull}", "-c", "credential.https://github.com.helper=!gh auth git-credential")


class NoAnswer(Exception):
    """The repository did not say, and why."""


def git(*args):
    ran = subprocess.run([*GIT, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
    if ran.returncode:
        said = ran.stderr.strip().splitlines() or ["git said nothing"]
        raise NoAnswer(next((line for line in said if line.startswith(("fatal:", "error:"))), said[-1]))
    return ran.stdout


class Clone:
    """The newest commit of a repository's default branch. Only the files that are taken come over the network."""

    def __init__(self, repository, at):
        self.at = at
        address = git("ls-remote", "--get-url", f"https://github.com/{repository}").strip()  # `clone` does not read the settings of the repository that asks
        try:
            git("clone", "--quiet", "--depth", "1", "--filter=blob:none", "--no-checkout", address, str(at))
        except NoAnswer as e:
            raise NoAnswer(f"{e}. It may be private, or not there. Git has to be able to fetch it here") from None
        self.branch = git("-C", str(at), "symbolic-ref", "--short", "HEAD").strip()
        self.files = set(git("-C", str(at), "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0"))

    def take(self, paths):
        if here := [p for p in paths if p in self.files]:
            git("-C", str(self.at), "--literal-pathspecs", "checkout", "--quiet", "HEAD", "--", *here)


class Saved:
    """The same from a saved answer, in a try."""

    def __init__(self, repository, at):
        try:
            held = json.loads(Path(os.environ["SUBSTRATE_SAVED"], "repository.json").read_text(encoding="utf-8"))[repository]
        except (OSError, KeyError) as e:
            raise NoAnswer(f"no saved answer: {e}") from None
        self.at, self.branch, self.files = at, held["branch"], held["files"]

    def take(self, paths):
        for p in (p for p in paths if p in self.files):
            (self.at / p).parent.mkdir(parents=True, exist_ok=True)
            (self.at / p).write_text(self.files[p], encoding="utf-8")


def typed(there, root):
    """Each file taken that has a type there, and what does not read, by its path. The types are that repository's own."""
    manifest = root / MANIFEST
    if not manifest.is_file():
        return {}, {}, {}
    rows = parse.parse_document(manifest.read_text(encoding="utf-8")).table("Kinds") or []
    pages = {os.path.normpath(f".substrate/{row.get('path', '')}") for row in rows}
    if away := next((p for p in sorted(pages) if p not in there.files), None):
        raise NoAnswer(f"its {MANIFEST} names the type {away}, and no such file is there")
    there.take(sorted(pages))
    read, wrong = bind.load_manifest(manifest, root)
    if read is None:
        raise NoAnswer(f"its {MANIFEST} does not read here: {wrong[0].message}")
    kinds, _, broken = bind.load_kinds(read, root)
    found, wrong, _ = bind.scan(root, read, kinds, {read.path, *read.kinds.values()})
    unread = {i.path: f"its type `{i.kind}` does not read here: {next((v.message for v in broken if v.file == bind.display(read.kinds[i.kind], root)), 'it extends one that does not')}" for i in found if i.kind in read.kinds and i.kind not in kinds}
    return kinds, {i.path: i for i in found}, {v.file: v.message for v in wrong if v.file != MANIFEST} | unread


def about(repository, asked):
    """A line for each id of one repository."""
    with tempfile.TemporaryDirectory(prefix="substrate-repository-") as folder:
        root = Path(folder).resolve()
        try:
            there = (Saved if os.environ.get("SUBSTRATE_SAVED") else Clone)(repository, root)
            paths = {id: path(there, ref) for id, (ref, _) in asked.items()}
            there.take(sorted({MANIFEST, *filter(None, paths.values())}))
            kinds, things, wrong = typed(there, root)
        except (NoAnswer, parse.ParseError) as e:
            return [{"id": id, "said": "not known", "why": f"{repository}: {e}"} for id in asked]
        return [tell(id, there, paths[id], part, root, kinds, things, wrong) for id, (_, part) in asked.items()]


def path(there, ref):
    """The file's path, where the link leads to the default branch. None for another branch."""
    return next((unquote(ref.removeprefix(f"{name}/")) for name in ("HEAD", there.branch) if ref.startswith(f"{name}/")), None)


def tell(id, there, file, part, root, kinds, things, wrong):
    if file is None:
        return {"id": id, "said": "not known", "why": f"only what is on {there.branch} counts, and the link leads to another branch. Write `blob/HEAD/` in it"}
    if file not in there.files:
        return {"id": id, "said": "not there"}
    if file in wrong:
        return {"id": id, "said": "not known", "why": wrong[file]}
    text = (root / file).read_text(encoding="utf-8", errors="replace")
    line = {"id": id, "link": f"https://github.com/{id}"}
    it = things.get(file)
    kind = it and kinds.get(it.kind)
    if part:
        row = validate.parts(it.prose).get(part) if kind and "goal-delivered" in kind.rules else None
        if row is None:
            return {"id": id, "said": "not there"}
        proof = row.get("proof", "")
        state = "dropped" if validate.DROPPED.search(proof) else "landed" if validate.PROVEN.search(proof) else "open"
        return {**line, "type": "part", "state": state, "version": version(json.dumps(row)), "text": row.get("part", "")}
    title = re.search(r"^# +(.+)$", it.prose if it else text, re.M)
    state = it.fields.get(kind.lifecycle.field) if kind and kind.lifecycle else None
    return {**line, "type": it.kind if it else "file", "state": str(state or "no status"), "version": version(text), "text": title[1].strip() if title else file}


def version(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


repositories = {}
for id in json.load(sys.stdin)["ids"]:
    if known := ID.fullmatch(id):
        repositories.setdefault(known[1], {})[id] = (known[2], known[3])
    else:
        print(json.dumps({"id": id, "said": "not there"}))
with ThreadPoolExecutor(4) as several:
    for lines in several.map(about, repositories, repositories.values()):
        print("".join(json.dumps(line) + "\n" for line in lines), end="")
print(json.dumps({"said": "all"}))
