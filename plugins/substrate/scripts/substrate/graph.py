"""The things of a repository and the links between them, worked out from its files each time it is asked.

Thing and link mean what `dictionary.WORDS` says. The things read here are those with a file: each file of a type, each
type, and each text of the workflow library a repository holds. So are the things of a type that is bound to another
system, and whatever else a file links to in a system the manifest names an adapter for. Each is as that system last told
of it (heard.py), and its path is the link. A link's `field` says how one points at another: a field
of its type (`supersedes`), what its type declares (`extends`, `links to`, `runs`), or `names` for a mention in its
text. A mention is a file link, a path, a name in code or in bold, a `/command`, or a playbook's title inside a
sentence. Fenced code is an example and is not read. A markdown file with no type is a thing of the type `file`, and of
its text only the file links are read: what else it names may be anything.

`dangling` holds the links that lead nowhere. Only a form that can mean nothing else counts there: a file link, a path
to a `SKILL.md` or a playbook, and a bold name that the word "skill" follows. Any other unknown word is only a word.

Nothing is stored, so nothing here can be out of date. `substrate parts` prints it.
"""
from __future__ import annotations

import os
import re
import urllib.parse
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from . import index, parse, provenance, validate
from .bind import HOME, display, glob_regex
from .files import Files
from .heard import Heard, Outside
from .model import BUILTIN, Instance, Kind, Link, Manifest, reference

NAMES = "names"
FILE = "file"  # the type of a markdown file that has none
TEXTS = (("skills/principle-*/SKILL.md", "principle"), ("skills/*/SKILL.md", "skill"), ("skills/*/playbooks/*.md", "playbook"), ("agents/*.md", "agent"), ("skills/*/worker.md", "prompt"))
PLAIN = re.compile(r"[A-Za-z]+")  # a name that is one plain word, as `LICENSE` is
OUTSIDE = ("create-skill", "skill-creator")  # skills a harness brings, which the library names
CALLED = ("skill", "playbook", "procedure", "overlay", "principle", "agent", "prompt")  # what a bare name in a text most likely means, in this order
MENTION = re.compile(
    r"\[[^\]\n]*\]\((?P<file><[^>\n]+>|[^)\s]+)(?:\s+\"[^\"\n]*\")?\)"
    r"|<[\w-]+>/(?P<rest>(?:[\w.-]+/)*[\w.-]+\.md)"
    r"|(?P<path>(?<![\w./$}>~:@-])(?:[\w.][\w.-]*/)+[\w.-]+\.md)"
    r"|`/?(?:[\w-]+:)?(?P<code>[a-z][\w-]*)`"
    r"|\*\*/?(?:The )?(?P<bold>[^*\n]{2,60}?)\.?\*\*(?P<sure>(?: principle)? skill\b)?"
    r"|\b[Uu]se (?P<use>[a-z][\w-]+) (?:for|when|to|instead|first)\b"
    r"|(?<![\w/.:-])/(?:[\w-]+:)?(?P<slash>[a-z][\w-]+)\b(?![/.])"
)


SHOWN = re.compile(r"`[^`\n]*\]\([^`\n]*`")  # a link in code shows how one is written


@dataclass(frozen=True)
class Thing:
    path: str  # from the root
    name: str
    type: str
    says: str  # what it says it is (_says)
    state: str  # the value of its life cycle's field, or empty
    heard: str = ""  # of a thing in another system: what was last heard of it, and when (heard.py)

    @property
    def called(self) -> tuple[str, ...]:
        """The names a text may use for it: `principle-prove-it-works` is also Prove It Works."""
        return (self.name, self.name.removeprefix("principle-")) if self.type == "principle" else (self.name,)


@dataclass(frozen=True)
class Graph:
    things: Mapping[str, Thing]  # by path
    links: tuple[Link, ...]
    dangling: tuple[Link, ...]  # `target` is what the text names

    def find(self, name: str) -> list[Thing]:
        """The things with that name or path. A name is that of a file with no type only when nothing with a type has it."""
        name = name.removeprefix("./").strip("/")
        found = [self.things[name]] if name in self.things else [t for t in self.things.values() if validate.key(name) in map(validate.key, t.called)]
        return [t for t in found if t.type != FILE] or found

    def to(self, path: str) -> list[Link]:
        """The links that name a path which is no longer there."""
        tail = path.removesuffix("/SKILL.md").split("/")[-1]
        return [x for x in self.dangling if x.target == tail or ("/" + path).endswith("/" + re.sub(r"^(?:\.{1,2}/)+", "", x.target))]

    def json(self) -> dict[str, object]:
        return {"things": [{k: v for k, v in asdict(t).items() if v or k != "heard"} for t in self.things.values()], **{k: [asdict(x) for x in getattr(self, k)] for k in ("links", "dangling")}}


def _says(name: str, frontmatter: Mapping[str, object], prose: str) -> str:
    """What a text says it is: its description, else its title when that is more than its name, else how it opens."""
    title = re.match(r"\s*#+ +(.+)", prose)
    return str(frontmatter.get("description") or "") or (title[1] if title and validate.key(title[1]) != validate.key(name) else index.lead(prose))


