"""Route an event to the kinds that subscribe to it, within the manifest's caps, and trace each dispatch.

    python3 -m scripts.substrate.dispatch emit --event NAME --payload JSON [--portfolio ROOT] [--depth N]
    python3 -m scripts.substrate.dispatch subscriptions [--portfolio ROOT]
    python3 -m scripts.substrate.dispatch replay --trace FILE [--portfolio ROOT]
    python3 -m scripts.substrate.dispatch derived [RANGE] [--portfolio ROOT]

Dispatch is mechanism: it never decides when an event happens. A command, a hook or a person emits
one, and `derived` emits the events git history derives (events.py). A kind subscribes in its logic
file's `## Subscriptions` table (bind.read_logic), one row per event, handler and condition. For each
subscription to the event whose condition holds, in the order event, kind, handler, dispatch runs
the handler's script, `.claude/skills/<kind>/handlers/<handler>` with no extension, `.sh` or `.py`,
with the payload as JSON on stdin. A handler with no script is deferred: the agent that called
dispatch runs the kind's operation of that name. The manifest's caps bound one dispatch: at most
`max-fanout` handlers, no dispatch deeper than `max-depth`, and no handler run once the handlers have
created `max-stubs` new files. Each dispatch appends one JSON line to `.cache/substrate-dispatch.log`.

The root is `--portfolio`, else the nearest folder at or above the working one that holds
`.substrate/manifest.md`. An error prints `ERROR: ...` on stderr and exits 2. The event names, their
payloads, the condition grammar and the trace are skills/events/references/event-schema.md.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from . import bind, events, kindskill, parse
from .git import GitError
from .model import CAPS, EVENTS, Caps, Kind, Subscription

MANIFEST = ".substrate/manifest.md"
TRACE = ".cache/substrate-dispatch.log"
TIMEOUT = 30  # seconds a handler script may run
# The fields each event's payload must carry. A payload may carry more; they pass through.
PAYLOADS: dict[str, tuple[str, ...]] = {
    "document-created": ("path", "type"),
    "document-updated": ("path", "type", "changed-fields"),
    "link-created": ("from", "to", "field"),
    "entity-mentioned": ("entity-path", "in-doc-path"),
    "lifecycle-changed": ("path", "type", "from-status", "to-status"),
}
assert tuple(PAYLOADS) == EVENTS
# Folders whose files are not pages a handler creates: git's, the trace's, Claude's and Substrate's.
NOT_PAGES = frozenset({".git", ".cache", ".claude", ".substrate"})


class DispatchError(Exception):
    """The dispatch cannot run: a bad event, payload, host or trace. Nothing is traced."""


# ---------------------------------------------------------------- conditions


@dataclass(frozen=True)
class Condition:
    """A subscription's condition: `always`, a field compared with one value, or a field in a set."""

    op: str  # always, ==, != or in
    field: str = ""
    values: tuple[str, ...] = ()


COMPARE = re.compile(r'([\w-]+) *(==|!=) *("[^"]*"|[^\s"{}()]+)')
MEMBER = re.compile(r"([\w-]+) +in +\{([^{}()]*)\}")
LITERAL = re.compile(r'"([^"]*)"|([^\s,"]+)')


def condition(text: str) -> Condition:
    """The condition a subscription row holds. bind.read_logic already refused any other text."""
    if text == "always":
        return Condition("always")
    if m := COMPARE.fullmatch(text):
        return Condition(m[2], m[1], (m[3].strip('"'),))
    m = MEMBER.fullmatch(text)
    return Condition("in", m[1], tuple(quoted or bare for quoted, bare in LITERAL.findall(m[2])))


def shown(value: object) -> str:
    """A payload or frontmatter value as a condition compares it: text, with bools as YAML writes them."""
    return str(value).lower() if isinstance(value, bool) else str(value)


def value_of(name: str, payload: dict, root: Path, err: TextIO = sys.stderr) -> str | None:
    """The payload's field, else the field of the frontmatter of the file the payload's `path` names.
    A file the strict frontmatter reader cannot read has no fields, and dispatch warns with its path."""
    if name in payload:
        return shown(payload[name])
    path = payload.get("path")
    if not isinstance(path, str) or not (root / path).is_file():
        return None
    try:
        front = parse.read_document(root / path).frontmatter or {}
    except (parse.ParseError, OSError) as e:
        print(f"WARN: {path}: its frontmatter cannot be read ({e}), so the condition on `{name}` reads it as having no fields", file=err)
        return None
    return shown(front[name]) if name in front else None


