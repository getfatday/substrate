"""`python3 .substrate/substrate guard`: the PreToolUse hook a host runs on Edit, Write and MultiEdit, and on Agent.

Claude Code sends the tool call as JSON on stdin. The guard works out the text the file would hold
once the tool runs, and refuses the call when that text breaks the file's kind in a way the file
did not break before, or leaves broken a part of the file the call changes:

    status-transition   the status moved further than one move of the kind's lifecycle, or a new
                        file starts in a state that is no start. An edit is one step, so the guard
                        refuses a move that skips a state, before `check` refuses the commit for it.
    kind-change         the discriminator names one kind before the call and another after it. A
                        retype swaps the lifecycle that governs the file, so it is never one edit.
    kind-unknown        the discriminator names no registered kind, and did not name it before. A
                        value no kind could have as its name is the file's own (bind.can_name).
    field-required, field-type, field-unknown, section-required, a frontmatter that no longer parses
                        each one the edit introduces, and each one the file had already in a part
                        the edit changes, the frontmatter or the body, unless the edit fixes one
                        of those. So an unrelated edit to a broken part is refused, and a broken
                        file can still be fixed one edit at a time.

It reads the kinds from the host's manifest at each call, so every lifecycle a kind declares is
guarded with nothing to regenerate. Links and bundle paths wait for `check`: an agent often writes
the file a link names after the link.

A session that has the operator's rules hands them on to each agent it starts, in the first line of the prompt
(`worker.md`). The guard refuses a start whose prompt has no such line, and says the line. Of 1,253 starts in our stored
runs 180 had none. 50 of those were right: an agent that tries a text must not know whose text it is. So a start whose
`description` begins with `Blind` goes ahead. Its agent never sees that field, and starts what it likes. A session that never read the rules, and a
host without the library, start what they like.

The verdict follows Claude Code's hook contract. A refusal is JSON on stdout,
`hookSpecificOutput.permissionDecision: deny` with the reason Claude reads, and exit 0. Anything
else is silence and exit 0, which decides nothing, so the call goes on to the permission check.
The guard's own failure is a traceback on stderr and exit 1: Claude Code reports a failed hook and
lets the call through. A manifest or a kind that does not load is a line on stderr and exit 1 too, since no edit can be
held to it, and the edit that mends it has to go through. A guard bug never blocks an edit, and a verdict never depends on an exit
code. The settings entry ends in `|| exit 1` because Python exits 2 when it cannot open the checker,
and a hook's exit 2 would read as a refusal.
"""
from __future__ import annotations

import json
import re
import traceback
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from . import bind, index, parse, routes, validate
from .files import ignored
from .model import BUILTIN, MANIFEST, Format, Instance, Kind, Role, Rule, Violation

TOOLS = ("Edit", "Write", "MultiEdit")
STARTS = ("Agent", "Task")  # the tool that starts an agent in a session, which was `Task` before Claude Code 2.1.63
RULED = b"worker.md before anything else"  # what a session has in its transcript once it has the rule
BLIND = "blind"
LINE = re.compile(r"^line \d+: ")  # how a violation in a file of rows says where it is
# The rules that read one file alone, by the part of the file each reads: the frontmatter, then the
# body. status-transition is replaced by the one-step rule below.
PARTS = (("field-required", "field-type", "field-unknown"), ("section-required",))
CHEAP = tuple(rule for part in PARTS for rule in part)
# The rule that only an edit can break. The guard reports the others as `check` does.
RULES = {"kind-change": Rule("An edit does not give a file another type.", "Another type brings other states and moves, so the file would skip the ones it was under.")}


@dataclass(frozen=True)
class Call:
    """What a file tool would do to one file."""

    path: Path  # absolute
    before: str | None  # the text now; None when the file does not exist
    after: str  # the text once the tool runs


