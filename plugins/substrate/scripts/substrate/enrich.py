"""Find the links a file of a type ought to have, and write the ones a person confirms.

`python3 -m scripts.substrate enrich [--root ROOT] [--manifest PATH] --kind NAME [--field NAME]`, where `--type` is another name for `--kind`
`python3 -m scripts.substrate enrich [--root ROOT] --apply FILE [--dry-run]`

Propose values for a kind's link fields, and write the ones a person confirms.

A scan reads every file `check` binds to the kind outside `.claude/` and `.substrate/`, the scope
lint and its scanners read too, and, for each frontmatter link field the kind declares (its
relationships), judges the value:

    missing      the field is unset: propose the id of the best-matching instance of the target
                 kind, scored from the file's name and its other values, or a new target named
                 from the file when nothing scores enough.
    unresolved   the value names no instance, as a wikilink (`[[x]]`, `[[path/x|alias]]`) or a
                 path (`Projects/x`) does: propose the id it means when one exists, else a new
                 target by that name.
    resolved     the value names an instance: nothing to propose.

A link names an id, an instance's `name` field or else its file's stem (validate.key), so a
proposal's value is an id. The scan prints the proposals as YAML, each `confirmed: false`, and
writes nothing.

The kind's logic file, `<kind>/logic.md` beside its definition, tunes the scan through its
`## Enrichment` table (`setting`, `value`): `stopwords`, `score_threshold`, `skip_fields` and
`extra_weight`. A setting enrich cannot read keeps its default and is named on stderr.

--apply reads an edited proposals file and writes each `confirmed: true` proposal: the field's
new value and `inferred: true`, which marks the file for a person to confirm. A link that changed
since the scan stays as it is, and the proposal for it is an error. A proposal to
create a target writes a new file of the target kind where the manifest places that kind, in the
first state of its lifecycle. --dry-run counts without writing. Applying a file twice leaves the
host as applying it once does.

Exit 0 on success, 1 when a proposal could not be applied, 2 when the run cannot start.
"""
from __future__ import annotations

import argparse
import enum
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

from . import bind, index, lint, parse, routes
from .model import Field, FieldType, Instance, Kind, Manifest, Source
from .validate import asked, key, link_items, number

HEADER = "# Substrate enrichment proposals"
KEYS = ("instance_file", "kind", "field", "current_value", "proposed_value", "proposed_create", "reason", "confidence", "confirmed")
# Fields that say when or how a file was made, never what it is about, so they give no hints.
NOT_HINTS = frozenset({"created", "inferred"})
WIKILINK = re.compile(r"\[\[([^\]|]*)(?:\|([^\]]*))?\]\]")
TOKEN = re.compile(r"token:([a-z]+):\s*(-?[0-9]+)")


class EnrichError(Exception):
    """The run cannot start: no host, no manifest, or no such kind."""


# ---------------------------------------------------------------- settings


@dataclass(frozen=True)
class Settings:
    """How a scan scores, from the kind's `## Enrichment` table; each unset setting its default."""

    stopwords: frozenset[str] = frozenset()
    score_threshold: int = 30
    skip_fields: frozenset[str] = frozenset()
    extra_weight: tuple[tuple[str, int], ...] = ()  # (token, weight), from `token:<word>: <n>` entries


DEFAULTS = Settings()


def _words(value: str) -> list[str]:
    inner = value.strip()
    inner = inner[1:-1] if inner.startswith("[") and inner.endswith("]") else inner
    return [w.strip().strip("\"'") for w in inner.split(",") if w.strip()]


EMPTY = "`## Enrichment` holds no setting, so enrich scans with its defaults"  # D27: a warning in check and enrich


def settings(table: Mapping[str, str]) -> tuple[Settings, list[str]]:
    """The settings a table holds, and a warning for each entry that keeps its default."""
    found: dict[str, object] = {}
    warnings: list[str] = []
    for name, value in table.items():
        if name in ("stopwords", "skip_fields"):
            words = _words(value)
            if words:
                found[name] = frozenset(w.lower() if name == "stopwords" else w for w in words)
            else:
                warnings.append(f"`{name}` has no value, so the default holds")
        elif name == "score_threshold":
            if parse.INT.fullmatch(value.strip()):
                found[name] = int(value)
            else:
                warnings.append(f"`{name}` is `{value}`, not a whole number, so the default {DEFAULTS.score_threshold} holds")
        elif name == "extra_weight":
            entries = [e for e in value.split(",") if e.strip()]
            weights = [m for e in entries if (m := TOKEN.fullmatch(e.strip()))]
            if len(weights) < len(entries) or not entries:
                warnings.append(f"`{name}` holds `{value}`; each entry is `token:<word>: <weight>`, and the rest are ignored")
            if weights:
                found[name] = tuple((m[1], int(m[2])) for m in weights)
        else:
            warnings.append(f"`{name}` is not a setting enrich reads (stopwords, score_threshold, skip_fields, extra_weight), so it is ignored")
    return Settings(**found), warnings


