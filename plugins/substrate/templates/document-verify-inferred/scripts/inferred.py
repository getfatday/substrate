"""The inferred-marker queue of a Substrate host, and the two writes that drain it, one file each.

    python3 inferred.py -C ROOT queue [--kind KIND] [--path GLOB] [--today YYYY-MM-DD]
    python3 inferred.py -C ROOT confirm PATH
    python3 inferred.py -C ROOT correct PATH FIELD VALUE

`queue` prints, as JSON, every typed file whose frontmatter holds `inferred: true`, oldest first,
with the fields most likely filled by inference and the values each may take. It writes nothing.
`confirm` deletes the marker line from PATH. `correct` sets FIELD to VALUE in PATH, in the quoting
the old value used, then deletes the marker. Each changes PATH and no other file, leaves every
other byte as it was, and a second run with the same arguments changes nothing. Each prints
`{"path", "changed", "remaining"}`, where `remaining` counts the marked files left in the host.

A file is typed when the host's manifest binds it to a kind, as `check` binds it, so this reads the
host's own checker, `.substrate/substrate/`, and needs nothing installed. Exit 2, with the reason on
stderr and nothing written: the folder has no `.substrate/manifest.md` (Substrate is not set up),
the manifest does not load, or a write names a file, field or value the file's kind would refuse.
A refusal names what the kind accepts: its fields, an enum's values, or the ids a link may name.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

MANIFEST = ".substrate/manifest.md"
MARKER = re.compile(r"inferred:[ \t]*true[ \t]*")
KEY = re.compile(r"([A-Za-z0-9_-]+):(.*)")
LINKS = ("link", "links")


class Refused(Exception):
    """The run cannot act: the reason goes to stderr, and nothing is written."""


def checker(root: Path):
    """The host's own checker, else the one in the plugin that holds this template."""
    for home in (root / ".substrate", Path(__file__).resolve().parents[3] / "scripts"):
        if (home / "substrate" / "cli.py").is_file():
            sys.path.insert(0, str(home))
            import substrate.cli
            import substrate.model
            import substrate.parse
            import substrate.validate
            return substrate
    raise Refused(f"{root} holds no Substrate checker at .substrate/substrate/; materialize Substrate into it first")


@dataclass(frozen=True)
class Host:
    root: Path
    instances: tuple  # every typed file, as check reads it
    kinds: dict  # name -> Kind, the built-in kinds included
    discriminator: str
    s: object  # the checker package

    @classmethod
    def load(cls, root: Path) -> Host:
        root = root.resolve()
        if not (root / MANIFEST).is_file():
            raise Refused(f"Substrate is not set up in {root}: it has no {MANIFEST}, so no file is typed and none carries a marker to verify. Set it up with materialize, then define its kinds")
        s = checker(root)
        report = s.cli.check(root, root / MANIFEST)
        if report.manifest is None:
            raise Refused(f"{MANIFEST} does not load: " + "; ".join(report.lines()))
        return cls(root, report.instances, {**s.model.BUILTIN, **report.kinds}, report.manifest.discriminator, s)

    def instance(self, path: str):
        found = next((i for i in self.instances if i.path == path), None)
        if found is None:
            raise Refused(f"{path} is not a typed file: no collection of {MANIFEST} binds it and it names no kind")
        return found

    def marked(self) -> list:
        return [i for i in self.instances if i.frontmatter.get("inferred") is True]

    def ids(self, kind: str, but: str = "") -> list[str]:
        return sorted(i.id for i in self.instances if i.path != but and self.kinds.get(i.kind) and self.kinds[i.kind].is_a(kind))

    def field(self, inst, name: str) -> tuple[str, object] | None:
        """A frontmatter field the file's kind takes: (its type, the Field or None for a reserved one)."""
        kind = self.kinds[inst.kind]
        f = kind.field(name)
        if f is not None:
            return (f.type.value, f) if f.source is self.s.model.Source.FRONTMATTER else None
        return (self.s.model.RESERVED[name], None) if name in self.s.model.RESERVED else None


# The queue


def shown(value: object) -> object:
    return value.isoformat() if isinstance(value, datetime.date) else value


def dated(inst) -> tuple[datetime.date, str]:
    """When the file was made: its `created` field, else the day its mtime falls on, in UTC."""
    created = inst.frontmatter.get("created")
    if isinstance(created, datetime.date):
        return created, "created"
    if isinstance(created, str):
        try:
            return datetime.date.fromisoformat(created), "created"
        except ValueError:
            pass
    return datetime.datetime.fromtimestamp(inst.file.stat().st_mtime, datetime.timezone.utc).date(), "mtime"