def _replace(text: str, old: str, new: str, every: bool) -> str | None:
    """`text` with the edit applied as the Edit tool applies it, or None when the tool would refuse it."""
    count = text.count(old) if old else 0
    if count == 0 or (count > 1 and not every):
        return None
    return text.replace(old, new) if every else text.replace(old, new, 1)


def call(payload: object) -> Call | None:
    """The call the guard judges, or None: another tool, a file no kind reads, or an edit the tool would refuse."""
    if not isinstance(payload, dict) or payload.get("tool_name") not in TOOLS:
        return None
    args = payload.get("tool_input")
    path = args.get("file_path") if isinstance(args, dict) else None
    if not isinstance(path, str) or Format.of(path) is None:
        return None
    file = Path(path)
    before = file.read_text(encoding="utf-8") if file.is_file() else None
    if payload["tool_name"] == "Write":
        content = args.get("content")
        return Call(file, before, content) if isinstance(content, str) else None
    edits = args.get("edits") if payload["tool_name"] == "MultiEdit" else [args]
    text = before
    for e in edits if isinstance(edits, list) else []:
        old, new = e.get("old_string"), e.get("new_string")
        if not (isinstance(old, str) and isinstance(new, str)):
            return None
        if text is None:  # the Edit tool creates a missing file from an empty old_string
            text = new if old == "" else None
        else:
            text = _replace(text, old, new, e.get("replace_all") is True)
        if text is None:
            return None
    return Call(file, before, text) if text is not None and edits else None


def _checked(rel: str, root: Path, manifest) -> bool:
    """Whether `check` reads the file as an instance, as bind.scan decides."""
    folders = [rel[: i + 1] for i, ch in enumerate(rel) if ch == "/"]
    if ".git/" in folders or ignored(rel, [bind.glob_regex(g) for g in manifest.ignore]):
        return False
    ops = bind.operations(bind.display(manifest.path, root), [(n, bind.display(p, root)) for n, p in manifest.kinds.items()])
    if folders and folders[-1] in ops:
        return False
    definitions = {manifest.path, index.path(manifest), routes.path(manifest), *manifest.kinds.values()}
    return (root / rel).resolve() not in {p.resolve() for p in definitions}


def _document(text: str | None, format: Format) -> parse.Document | parse.Tsv | parse.ParseError | None:
    if text is None:
        return None
    try:
        return parse.parse_tsv(text) if format is Format.TSV else parse.parse_document(text)
    except parse.ParseError as e:
        return e


def _instance(rel: str, root: Path, kind: Kind, doc: parse.Document | parse.Tsv | parse.ParseError | None) -> Instance | parse.ParseError | None:
    if doc is None or isinstance(doc, parse.ParseError):
        return doc
    try:
        return bind.tsv_instance(root / rel, root, kind, doc) if isinstance(doc, parse.Tsv) else bind.instance(root / rel, root, kind, doc)
    except parse.ParseError as e:
        return e


def _states(states: tuple[str, ...]) -> str:
    return " or ".join(f"`{s}`" for s in states)


def step(rel: str, kind: Kind, before: Instance | None, after: Instance) -> Violation | None:
    """The status moved further than one move of the lifecycle, or a new file starts outside its starts."""
    life = kind.lifecycle
    values = kind.field(life.field).values if life else ()
    now = after.fields.get(life.field) if life else None
    if now not in values:
        return None  # no state, or one field-type reports
    if before is None:
        if now in life.starts:
            return None
        return Violation(rel, "status-transition", f"a new {kind.name} starts as {_states(life.starts)}, and this one starts as `{now}`", f"write it as {_states(life.starts)}, then move `{life.field}` one step at a time")
    was = before.fields.get(life.field)
    if was not in values or now == was or now in life.next(was):
        return None
    onward = life.next(was)
    rule = f"the {kind.name} lifecycle moves `{was}` only to {_states(onward)}" if onward else f"`{was}` is final in the {kind.name} lifecycle"
    message = f"`{life.field}` changes from `{was}` to `{now}` in one edit, and {rule}"
    chain = life.path(was, now)
    if chain:
        hint = f"move it one step at a time: set `{life.field}` to `{chain[0]}` first"
    elif onward:
        hint = f"set `{life.field}` back to `{was}`, or move it to {_states(onward)}"
    else:
        hint = f"set `{life.field}` back to `{was}`; `{was}` is final"
    return Violation(rel, "status-transition", message, hint)


