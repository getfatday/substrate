"""Provenance: where a file in a host came from, stamped into the file itself.

A run writes a stamp as the last line of the file, after a blank line, in the file's own comment
syntax. A reader takes the last stamp line wherever it is, so lines an owner adds after it stay part
of the text, and the copy reads as edited instead of losing where it came from.

    <!-- substrate-provenance {"factory": "substrate", "factory-version": "0.1.0", ...} -->   (.md)
    # substrate-provenance {"factory": "substrate", "factory-version": "0.1.0", ...}         (.py, .yml, pre-commit)

It covers one artifact: a single file, or a folder whose entry file carries the stamp for every
file in it (covered()). A folder's entry is a skill bundle's SKILL.md, the routing table at the
root of a rendered library (rendered.py), or an adapter's typed file, beside its folder. The other files of a folder are copied byte for byte,
because a stamp would change what they mean (expected outputs, JSON, data, a license).

    factory          the plugin the source comes from, as its plugin.json names it
    factory-version  that plugin's version
    source           the entry's path inside the plugin
    tier             plugin | materialized | generated | detached
    generated-at     when the factory wrote it, UTC, to the second
    source-hash      digest() of the artifact's files as the factory wrote them, the entry
                     without its stamp. A copy that no longer hashes to it was edited by hand,
                     unless only its line endings became Windows ones (pristine()).

Substrate writes only this form. It also reads the document plugin's two (plugin_form()), so a
host that took artifacts from that plugin can upgrade: a skill's or command's stamp in its
frontmatter, and a script's in a header block between `# --- <factory>:provenance ---` and
`# --- end provenance ---`. Their `materialized` date stands for generated-at, `tier`'s
`2-materialized` for materialized, `3` for generated, `1-plugin` and `2-plugin` for plugin, and
`provenance: detached` for detached. They hold no hash, so such a copy never reads as unedited, and
upgrade keeps one that differs from what its source writes until a person takes the source's
version. The plugin's generator-version and type-definition fields are not read: one version, and
the hash of what was written, cover what they did.
"""
from __future__ import annotations

import enum
import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath


class Form(enum.Enum):
    """Where a stamp sits in its file."""

    LINE = "line"  # Substrate's: the last line
    FRONTMATTER = "frontmatter"  # the document plugin's, in a skill's or command's frontmatter
    HEADER = "header"  # the document plugin's, in a script's header block


class Tier(enum.Enum):
    PLUGIN = "plugin"  # lives only in the plugin
    MATERIALIZED = "materialized"  # copied from the plugin into the host
    GENERATED = "generated"  # written by the factory from the host's own input
    DETACHED = "detached"  # the host owns it, and the factory leaves it alone


KEYS = ("factory", "factory-version", "source", "tier", "generated-at", "source-hash")
BUNDLE = "SKILL.md"  # a bundle's entry file: its stamp covers its whole folder
LIBRARY = "routes.md"  # a rendered library's entry, its routing table: its stamp covers the library's folder
FOLDERS = (BUNDLE, LIBRARY)  # the entries whose stamp covers their folder
ADAPTERS = "adapters"  # the folder whose typed files cover the folder beside each, where its programs are (systems.py)
MARKER = "substrate-provenance"
# The comment that holds a stamp, per file suffix, or per name for a file without one: (opening,
# closing). A git hook has no suffix, and git runs it by name.
SYNTAX = {".md": ("<!-- ", " -->"), ".py": ("# ", ""), ".yml": ("# ", ""), "pre-commit": ("# ", "")}
HASH = re.compile(r"sha256:[0-9a-f]{64}")
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
VERSION = re.compile(r"(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")


class StampError(ValueError):
    """A file ends in a provenance line that does not parse."""


@dataclass(frozen=True)
class Provenance:
    factory: str
    factory_version: str
    source: str
    tier: Tier
    generated_at: str
    source_hash: str  # empty in the document plugin's forms, which hold none
    form: Form = Form.LINE

    def __post_init__(self) -> None:
        for key, value in zip(KEYS, (self.factory, self.factory_version, self.source)):
            if not isinstance(value, str) or not value or "\n" in value:
                raise StampError(f"`{key}` must be a non-empty line of text")
        if not isinstance(self.generated_at, str) or not WHEN.fullmatch(self.generated_at):
            raise StampError(f"`generated-at` is {self.generated_at!r}, not a UTC time such as 2026-12-18T05:21:00Z")
        if self.form is Form.LINE and (not isinstance(self.source_hash, str) or not HASH.fullmatch(self.source_hash)):
            raise StampError(f"`source-hash` is {self.source_hash!r}, not sha256:<64 hex digits>")

    def to_json(self) -> str:
        values = (self.factory, self.factory_version, self.source, self.tier.value, self.generated_at, self.source_hash)
        return json.dumps(dict(zip(KEYS, values)), separators=(", ", ": "))

    @classmethod
    def from_json(cls, raw: str) -> Provenance:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise StampError(f"the stamp is not JSON: {e}") from None
        if not isinstance(data, dict) or list(data) != list(KEYS):
            raise StampError(f"the stamp must hold exactly {', '.join(KEYS)}, in that order")
        try:
            tier = Tier(data["tier"])
        except ValueError:
            raise StampError(f"`tier` is {data['tier']!r}; use one of {', '.join(t.value for t in Tier)}") from None
        return cls(data["factory"], data["factory-version"], data["source"], tier, data["generated-at"], data["source-hash"])