def _things(root: Path, manifest: Manifest, kinds: Mapping[str, Kind], instances: Iterable[Instance]) -> Iterator[Thing]:
    for name, kind in kinds.items():
        yield Thing(display(manifest.kinds[name], root), name, "kind", kind.description, "")
    for i in instances:
        cycle = kinds[i.kind].lifecycle if i.kind in kinds else None
        yield Thing(i.path, i.id, i.kind, _says(i.id, {**i.frontmatter, **i.fields}, i.prose), str(i.fields.get(cycle.field) or "") if cycle else "")
    for library in validate.libraries(root)[:1]:
        for glob, kind_name in TEXTS:
            for file in sorted((root / library).glob(glob)):
                doc = parse.read_document(file)
                name = file.parent.name if file.name == "SKILL.md" else file.stem
                yield Thing(display(file, root), name, kind_name, _says(name, doc.frontmatter or {}, doc.prose), "")


def _untyped(root: Path, manifest: Manifest, typed: Mapping[str, Thing]) -> Iterator[Thing]:
    """Each markdown file with no type, outside Substrate's own folder and what the manifest ignores."""
    for item in Files(root, [glob_regex(g) for g in manifest.ignore]).list(".md").found:
        if item.id not in typed and not item.id.startswith(HOME):
            yield Thing(item.id, PurePosixPath(item.id).stem, FILE, "", "")


def _prose(root: Path, source: Thing) -> str:
    """The words of a thing that may name others. Of a file with no type, nothing when it links to none or does not read."""
    if source.type != FILE:  # a description names things too, such as "Use why for motivation"
        return f"{source.says}\n\n{parse.read_document(root / source.path).prose}"
    text = (root / source.path).read_text(encoding="utf-8", errors="replace")
    try:
        return parse.parse_document(text).prose if "](" in text else ""
    except parse.ParseError:
        return ""


def _declared(root: Path, manifest: Manifest, kinds: Mapping[str, Kind]) -> Iterator[Link]:
    """What a type says of other types and of the texts that run its steps."""
    at = {name: display(path, root) for name, path in manifest.kinds.items()}
    for name, kind in kinds.items():
        for how, other in (("extends", kind.extends), *(("links to", f.target) for f in kind.links), *(("holds", c.kind) for c in kind.children)):
            if other in at:
                yield Link(at[name], how, at[other])
        for cell in (*(h.skill for h in kind.hooks), *(s.runs for s in kind.scoped)):
            if target := validate.find(root, reference(cell)):
                yield Link(at[name], "runs", target)


def _mentions(root: Path, source: Thing, names: Mapping[str, list[Thing]], ends: Mapping[str, str], titles: re.Pattern[str]) -> Iterator[tuple[str, bool]]:
    """Each thing or path a text names, and whether the form can mean nothing else."""
    path = PurePosixPath(source.path)
    prose = _prose(root, source)
    homes = [str(path.parent), ".", *validate.libraries(root)]

    def named(text: str) -> str | None:
        found = [t for t in names.get(validate.key(text), ()) if t.path != source.path]
        order = [source.type, *CALLED] if source.type == "kind" else CALLED
        return min(found, key=lambda t: (order.index(t.type) if t.type in order else len(order), t.path)).path if found else None

    for m in MENTION.finditer(SHOWN.sub("", prose)):
        if source.type == FILE and not m["file"]:
            continue
        if m["rest"] == "SKILL.md":  # `<name>/SKILL.md` is any skill
            continue
        if m["rest"]:  # `<path>/worker.md`: the reader fills in the start
            tail = [t.path for named in names.values() for t in named if t.path.endswith("/" + m["rest"])]
            if len(set(tail)) == 1:
                yield tail[0], False
        elif raw := m["file"] or m["path"]:
            raw = urllib.parse.unquote(raw.strip("<>")).split("#")[0]
            if not raw or ":" in raw or raw.startswith("/") or re.search(r"[<>{}*$ ]", raw):
                continue
            places = [os.path.normpath(os.path.join(home, raw)) for home in (homes[:1] if m["file"] else homes)]
            # A text may leave off the start of a path, such as `playbooks/shipping.md`.
            found = next((p for p in places if (root / p).exists()), None) or ends.get("/".join(places[0].split("/")[-2:]) if not m["file"] else "")
            if found:
                yield found, True
            elif (m["file"] and not places[0].startswith("..")) or re.search(r"(?:^|/)[\w-]+/SKILL\.md$|(?:^|/)playbooks/[\w-]+\.md$", raw):
                yield raw, True
        elif found := named(m["code"] or m["bold"] or m["slash"] or m["use"]):
            yield found, False
        elif m["sure"] and m["bold"] not in OUTSIDE and re.fullmatch(r"[a-z][\w-]*", m["bold"]):
            yield m["bold"], True
    for m in titles.finditer(prose) if source.type != FILE else ():
        if found := named(m[0]):
            yield found, False