def _context(root: Path, manifest, kinds: dict[str, Kind], kind: Kind, inst: Instance) -> validate.Context:
    """The context the cheap rules read. Only an overlay reads other files, through its `extends` link."""
    others: list[Instance] = []
    if kind.role is Role.OVERLAY:
        skip = {manifest.path, index.path(manifest), routes.path(manifest)} | set(manifest.kinds.values())
        others = [i for i in bind.scan(root, manifest, kinds, skip)[0] if i.path != inst.path]
    return validate.Context.of({**BUILTIN, **kinds}, [inst, *others], manifest.discriminator)


def _broken(inst: Instance, kind: Kind, ctx: validate.Context) -> set[Violation]:
    return {v for rule in CHEAP if rule in kind.rules for v in validate.RULES[rule].check(inst, kind, ctx)}


def _added(had: set[Violation], now: set[Violation]) -> set[Violation]:
    """What is broken now and was not before. A row that only moved to another line of its file adds nothing."""
    def told(v: Violation) -> tuple[str, str]:
        return v.rule_id, LINE.sub("", v.message)

    more = Counter(map(told, now)) - Counter(map(told, had))
    return {v for v in now - had if more[told(v)]}


def _kept(had: set[Violation], now: set[Violation], before: str, after: str) -> set[Violation]:
    """What the file had broken already in a part the call changes, when the call fixes none of it there."""
    changed = [b != a for b, a in zip(parse.split_frontmatter(before)[:2], parse.split_frontmatter(after)[:2])]
    out: set[Violation] = set()
    for part, rules in zip(changed, PARTS):
        old = {v for v in had if v.rule_id in rules}
        if part and old <= now:
            out |= old
    return out


def _named(doc: parse.Document | parse.Tsv | parse.ParseError | None, discriminator: str) -> str | None:
    """The kind the file's frontmatter names, if it names one."""
    value = (doc.frontmatter or {}).get(discriminator) if isinstance(doc, parse.Document) else None
    return None if value is None else str(value)


class Unjudged(Exception):
    """What an edit is held to does not read, and why."""