# ---------------------------------------------------------------- matching


class Confidence(enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tokens(s: str) -> set[str]:
    """Alphabetic runs only, so a date or a number never counts toward a match."""
    return set(re.findall(r"[a-z]+", s.lower()))


@dataclass(frozen=True)
class Match:
    target: str
    score: int
    reason: str

    @property
    def confidence(self) -> Confidence:
        return Confidence.HIGH if self.score >= 60 else Confidence.MEDIUM if self.score >= 30 else Confidence.LOW


def best(hints: list[str], targets: list[str], config: Settings) -> Match | None:
    """The best-scoring target id for the hints, or None when none reaches the threshold."""
    joined = slug(" ".join(hints))
    source = {t for h in hints for t in tokens(h) if t not in config.stopwords and len(t) > 2}
    scored = []
    for target in targets:
        simple, own = slug(target), tokens(target) - config.stopwords
        score, why = 0, []
        if joined and joined == simple:
            score, why = 100, ["slug_exact"]
        elif simple and simple in joined:
            score, why = 60, ["source_contains_target"]
        elif joined and joined in simple:
            score, why = 40, ["target_contains_source"]
        common = source & own
        if len(common) >= 2:
            score += 20 + 10 * len(common)
            why.append(f"token_overlap({','.join(sorted(common))})")
        elif len(common) == 1 and len(tok := next(iter(common))) > 3:
            score += 15
            why.append(f"token_{tok}")
        for word, weight in config.extra_weight:
            if word in own:
                score += weight
                why.append(f"pref_{word}")
        if score > 0:
            scored.append((score, target, " + ".join(why) or "weak"))
    if not scored:
        return None
    score, target, reason = max(scored)
    return Match(target, score, reason) if score >= config.score_threshold else None


# ---------------------------------------------------------------- the host


@dataclass(frozen=True)
class Host:
    root: Path
    manifest: Manifest
    kinds: dict[str, Kind]
    instances: tuple[Instance, ...]
    broken: Mapping[str, str]  # a kind definition or logic file that does not load -> why
    linkable: tuple[Instance, ...] = ()  # everything a link may name: every instance and kind definition
    unread: tuple[str, ...] = ()  # the files `check` cannot read

    @classmethod
    def load(cls, root: Path, manifest_path: Path | None = None) -> Host:
        if not root.is_dir():
            raise EnrichError(f"{root} is not a folder")
        root = root.resolve()
        path = (manifest_path or root / ".substrate" / "manifest.md").resolve()
        if not path.is_file():
            raise EnrichError(f"no manifest at {path}")
        manifest, found = bind.load_manifest(path, root)
        if manifest is None:
            raise EnrichError("the manifest does not load: " + "; ".join(f"{v.file}: {v.message}" for v in found))
        kinds, definitions, broken = bind.load_kinds(manifest, root)
        skip = {manifest.path, index.path(manifest), routes.path(manifest)} | set(manifest.kinds.values())
        instances, scanned, _ = bind.scan(root, manifest, kinds, skip)
        return cls(root, manifest, kinds, tuple(i for i in instances if lint.in_scope(i.path)), {v.file: v.message for v in broken},
                   (*definitions, *instances), tuple(v.file for v in scanned if v.rule_id in bind.PARSE_RULES.values() and lint.in_scope(v.file)))

    def kind(self, name: str) -> Kind:
        if name in self.kinds:
            return self.kinds[name]
        if name in self.manifest.kinds:
            files = {bind.display(p, self.root) for p in (self.manifest.kinds[name], bind.logic_file(self.manifest.kinds[name]))}
            why = "; ".join(f"{f}: {m}" for f, m in self.broken.items() if f in files) or "it or a kind it extends does not load"
            raise EnrichError(f"kind `{name}` does not load ({why}); run check and fix it")
        raise EnrichError(f"`{name}` is no kind the manifest registers; it registers {', '.join(sorted(self.manifest.kinds)) or 'none'}")

    def of(self, target: str) -> list[Instance]:
        """The instances a link to `target` may name: its own and those of kinds that extend it."""
        return [i for i in self.instances if (k := self.kinds.get(i.kind)) is not None and k.is_a(target)]


def links(kind: Kind) -> tuple[Field, ...]:
    """The link fields enrich can write: the kind's relationships held in frontmatter."""
    return tuple(f for f in kind.links if f.source is Source.FRONTMATTER)


# ---------------------------------------------------------------- scan


@dataclass(frozen=True)
class Proposal:
    instance_file: str
    kind: str
    field: str
    current_value: str | None
    proposed_value: str | None
    proposed_create: str | None
    reason: str
    confidence: Confidence


def meant(value: str) -> str:
    """The name an unresolved link value means: a wikilink's target, a path's last part."""
    m = WIKILINK.fullmatch(value.strip())
    name = (m[1] if m else value).strip().strip("/")
    parts = [p for p in name.split("/") if p]
    if len(parts) > 1 and parts[-1] == "index":
        parts.pop()
    return parts[-1] if parts else ""


def _hints(inst: Instance, kind: Kind, discriminator: str) -> list[str]:
    """What a file says about itself: its name, then each value that is not a link or a state."""
    skip = {f.name for f in kind.links} | NOT_HINTS | {discriminator} | ({kind.lifecycle.field} if kind.lifecycle else set())
    out = [inst.file.stem]
    for name, value in inst.frontmatter.items():
        if name in skip:
            continue
        out += [value] if isinstance(value, str) else [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
    return out


def title(stem: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"[-_]+", stem) if w)


def _proposal(inst: Instance, kind: Kind, f: Field, current: str | None, value: str | None, create: str | None, reason: str, confidence: Confidence) -> Proposal:
    return Proposal(inst.path, kind.name, f.name, current, value, f"{f.target}:{create}" if create else None, reason, confidence)


def propose(host: Host, inst: Instance, kind: Kind, config: Settings, only: str | None = None) -> Iterator[Proposal]:
    hints = _hints(inst, kind, host.manifest.discriminator)
    for f in links(kind):
        if (only and f.name != only) or f.name in config.skip_fields:
            continue
        named = {key(t.id) for t in host.of(f.target)}  # what check resolves, the file itself included
        carried = Counter(number(t.id) for t in host.of(f.target) if number(t.id))  # and a number one file carries (D215)
        ids = {key(t.id): t.id for t in host.of(f.target) if t.file != inst.file}  # what a proposal may name
        value = inst.frontmatter.get(f.name)

        made = partial(_proposal, inst, kind, f)
        if value in (None, "", []):
            match = best(hints, sorted(set(ids.values())), config)
            if match:
                yield made(None, match.target, None, f"fuzzy_match: {match.reason}", match.confidence)
            else:
                yield made(None, None, title(inst.file.stem), "no_match: propose creating a new target", Confidence.NONE)
            continue
        for item in link_items(value, f.type is FieldType.LINKS):
            if key(item) in named or (n := asked(item)) and sum(count for own, count in carried.items() if n.names(own)) == 1:
                continue
            name, form = meant(item), "wikilink" if WIKILINK.fullmatch(item.strip()) else "link"
            if key(name) in ids:
                yield made(item, ids[key(name)], None, f"normalize_legacy_{form}", Confidence.HIGH)
            elif name:
                yield made(item, None, name, f"legacy_{form}_points_to_nonexistent_target", Confidence.LOW)


def scan(host: Host, kind_name: str, only: str | None = None) -> tuple[list[Proposal], list[str]]:
    """Every proposal for the kind's instances, and the warnings its settings give."""
    kind = host.kind(kind_name)
    config, warnings = settings(kind.logic.enrichment or {})
    if kind.logic.enrichment == {}:
        warnings.append(EMPTY)
    where = bind.display(bind.logic_file(host.manifest.kinds[kind_name]), host.root)
    warnings = [f"{where}: {w}" for w in warnings]
    if not links(kind):
        warnings.append(f"kind `{kind_name}` declares no link field in frontmatter, so there is nothing to enrich")
    elif only and only not in {f.name for f in links(kind)}:
        raise EnrichError(f"`{only}` is no link field of {kind_name}; its link fields are {', '.join(f.name for f in links(kind))}")
    out = [p for inst in host.instances if inst.kind == kind_name for p in propose(host, inst, kind, config, only)]
    return out, warnings


# ---------------------------------------------------------------- the proposals file


def scalar(value: object) -> str:
    """A YAML value enrich writes and reads back: null, a bool, a plain word or path, else JSON."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][\w./-]*", value) and value not in parse.RESERVED and not parse.INT.fullmatch(value):
        return value
    return json.dumps(value)


def unscalar(text: str) -> object:
    text = text.strip()
    if text.startswith(("\"", "[")):
        return json.loads(text)
    text = re.sub(r"\s+#.*$", "", text)
    return {"null": None, "true": True, "false": False}.get(text, text)


def render(proposals: list[Proposal], kind: str) -> str:
    lines = [HEADER, f"# {len(proposals)} proposals for {kind}. Change `confirmed: false` to true to apply one, then run enrich --apply.", "", "proposals:"]
    for p in proposals:
        d = {**asdict(p), "confidence": p.confidence.value, "confirmed": False}
        lines.append(f"  - instance_file: {scalar(d['instance_file'])}")
        lines += [f"    {k}: {scalar(d[k])}" for k in KEYS[1:]]
        lines.append("")
    return "\n".join(lines) + "\n"


def read_proposals(text: str) -> list[dict]:
    """The proposal blocks of a proposals file, each key's value read back as written."""
    out = []
    for block in re.split(r"^\s*-\s*instance_file:", text, flags=re.MULTILINE)[1:]:
        lines = block.split("\n")
        found = {"instance_file": unscalar(lines[0])}
        for line in lines[1:]:
            m = re.match(r"\s{4,}([a-z_]+):\s*(.*)$", line)
            if m:
                found[m[1]] = unscalar(m[2])
        out.append(found)
    return out


# ---------------------------------------------------------------- apply


@dataclass
class Tally:
    applied: int = 0
    skipped: int = 0
    created: int = 0
    errors: list[str] = field(default_factory=list)

    def line(self) -> str:
        n = len(self.errors)
        return f"enrich: applied {self.applied}, skipped {self.skipped}, created {self.created}, {n} error{'' if n == 1 else 's'}"


def new_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def place(host: Host, kind: Kind, ident: str) -> tuple[str, dict[str, object]]:
    """Where a new instance of the kind goes and the frontmatter that binds it there, from the
    manifest: a collection's path, else a collection's `<folder>/*.md` glob, else the folder of
    the kind's other instances, bound by the discriminator."""
    fm: dict[str, object] = {}
    path = None
    for c in host.manifest.collections:
        if c.kind != kind.name:
            continue
        if c.path and len(c.key) == 1:
            path, fm = c.place({c.key[0]: ident}), {c.key[0]: ident}
        elif re.fullmatch(r"(?:[^*?\[\]]+/)?\*\.md", c.glob):
            path = c.glob.replace("*.md", f"{ident}.md")
        if path:
            break
    if path is None:
        folders = sorted({str(Path(i.path).parent) for i in host.instances if i.kind == kind.name})
        if not folders:
            raise ValueError(f"no place for a new {kind.name}: add a Collections row for it with a path, such as `{kind.name}s/{{name}}.md`")
        path = (Path(folders[0]) / f"{ident}.md").as_posix()
    if bind.bind(path, {}, host.manifest.discriminator, [(bind.glob_regex(c.glob), c) for c in host.manifest.collections]) is None:
        fm = {host.manifest.discriminator: kind.name, **fm}
    if kind.lifecycle and kind.lifecycle.starts:
        fm[kind.lifecycle.field] = kind.lifecycle.starts[0]
    return path, fm


def with_fields(text: str, values: Mapping[str, object]) -> str:
    """The file with each frontmatter key set to its value, every other line kept."""
    raw, body, _ = parse.split_frontmatter(text)
    lines = raw.split("\n") if raw else []
    for name, value in values.items():
        line = f"{name}: {scalar(value)}"
        at = next((n for n, l in enumerate(lines) if re.match(rf"{re.escape(name)}\s*:", l)), None)
        if at is None:
            lines.append(line)
            continue
        end = at + 1
        while end < len(lines) and (lines[end].startswith((" ", "\t", "-")) or not lines[end].strip()):
            end += 1
        lines[at:end] = [line]
    out = "---\n" + "\n".join(lines) + "\n---\n" + (body if raw is not None else "\n" + body)
    parse.parse_document(out)  # refuse to write a file that no longer parses
    return out


def changed(path: Path, f: Field, old: object, value: str) -> bool:
    """Whether the file holds another link than `old`, which the scan saw, and not yet `value`. A list takes one more link."""
    held = [v for v in link_items((parse.read_document(path).frontmatter or {}).get(f.name), f.type is FieldType.LINKS) if v]
    return value not in held and (old not in held if old else bool(held) and f.type is FieldType.LINK)


def apply(host: Host, proposals: list[dict], dry_run: bool = False) -> Tally:
    tally = Tally()
    writes: dict[Path, str] = {}
    for p in proposals:
        if p.get("confirmed") is not True:
            tally.skipped += 1
            continue
        try:
            path = host.root / str(p.get("instance_file") or "")
            if not path.is_file():
                raise ValueError(f"instance not found: {p.get('instance_file')}")
            kind = host.kind(str(p.get("kind")))
            f = next((f for f in links(kind) if f.name == p.get("field")), None)
            if f is None:
                raise ValueError(f"{p['instance_file']}: `{p.get('field')}` is no link field of {kind.name}")
            value, create, target = p.get("proposed_value"), p.get("proposed_create"), None
            if not value and create:
                target_name, _, name = str(create).partition(":")
                target = host.kind(target_name)
                value = new_id(name)
                if not value:
                    raise ValueError(f"{p['instance_file']}: `{create}` names no target")
            if value and changed(path, f, p.get("current_value"), str(value)):
                raise ValueError(f"{p['instance_file']}: `{f.name}` changed since the scan, so it stays as it is. Scan again for a new proposal")
            if target:
                rel, fm = place(host, target, value)
                new = host.root / rel
                if not new.exists() and new not in writes:
                    writes[new] = with_fields(f"# {name}\n", {**fm, "inferred": True})
                    tally.created += 1
            if not value:
                raise ValueError(f"{p['instance_file']}: the proposal for `{f.name}` holds no value and nothing to create")
            text = writes.get(path) or path.read_text(encoding="utf-8")
            current = (parse.parse_document(text).frontmatter or {}).get(f.name)
            if f.type is FieldType.LINKS:
                items = [v for v in link_items(current) if v]
                old = p.get("current_value")
                items = [str(value) if v == old else v for v in items] if old in items else items + ([str(value)] if str(value) not in items else [])
                value = items
            writes[path] = with_fields(text, {f.name: value, "inferred": True})
            tally.applied += 1
        except (ValueError, EnrichError, parse.ParseError) as e:
            tally.errors.append(str(e))
    if not dry_run:
        for path, text in writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return tally


# ---------------------------------------------------------------- the command


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="substrate enrich", description="Propose values for a kind's link fields, and apply the confirmed ones.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the host repository (default: the current folder)")
    parser.add_argument("--manifest", type=Path, help="the manifest (default: ROOT/.substrate/manifest.md)")
    parser.add_argument("--kind", "--type", dest="kind", help="the kind whose instances to scan (--type is another name for it)")
    parser.add_argument("--field", help="scan only this link field")
    parser.add_argument("--apply", type=Path, metavar="FILE", help="write the confirmed proposals of a proposals file")
    parser.add_argument("--dry-run", action="store_true", help="with --apply: count what would change and write nothing")
    args = parser.parse_args(argv)
    try:
        if not args.apply and not args.kind:
            raise EnrichError("name a --kind to scan, or --apply a proposals file")
        host = Host.load(args.root, args.manifest)
        if args.apply:
            if not args.apply.is_file():
                raise EnrichError(f"no proposals file at {args.apply}")
            tally = apply(host, read_proposals(args.apply.read_text(encoding="utf-8")), args.dry_run)
            for e in tally.errors:
                print(f"enrich: error: {e}", file=sys.stderr)
            print(tally.line() + (" (dry run, nothing written)" if args.dry_run else ""))
            return 1 if tally.errors else 0
        proposals, warnings = scan(host, args.kind, args.field)
    except EnrichError as e:
        print(f"enrich: {e}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"enrich: warning: {w}", file=sys.stderr)
    sys.stdout.write(render(proposals, args.kind))
    return 0


if __name__ == "__main__":
    sys.exit(main())