def history(prose: str) -> str:
    """The text of the file's `## History` section, empty when it has none."""
    m = re.search(r"^## History[ \t]*$(.*?)(?=^## |\Z)", prose, re.M | re.S)
    return m.group(1) if m else ""


def candidates(host: Host, inst) -> list[dict]:
    """The fields most likely filled by inference: each link with a value, then each field the
    file's `## History` names; with neither, every link field the kind takes."""
    kind = host.kinds[inst.kind]
    links = [f.name for f in kind.fields if f.type.value in LINKS and f.source is host.s.model.Source.FRONTMATTER]
    links += [n for n, t in host.s.model.RESERVED.items() if t in LINKS and kind.field(n) is None]
    fm = inst.frontmatter
    picked = [(n, "a link with a value") for n in links if fm.get(n) not in (None, "", [])]
    told = history(inst.prose)
    picked += [(n, "named in ## History") for n in fm if n not in ("inferred", host.discriminator) and n not in dict(picked) and host.field(inst, n) and re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", told)]
    if not picked:
        picked = [(n, "a link field") for n in links]
    out = []
    for name, why in picked:
        type_, f = host.field(inst, name)
        if type_ == "enum":
            options = list(f.values)
        elif type_ in LINKS:
            options = host.ids(f.target) if f else host.ids(inst.kind, but=inst.path)
        else:
            options = []
        out.append({"field": name, "type": type_, "value": shown(fm.get(name)), "why": why, "options": options})
    return out


def matches(path: str, pattern: str) -> bool:
    """`--path`: a folder when it ends in `/`, else a file or a glob as a manifest writes one."""
    if pattern.endswith("/"):
        return path.startswith(pattern)
    return path == pattern or bool(re.fullmatch(glob(pattern), path))


def glob(pattern: str) -> str:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        else:
            c = pattern[i]
            out, i = out + ("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)), i + 1
    return out


def queue(host: Host, kind: str | None, path: str | None, today: datetime.date) -> dict:
    files = []
    for inst in host.marked():
        if kind and not host.kinds[inst.kind].is_a(kind):
            continue
        if path and not matches(inst.path, path.removeprefix("./")):
            continue
        day, by = dated(inst)
        title = inst.frontmatter.get("title")
        files.append({"path": inst.path, "kind": inst.kind, "title": title if isinstance(title, str) else inst.file.stem,
                      "created": day.isoformat(), "dated-by": by, "age-days": (today - day).days, "candidates": candidates(host, inst)})
    files.sort(key=lambda f: (f["created"], f["path"]))
    return {"count": len(files), "files": files}


# The writes


def frontmatter_lines(text: str) -> tuple[list[str], int, int]:
    """The file's lines and the range of its frontmatter: the first line after `---`, and the closing `---`."""
    lines = text.split("\n")
    if lines[0].removeprefix("\ufeff") != "---":
        raise Refused("the file has no frontmatter")
    end = next((n for n in range(1, len(lines)) if lines[n].rstrip(" ") == "---"), None)
    if end is None:
        raise Refused("the file's frontmatter is never closed")
    return lines, 1, end


def extent(lines: list[str], start: int, end: int, name: str) -> tuple[int, int] | None:
    """The lines a top-level key's value spans: its own line and the indented or `- ` lines below it."""
    for n in range(start, end):
        m = KEY.fullmatch(lines[n])
        if m and m.group(1) == name:
            last = n + 1
            while last < end and (lines[last][:1] in (" ", "\t") or lines[last].startswith("- ")):
                last += 1
            return n, last
    return None


def quote(value: str, style: str) -> str:
    return value if not style else style + (value.replace("\\", "\\\\").replace('"', '\\"') if style == '"' else value.replace("'", "''")) + style


def written(s, name: str, value: str, type_: str, old: str) -> str:
    """`name: value` as a frontmatter line, in the quoting the old value used. A value that plain
    YAML would read as something else is quoted. A list type takes comma-separated values."""
    old = old.strip()
    style = old[:1] if old[:1] in ('"', "'") else ""
    if old.startswith("[") and old[1:2] in ('"', "'"):
        style = old[1:2]
    many = type_ in ("links", "list") and ("," in value or type_ != "links" or old.startswith("["))
    items = [v.strip() for v in value.split(",")] if many else [value.strip()]

    def one(v: str) -> str:
        text = quote(v, style)
        return text if s.parse.parse_frontmatter(f"x: {text}").get("x") == v else quote(v, '"')

    try:
        return f"{name}: " + ("[" + ", ".join(one(v) for v in items) + "]" if many else one(items[0]))
    except s.parse.ParseError as e:
        raise Refused(f"`{value}` cannot be written as a frontmatter value: {e}") from None


def unmarked(lines: list[str], start: int, end: int) -> list[str]:
    return lines[:start] + [line for line in lines[start:end] if not MARKER.fullmatch(line)] + lines[end:]


def write(inst, new: str) -> bool:
    old = inst.file.read_text(encoding="utf-8")
    if new == old:
        return False
    inst.file.write_text(new, encoding="utf-8")
    return True


def confirm(host: Host, path: str) -> bool:
    inst = host.instance(path)
    lines, start, end = frontmatter_lines(inst.file.read_text(encoding="utf-8"))
    return write(inst, "\n".join(unmarked(lines, start, end)))


def correct(host: Host, path: str, name: str, value: str) -> bool:
    inst = host.instance(path)
    if name == "inferred":
        raise Refused("the marker is cleared by confirm, not set by correct")
    if name == host.discriminator:
        raise Refused(f"`{name}` names the file's kind, and a retype is not a correction")
    found = host.field(inst, name)
    if found is None:
        kind = host.kinds[inst.kind]
        takes = sorted(f.name for f in kind.fields if f.source is host.s.model.Source.FRONTMATTER)
        raise Refused(f"{inst.kind} declares no field `{name}`; it takes {', '.join(takes) or 'no frontmatter field'}, so {path} cannot take `{name}`")
    type_, f = found
    lines, start, end = frontmatter_lines(inst.file.read_text(encoding="utf-8"))
    span = extent(lines, start, end, name)
    old = KEY.fullmatch(lines[span[0]]).group(2) if span else ""
    line = written(host.s, name, value, type_, old)
    lines = lines[: span[0]] + [line] + lines[span[1]:] if span else lines[:end] + [line] + lines[end:]
    end = end - (span[1] - span[0]) + 1 if span else end + 1
    new = "\n".join(unmarked(lines, start, end))
    # Judge the value as check would read it, from the new text, before anything is written.
    raw, _, _ = host.s.parse.split_frontmatter(new)
    parsed = host.s.parse.parse_frontmatter(raw).get(name)
    ok = host.s.validate.TYPE_CHECKS[f.type](parsed, f) if f is not None else host.s.validate.RESERVED_CHECKS[type_][0](parsed)
    if not ok:
        want = f"one of {', '.join(f.values)}" if f is not None and f.values else f"a {type_}"
        raise Refused(f"`{name}` takes {want}, so {path} keeps its value")
    if f is not None and f.target and "link-unresolved" in host.kinds[inst.kind].rules:
        ids = host.ids(f.target)
        known = {host.s.validate.key(i) for i in ids}
        for v in parsed if isinstance(parsed, list) else [parsed]:
            if isinstance(v, str) and host.s.validate.key(v) not in known:
                raise Refused(f"`{name}` names `{v}`, which is no {f.target}; it takes one of {', '.join(ids) or f'no {f.target} yet'}, so {path} keeps its value")
    return write(inst, new)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="inferred", description="List and clear the inferred markers of a Substrate host's typed files.")
    parser.add_argument("-C", dest="root", type=Path, default=Path.cwd(), help="the host's root (default: the current folder)")
    sub = parser.add_subparsers(dest="op", required=True)
    q = sub.add_parser("queue", help="print the marked files, oldest first, as JSON; write nothing")
    q.add_argument("--kind", "--type", dest="kind", help="only files of this kind, or of a kind that extends it")
    q.add_argument("--path", help="only files at this path, under this folder (ending in /), or matching this glob")
    q.add_argument("--today", type=datetime.date.fromisoformat, default=None, help="the day ages count to (default: today, in UTC)")
    c = sub.add_parser("confirm", help="delete the marker from one file")
    c.add_argument("path")
    k = sub.add_parser("correct", help="set one field of one file, then delete its marker")
    k.add_argument("path")
    k.add_argument("field")
    k.add_argument("value")
    args = parser.parse_args(argv)
    try:
        host = Host.load(args.root)
        if args.op == "queue":
            today = args.today or datetime.datetime.now(datetime.timezone.utc).date()
            print(json.dumps(queue(host, args.kind, args.path, today), indent=1))
            return 0
        path = args.path.removeprefix("./")
        changed = confirm(host, path) if args.op == "confirm" else correct(host, path, args.field, args.value)
        print(json.dumps({"path": path, "changed": changed, "remaining": len(Host.load(args.root).marked())}))
        return 0
    except Refused as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