PLUGIN_KEYS = ("factory", "factory-version", "generated-by", "generator-version", "source", "materialized", "tier")
PLUGIN_TIERS = {"1-plugin": Tier.PLUGIN, "2-plugin": Tier.PLUGIN, "2-materialized": Tier.MATERIALIZED, "3": Tier.GENERATED}
HEADER_OPEN = re.compile(r"# --- [\w.-]+:provenance ---")
HEADER_CLOSE = "# --- end provenance ---"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _unquote(value: str) -> str:
    value = value.strip()
    return value[1:-1] if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0] else value


def _frontmatter_fields(text: str) -> dict[str, str]:
    """The top-level `key: value` lines of a leading frontmatter block."""
    lines = text.removeprefix("\ufeff").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        key, sep, value = line.partition(":")
        if sep and line[:1].strip() and " " not in key.strip():
            out[key.strip()] = _unquote(value)
    return {}


def _header_fields(text: str) -> dict[str, str]:
    """The `# key: value` lines of a script's provenance header block."""
    lines = [line.strip() for line in text.split("\n")]
    start = next((i for i, line in enumerate(lines) if HEADER_OPEN.fullmatch(line)), None)
    end = next((i for i in range(start + 1, len(lines)) if lines[i] == HEADER_CLOSE), None) if start is not None else None
    if end is None:
        return {}
    out: dict[str, str] = {}
    for line in lines[start + 1:end]:
        key, sep, value = line.removeprefix("#").partition(":")
        if line.startswith("#") and sep:
            out[key.strip()] = value.strip()
    return out


def plugin_form(text: str, path: str | Path) -> Provenance | None:
    """The stamp a file carries in one of the document plugin's two forms: frontmatter in a `.md`
    file, a header block in a `.py` one. None when it carries neither. Raises StampError for one
    that does not read: a field missing, a tier or date it does not name."""
    suffix = Path(path).suffix
    fields = _frontmatter_fields(text) if suffix == ".md" else _header_fields(text) if suffix == ".py" else {}
    if "factory" not in fields:
        return None
    detached = fields.get("provenance") == "detached"
    missing = [k for k in PLUGIN_KEYS if k not in fields and not (detached and k not in ("factory", "factory-version", "source"))]
    if missing:
        raise StampError(f"missing stamp fields: {', '.join(missing)}")
    tier = Tier.DETACHED if detached else PLUGIN_TIERS.get(fields["tier"])
    if tier is None:
        raise StampError(f"`tier` is {fields['tier']!r}; use one of {', '.join(PLUGIN_TIERS)}")
    when = fields.get("materialized", "")
    if when and not DATE.fullmatch(when):
        raise StampError(f"`materialized` is {when!r}, not a date such as 2026-05-22")
    form = Form.FRONTMATTER if suffix == ".md" else Form.HEADER
    return Provenance(fields["factory"], fields["factory-version"], fields["source"], tier, f"{when or '1970-01-01'}T00:00:00Z", "", form)


def order(version: str) -> tuple:
    """A sort key for a version: dotted numbers, trailing zeros aside, so 0.3 and 0.3.0 are one
    version, then an optional `-prerelease`, which sorts before its release as in semver. `+build`
    is ignored. Raises StampError for a version that is not dotted numbers."""
    m = VERSION.fullmatch(version)
    if m is None:
        raise StampError(f"version `{version}` is not dotted numbers, so upgrade cannot tell newer from older")
    core = [int(n) for n in m[1].split(".")]
    while len(core) > 1 and core[-1] == 0:
        core.pop()
    pre = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in m[2].split(".")) if m[2] else ()
    return tuple(core), not pre, pre


def same_version(a: str, b: str) -> bool:
    """Whether two versions name one release, as 0.3 and 0.3.0 do. One that does not parse is only itself."""
    try:
        return order(a) == order(b)
    except StampError:
        return a == b


def _key(path: str | Path) -> str:
    """What SYNTAX knows the file by: its suffix, or its name when it has none."""
    return Path(path).suffix or Path(path).name


def syntax(path: str | Path) -> tuple[str, str]:
    """The comment a stamp sits in for this file. Raises StampError for a file that has none."""
    key = _key(path)
    if key not in SYNTAX:
        raise StampError(f"{Path(path).name}: no stamp syntax for `{key}`; stampable: {', '.join(SYNTAX)}")
    return SYNTAX[key]