def verdict(root: Path, call: Call) -> list[Violation]:
    """What the call would break in its file that the file did not break before. Empty allows it. Raises Unjudged when the
    manifest or the file's kind does not load."""
    root = root.resolve()
    try:
        rel = call.path.resolve().relative_to(root).as_posix()
    except ValueError:
        return []
    path = root / ".substrate" / "manifest.md"
    if not path.is_file() or rel == bind.display(path, root):
        return []
    manifest, wrong = bind.load_manifest(path, root)
    if manifest is None:
        raise Unjudged("; ".join(f"{v.file}: {v.rule_id}: {v.message}" for v in wrong))
    if not _checked(rel, root, manifest):
        return []
    kinds, _, wrong = bind.load_kinds(manifest, root)
    format = Format.of(rel)
    after, before = _document(call.after, format), _document(call.before, format)
    key, every = manifest.discriminator, {**BUILTIN, **kinds}
    frontmatter = next((d.frontmatter for d in (after, before) if isinstance(d, parse.Document)), None)
    collections = [(bind.glob_regex(c.glob), c) for c in manifest.collections if bind.reads(kinds.get(c.kind), rel)]
    binding = bind.bind(rel, frontmatter, manifest.discriminator, collections)
    kind = binding and every.get(binding.kind)
    was, now = _named(before, key), _named(after, key)
    own = kind is not None and kind.field(key) is not None  # a field of the kind's own names no kind (D179)
    if was is not None and now is not None and was != now and not own and bind.can_name(was, every):
        return [Violation(rel, "kind-change", f"`{key}` changes from `{was}` to `{now}`, which swaps the kind that governs the file", f"set `{key}` back to `{was}`, or write the file anew as a `{now}` where that kind keeps its files")]
    if kind is None and binding is not None and binding.collection is None and now is not None and now != was and bind.can_name(now, every):
        return [Violation(rel, "kind-unknown", f"`{key}: {now}` names no registered kind", f"define `{now}` first, or fix `{key}`")]
    if kind is None and binding is not None and binding.kind in manifest.kinds:
        raise Unjudged("; ".join(f"{v.file}: {v.rule_id}: {v.message}" for v in wrong))
    if kind is None or kind is MANIFEST:
        return []
    new, old = _instance(rel, root, kind, after), _instance(rel, root, kind, before)
    if isinstance(new, parse.ParseError):
        if isinstance(old, parse.ParseError):
            return []
        return [Violation(rel, bind.PARSE_RULES[type(new)], str(new), bind.PARSE_HINTS[type(new)])]
    found = _broken(new, kind, _context(root, manifest, kinds, kind, new))
    if isinstance(old, Instance):
        had = _broken(old, kind, _context(root, manifest, kinds, kind, old))
        found = _added(had, found) | _kept(had, found, call.before, call.after)
    moved = step(rel, kind, old if isinstance(old, Instance) else None, new) if "status-transition" in kind.rules else None
    if moved is not None and not isinstance(old, parse.ParseError):
        found.add(moved)
    return sorted(found)


def unruled(root: Path, payload: object) -> str:
    """Why a session may not start this agent: it has the operator's rules, and the prompt does not hand them on. Empty allows it."""
    if not isinstance(payload, dict) or payload.get("tool_name") not in STARTS:
        return ""
    args, transcript = payload.get("tool_input") or {}, Path(str(payload.get("transcript_path") or ""))
    if "worker.md" in str(args.get("prompt") or "").strip().partition("\n")[0] or str(args.get("description") or "").casefold().startswith(BLIND):
        return ""
    if agent := payload.get("agent_id"):  # an agent of the session starts one. Its own words are beside the session's
        transcript = transcript.with_suffix("") / "subagents" / f"agent-{agent}.jsonl"
    rules = validate.find(root, validate.OPERATOR)
    if not rules or not transcript.is_file():
        return ""
    with open(transcript, "rb") as lines:
        if not any(RULED in line for line in lines):
            return ""
    return (f"Substrate's guard stopped this start: the prompt does not give the agent the operator's rules. Start it again with this as the first line:\n{validate.hand_on(root, rules)}\n"
            "Only for an agent that has to know nothing of the workflow, such as one that tries a text, leave the line out and begin `description` with `Blind: `.")


def refusal(violations: list[Violation]) -> str:
    lines = [f"{v.file}: {v.rule_id}: {v.message}. Fix: {v.fix_hint}." for v in violations]
    return "\n".join(["Substrate's guard refused this edit, since it breaks the file's kind:", *lines])


def deny(reason: str) -> dict:
    """The PreToolUse output that refuses the call, with the reason Claude reads."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def main(root: Path, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    """Read a hook payload, and print a refusal when the call breaks its file. Exit 1 only when it could not judge the call."""
    try:
        payload = json.load(stdin)
        c = call(payload)
        found = verdict(root, c) if c else []
        reason = refusal(found) if found else unruled(root, payload)
    except Unjudged as e:
        stderr.write(f"substrate guard: this edit goes ahead unchecked, since {e}. Run `python3 .substrate/substrate check` for the fix.\n")
        return 1
    except Exception:
        stderr.write("substrate guard: the guard failed, so the call goes ahead unchecked.\n" + traceback.format_exc())
        return 1
    if reason:
        stdout.write(json.dumps(deny(reason)) + "\n")
    return 0