def holds(c: Condition, payload: dict, root: Path, err: TextIO = sys.stderr) -> bool:
    if c.op == "always":
        return True
    got = value_of(c.field, payload, root, err)
    if c.op == "!=":
        return got != c.values[0]
    return got is not None and got in c.values


# ---------------------------------------------------------------- the host


@dataclass(frozen=True)
class Route:
    kind: Kind
    subscription: Subscription
    logic: str  # the logic file that declares it, from the root

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.subscription.event, self.kind.name, self.subscription.handler)


@dataclass(frozen=True)
class Host:
    root: Path
    caps: Caps = Caps()
    routes: tuple[Route, ...] = ()  # sorted by event, kind, handler
    kinds: dict[str, Kind] = field(default_factory=dict)

    @property
    def trace(self) -> Path:
        return self.root / TRACE


def find_root(start: Path) -> Path:
    """The nearest folder at or above `start` that holds a manifest."""
    for folder in (start, *start.parents):
        if (folder / MANIFEST).is_file():
            return folder
    raise DispatchError(f"no {MANIFEST} in {start} or any folder above it; run from inside a Substrate host, or pass --portfolio")


def _manifest(root: Path, err: TextIO):
    """The manifest. A cap that is not a whole number warns and keeps its default, as `check` reports it."""
    path = root / MANIFEST
    manifest, violations = bind.load_manifest(path, root)
    loose = [v for v in violations if v.rule_id == "field-type" and any(v.message.startswith(f"`{key}` ") for key in CAPS)]
    if manifest is None and violations and loose == violations:
        text = path.read_text(encoding="utf-8")
        for v in loose:
            key = v.message.split("`")[1]
            print(f"WARN: {MANIFEST}: {v.message}; dispatch uses the default {getattr(Caps(), CAPS[key])}", file=err)
            text = re.sub(rf"(?m)^{re.escape(key)}:.*\n", "", text, count=1)
        manifest, violations = bind.load_manifest(path, root, text)
    if manifest is None:
        raise DispatchError("the manifest does not load:\n" + "\n".join(f"  {v.file}: {v.message}" for v in violations))
    return manifest


def bad_subscriptions(path: Path) -> bool:
    """Whether a logic file's `## Subscriptions` table is itself what does not read."""
    try:
        rows = parse.read_document(path).table("Subscriptions", bind.SHORT)
        bind._subscriptions(rows or [], 1)
    except (parse.ParseError, bind.LogicError, OSError):
        return True
    return False


def load(root: Path, err: TextIO = sys.stderr) -> Host:
    """The host's caps and every subscription its kinds' logic files declare. A folder with no
    manifest is a host with no kinds. A bad subscription row stops the dispatch, naming its file
    and line. Any other kind that does not load is skipped, with a warning that names its file."""
    if not root.is_dir():
        raise DispatchError(f"portfolio not found: {root}")
    if not (root / MANIFEST).is_file():
        return Host(root)
    manifest = _manifest(root, err)
    kinds, _, violations = bind.load_kinds(manifest, root)
    logic = {bind.display(bind.logic_file(p), root): bind.logic_file(p) for p in manifest.kinds.values()}
    bad = [v for v in violations if v.file in logic and bad_subscriptions(logic[v.file])]
    if bad:
        raise DispatchError("a subscription row does not read:\n" + "\n".join(f"  {v.file}: {v.message}" for v in bad))
    for v in violations:
        print(f"WARN: {v.file}: {v.message}", file=err)
    lost = sorted(set(manifest.kinds) - set(kinds))
    if lost:
        print(f"WARN: dispatch skips {', '.join(f'`{k}`' for k in lost)}, which do not load, and routes the event to the other kinds; run check to see why", file=err)
    routes = [Route(k, s, bind.display(bind.logic_file(manifest.kinds[k.name]), root)) for k in kinds.values() for s in k.logic.subscriptions]
    return Host(root, manifest.caps, tuple(sorted(routes, key=lambda r: r.key)), kinds)


# ---------------------------------------------------------------- emit


def check_payload(event: str, payload: dict) -> None:
    if event not in PAYLOADS:
        raise DispatchError(f"unknown event '{event}'. Known events: {', '.join(EVENTS)}")
    missing = [k for k in PAYLOADS[event] if k not in payload]
    if missing:
        raise DispatchError(f"event '{event}' payload lacks {', '.join(repr(k) for k in missing)}; it needs {', '.join(repr(k) for k in PAYLOADS[event])}")


def script_for(root: Path, kind: str, handler: str) -> Path | None:
    base = root / ".claude" / "skills" / kindskill.skill(kind) / "handlers"
    return next((p for p in (base / handler, base / f"{handler}.sh", base / f"{handler}.py") if p.is_file() and os.access(p, os.X_OK)), None)