def _line(path: str | Path) -> re.Pattern[str]:
    """A whole stamp line, with the line break before it; the one after it is not consumed.
    Either break may be a Windows one."""
    opening, closing = syntax(path)
    return re.compile(f"\r?\n{re.escape(opening)}{MARKER} (.*?){re.escape(closing)}(?=\r?\n|\\Z)")


def normal(text: str) -> str:
    """The body a stamp follows: empty, or ending in a line break."""
    return text if not text or text.endswith("\n") else text + "\n"


def split(text: str, path: str | Path) -> tuple[str, Provenance | None]:
    """(the text without its stamp line, the stamp), or (text, None) when the file carries none.

    The stamp is the file's last stamp line. Lines after it stay in the text.
    """
    found = list(_line(path).finditer(text))
    if not found:
        return text, None
    m = found[-1]
    after = text[m.end() :].removeprefix("\r").removeprefix("\n")
    return text[: m.start()] + after, Provenance.from_json(m.group(1))


def stamp(text: str, provenance: Provenance, path: str | Path) -> str:
    """The text with `provenance` as its stamp, replacing any stamp it had."""
    opening, closing = syntax(path)
    body, _ = split(text, path)
    return f"{normal(body)}\n{opening}{MARKER} {provenance.to_json()}{closing}\n"


def again(text: str, path: Path, now: str) -> str:
    """The new text of a file that carries a stamp, with that stamp brought up to date. The version stays, since it is the
    one this repository's copy came with."""
    files = covered(path) | {path.name: normal(text).encode()}
    return stamp(normal(text), replace(peek(path), generated_at=now, source_hash=digest(files)), path)


def read(path: Path) -> Provenance | None:
    """The stamp of a file on disk, or None when it is missing, unstampable or carries none."""
    if _key(path) not in SYNTAX or not path.is_file():
        return None
    return split(path.read_text(encoding="utf-8"), path)[1]


def peek(path: Path) -> Provenance | None:
    """`read`, and None too for a file or a stamp that does not read."""
    try:
        return read(path)
    except (StampError, OSError, UnicodeDecodeError):
        return None


def ours(path: Path) -> bool:
    """Whether Substrate wrote the file, and the host has not taken it over."""
    found = peek(path)
    return found is not None and found.factory == "substrate" and found.tier is not Tier.DETACHED


def as_written(entry: Path) -> bool:
    """Whether Substrate wrote the file, and it and each file it covers are still as Substrate wrote them."""
    return ours(entry) and pristine(covered(entry), peek(entry).source_hash)


def wrote(root: Path, rel: str) -> bool:
    """Whether Substrate wrote the file at `rel` under the root, on its own or in a skill's folder, which its SKILL.md stamps."""
    return ours(root / rel) or any(ours(root / folder / "SKILL.md") for folder in PurePosixPath(rel).parents)


def digest(files: Mapping[str, bytes]) -> str:
    """One hash over an artifact's files, keyed by their paths inside it.

    It is the sha256 of the artifact's `sha256sum` listing: one `<hex>  <path>` line per file,
    sorted by path.
    """
    listing = "".join(f"{hashlib.sha256(data).hexdigest()}  {path}\n" for path, data in sorted(files.items()))
    return "sha256:" + hashlib.sha256(listing.encode()).hexdigest()


def plain(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """The files with each Windows line ending made `\\n`. A file git takes for binary, by a NUL in
    its first 8000 bytes, stays as it is, since git never changes its line endings."""
    return {path: data if b"\0" in data[:8000] else data.replace(b"\r\n", b"\n") for path, data in files.items()}


def pristine(files: Mapping[str, bytes], source_hash: str) -> bool:
    """Whether an artifact's files are the ones `source_hash` was taken over. Git on Windows can
    change their line endings by itself, so that alone is no edit."""
    return source_hash in (digest(files), digest(plain(files)))


def covered(entry: Path, read: Callable[[Path], bytes] = Path.read_bytes) -> dict[str, bytes]:
    """The files a stamped entry covers on disk, keyed by their path inside the artifact, the entry
    without its stamp: what its source-hash was taken over when the factory wrote them.

    A folder's entry (FOLDERS) covers every file in its folder but compiled caches, and a file in
    ADAPTERS covers the folder of its name beside it the same way. Any other entry covers itself.
    `read` gives a file's bytes, so a caller can judge files it has yet to write.
    """
    folder = entry.parent if entry.name in FOLDERS else entry.with_suffix("") if entry.parent.name == ADAPTERS else None
    held = sorted(folder.rglob("*")) if folder else []
    files = {entry.name: entry} | {p.relative_to(entry.parent).as_posix(): p for p in held if p.is_file() and "__pycache__" not in p.relative_to(entry.parent).parts}
    out = {rel: read(path) for rel, path in files.items()}
    out[entry.name] = split(out[entry.name].decode("utf-8"), entry)[0].encode()
    return out