def _titles(things: Iterable[Thing]) -> re.Pattern[str]:
    """The names a sentence can hold with no mark around them: a playbook's or a principle's title with its capital, where
    the sentence does not start, and any name of two words or more as it is written."""
    titled = {n.replace("-", " ").title() if t.type == "principle" else n.replace("-", " ").capitalize() for t in things if t.type in ("principle", "playbook", "procedure", "overlay") for n in t.called}
    either = "|".join(re.escape(w).replace(r"\ ", "[ -]").replace("pr", "(?:pr|PR)") for w in sorted(titled, key=len, reverse=True))
    return re.compile(r"(?<![\w/.-])[a-z]+(?:-[a-z]+)+(?![\w/-])" + (rf"|(?<=[\w,;:)] )(?=[A-Z])(?:{either})\b" if either else ""))


def still_named(root: Path, graph: Graph, gone: Thing) -> list[str]:
    """The things whose text holds the name of one that is gone, in a form that may mean it. None when another thing has that
    name, or when it is one plain word and no text calls a thing of that type by its name: `LICENSE` in code is a word first.
    Substrate's own files are left out on both sides, since an upgrade writes them again."""
    if any(t.type != FILE for t in graph.find(gone.name)) or gone.path.startswith(HOME) or PLAIN.fullmatch(gone.name) and gone.type not in CALLED:
        return []
    names = {validate.key(n): [gone] for n in gone.called}
    return [t.path for t in graph.things.values() if t.path.endswith(".md") and not t.heard and t.type != "adapter" and not t.path.startswith(HOME)
            and any(at == gone.path for at, _ in _mentions(root, t, names, {}, _titles([gone]))) and not provenance.wrote(root, t.path)]


def _there(it: Outside) -> Thing:
    """A thing in another system. Its state is one of its type's, or the one its system has for it, and its words are shown as another's."""
    t = it.told
    return Thing(it.path, it.id, it.kind or t.type or "link", f'"{t.title}"' if t.title else "", "not there" if t.gone else t.state or "not checked" * (not t.at), it.says())


def build(root: Path, manifest: Manifest, kinds: Mapping[str, Kind], instances: Iterable[Instance], ctx: validate.Context, heard: Heard | None = None) -> Graph:
    """`instances` are the files. The things of a type in another system come from `heard`."""
    instances = list(instances)
    things: dict[str, Thing] = {}
    for t in _things(root, manifest, kinds, instances):
        things.setdefault(t.path, t)
    names: dict[str, list[Thing]] = {}
    for t in things.values():
        for name in t.called:
            names.setdefault(validate.key(name), []).append(t)
    ends = {"/".join(path.split("/")[-2:]): path for path in reversed(things)}
    titles = _titles(things.values())
    things.update({t.path: t for t in _untyped(root, manifest, things)})
    outside = heard.instances() if heard else []
    links = dict.fromkeys([*validate.links([*instances, *outside], ctx), *_declared(root, manifest, kinds)])
    dangling: dict[Link, None] = {}
    for t in things.values():
        if not t.path.endswith(".md") or t.type == "adapter":  # an adapter quotes the words it changes
            continue
        for target, sure in _mentions(root, t, names, ends, titles):
            if target in things:
                if target != t.path:
                    links.setdefault(Link(t.path, NAMES, target))
            elif sure and not (root / target).exists():
                dangling.setdefault(Link(t.path, NAMES, target))
    for it in heard.things() if heard else ():
        if not it.told.gone:
            things.setdefault(it.path, _there(it))
    said = {(x.source, x.target) for x in links}
    for path, it in heard.linked([*instances, *outside]) if heard else ():
        things.setdefault(it.path, _there(it))
        if (path, it.path) not in said:  # a field of its type says how already
            links.setdefault(Link(path, NAMES, it.path))
    return Graph(things, tuple(links), tuple(dangling))


def of(root: Path, report) -> Graph:
    """The graph of a repository `check` has read (cli.Report)."""
    ctx = validate.Context.of({**BUILTIN, **report.kinds}, report.things, report.manifest.discriminator, elsewhere=report.heard.meant)
    return build(root, report.manifest, report.kinds, report.instances, ctx, report.heard)


def lines(graph: Graph, thing: Thing) -> list[str]:
    """What `parts NAME` prints of one thing: what it is, what it points at, and what points at it."""
    def grouped(pairs: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for how, path in sorted(pairs):
            out.setdefault(how, []).append(path)
        return out

    out = [f"{thing.path}: {thing.type}" + (f", {thing.state}" if thing.state else ""), *([f"  says: {thing.says}"] if thing.says else []), *([f"  {thing.heard}"] if thing.heard else [])]
    for how, paths in grouped((x.field, x.target) for x in graph.links if x.source == thing.path).items():
        out += [f"  {how}:", *(f"    {p}" for p in paths)]
    for how, paths in grouped((x.field, x.source) for x in graph.links if x.target == thing.path).items():
        out += ["  named by:" if how == NAMES else f"  `{how}` of:", *(f"    {p}" for p in paths)]
    return out + [f"  leads nowhere: {x.target}" for x in graph.dangling if x.source == thing.path]