def pages(root: Path) -> set[str]:
    """The host's markdown files outside the folders that hold no pages."""
    out = set()
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in NOT_PAGES]
        out |= {os.path.join(folder, f) for f in files if f.endswith(".md")}
    return out


def deferred(route: Route) -> str:
    kind, handler = route.kind.name, route.subscription.handler
    where = f"the kind's `{handler}` operation" if handler in route.kind.operations else f"an operation the kind does not declare yet: add `## Operation: {handler}` to {route.logic}"
    return f"no backing script at .claude/skills/{kindskill.skill(kind)}/handlers/{handler}; consumer must invoke /{kindskill.skill(kind)} {handler}, {where}"


def run_handler(route: Route, script: Path, host: Host, payload: dict, depth: int, stubs_left: int, out: TextIO, err: TextIO) -> dict:
    base = {"type": route.kind.name, "handler": route.subscription.handler}
    env = os.environ | {"SUBSTRATE_PORTFOLIO": str(host.root), "SUBSTRATE_DISPATCH_DEPTH": str(depth + 1), "SUBSTRATE_STUBS_LEFT": str(stubs_left)}
    try:
        p = subprocess.run([str(script)], input=json.dumps(payload), text=True, capture_output=True, timeout=TIMEOUT, cwd=host.root, env=env)
    except subprocess.TimeoutExpired:
        return base | {"status": "timeout", "exit": None}
    except OSError as e:
        return base | {"status": "error", "error": str(e)}
    out.write(p.stdout)
    err.write(p.stderr)
    return base | {"status": "invoked", "exit": p.returncode}


def append(host: Host, event: str, payload: dict, handlers: list[dict], caps: dict) -> None:
    host.trace.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = json.dumps({"ts": ts, "event": event, "payload": payload, "handlers": handlers, "caps": caps}, sort_keys=True)
    with host.trace.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def emit(host: Host, event: str, payload: dict, depth: int = 0, out: TextIO = sys.stdout, err: TextIO = sys.stderr) -> dict:
    """Dispatch one event: select, cap, run or defer each handler, trace, and print the result."""
    check_payload(event, payload)
    caps: dict[str, object] = host.caps.json() | {"depth": depth, "stubs": 0}
    selected: list[Route] = []
    skipped: list[dict] = []
    handlers: list[dict] = []
    hits: list[str] = []
    if depth > host.caps.depth:
        hits.append("max-depth")
    else:
        for r in host.routes:
            if r.subscription.event != event:
                continue
            if holds(condition(r.subscription.condition), payload, host.root, err):
                selected.append(r)
            else:
                skipped.append({"type": r.kind.name, "handler": r.subscription.handler, "condition": r.subscription.condition, "reason": "condition-false"})
        if len(selected) > host.caps.fanout:
            hits.append("max-fanout")
            selected = selected[: host.caps.fanout]
    stubs = 0
    for r in selected:
        base = {"type": r.kind.name, "handler": r.subscription.handler}
        if stubs and stubs >= host.caps.stubs:
            handlers.append(base | {"status": "capped", "reason": f"the handlers before it created {stubs} new file(s), the max-stubs cap"})
            continue
        script = script_for(host.root, r.kind.name, r.subscription.handler)
        if script is None:
            handlers.append(base | {"status": "deferred", "reason": deferred(r), "stubs-left": host.caps.stubs - stubs})
            continue
        before = pages(host.root)
        handlers.append(run_handler(r, script, host, payload, depth, host.caps.stubs - stubs, out, err))
        stubs += len(pages(host.root) - before)
    if any(h["status"] == "capped" for h in handlers):
        hits.append("max-stubs")
    caps["stubs"] = stubs
    if hits:
        caps["hit"] = ", ".join(hits)
    append(host, event, payload, handlers, caps)
    result = {
        "event": event,
        "payload": payload,
        "depth": depth,
        "caps": caps,
        "selected": [{"type": r.kind.name, "handler": r.subscription.handler, "condition": r.subscription.condition} for r in selected],
        "skipped": skipped,
        "handlers": handlers,
    }
    out.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result


# ---------------------------------------------------------------- subscriptions, replay, derived


def subscriptions(host: Host) -> str:
    if not host.routes:
        return "(no subscriptions declared)\n"
    rows = [f"{r.kind.name:<16} {r.subscription.event:<19} {r.subscription.handler:<19} {r.subscription.condition}" for r in host.routes]
    head = [
        f"# {len(host.routes)} subscription(s) across {len({r.kind.name for r in host.routes})} type(s)",
        "",
        f"{'type':<16} {'event':<19} {'handler':<19} condition",
        f"{'-' * 16} {'-' * 19} {'-' * 19} {'-' * 19}",
    ]
    return "\n".join(head + rows) + "\n"


def replay(host: Host, trace: Path, out: TextIO = sys.stdout, err: TextIO = sys.stderr) -> None:
    """Emit again, at depth 0 and in order, each event a trace holds. The trace is read whole first,
    so replaying the live trace re-fires only the lines it held."""
    if not trace.is_file():
        raise DispatchError(f"trace file not found: {trace}")
    lines = trace.read_text(encoding="utf-8").splitlines()
    if trace.resolve() == host.trace.resolve():
        print(f"WARN: replaying the live trace at {trace}: each event replayed appends a line to it. Copy it first for a stable source.", file=err)
    records = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            records.append((n, json.loads(line)))
        except ValueError as e:
            raise DispatchError(f"trace line {n}: invalid JSON: {e}") from None
    for n, rec in records:
        if isinstance(rec, dict) and rec.get("event"):
            out.write(f"--- replay line {n}: {rec['event']} ---\n")
            emit(host, rec["event"], rec.get("payload") or {}, 0, out, err)


def from_derived(e: events.Event, status: str) -> tuple[str, dict] | None:
    """The dispatch event a derived event is, if any: a creation, an update or a status change."""
    if e.type is None or e.op in (events.Op.DELETED, events.Op.RENAMED):
        return None
    base = {"path": e.document, "type": e.type}
    if e.op is events.Op.CREATED:
        return "document-created", base
    move = next((c for c in e.changes if c.get("field") == status), None)
    if e.op is events.Op.STATUS_CHANGED and move:
        return "lifecycle-changed", base | {"from-status": move["from"], "to-status": move["to"]}
    return "document-updated", base | {"changed-fields": [c.get("field") or c.get("section") for c in e.changes]}


def derived(host: Host, rev_range: str | None, out: TextIO = sys.stdout, err: TextIO = sys.stderr) -> None:
    """Emit, at depth 0 and oldest first, the event each change git history derives is."""
    try:
        log = events.derive(host.root, rev_range)
    except GitError as e:
        raise DispatchError(str(e)) from None
    for e in log:
        kind = host.kinds.get(e.type or "")
        mapped = from_derived(e, kind.lifecycle.field if kind and kind.lifecycle else events.STATUS)
        if mapped:
            out.write(f"--- event {e.id}: {mapped[0]} ---\n")
            emit(host, *mapped, 0, out, err)


# ---------------------------------------------------------------- the command line


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dispatch", description="Route an event to the kinds that subscribe to it.")
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("emit", help="dispatch one event")
    e.add_argument("--event", required=True, help=f"one of {', '.join(EVENTS)}")
    e.add_argument("--payload", required=True, help="the payload, a JSON object")
    e.add_argument("--depth", type=int, default=0, help="how deep in a cascade this emit is: a handler that emits passes its own depth plus one")
    sub.add_parser("subscriptions", help="list every subscription, by event, kind and handler")
    r = sub.add_parser("replay", help="emit again each event a trace holds")
    r.add_argument("--trace", required=True, type=Path)
    d = sub.add_parser("derived", help="emit the events git history derives")
    d.add_argument("range", nargs="?", type=events.revision_range, help="a git revision range (default: all of HEAD)")
    for s in sub.choices.values():
        s.add_argument("--portfolio", type=Path, help=f"the host's root (default: the nearest folder holding {MANIFEST})")
    return p


def main(argv: list[str] | None = None, out: TextIO | None = None, err: TextIO | None = None) -> int:
    args = parser().parse_args(argv)
    out, err = out or sys.stdout, err or sys.stderr
    try:
        root = args.portfolio.resolve() if args.portfolio else find_root(Path.cwd())
        if args.command == "emit":
            try:
                payload = json.loads(args.payload)
            except ValueError as e:
                raise DispatchError(f"--payload is not valid JSON: {e}") from None
            if not isinstance(payload, dict):
                raise DispatchError("--payload must be a JSON object")
            check_payload(args.event, payload)
            emit(load(root, err), args.event, payload, args.depth, out, err)
        elif args.command == "subscriptions":
            out.write(subscriptions(load(root, err)))
        elif args.command == "replay":
            replay(load(root, err), args.trace, out, err)
        else:
            derived(load(root, err), args.range, out, err)
    except DispatchError as e:
        print(f"ERROR: {e}", file=err)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
