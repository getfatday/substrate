"""Propose kinds for a repository's markdown files, then score them against labels.

    python3 -I scripts/substrate/map_probe.py <root> [--labels <file.py>:<function>]

Signals: schemas the repository declares, depth-free anchors (a recurring
basename, else the nearest named folder), name prefixes that partition
sibling instances, and a required-key core per proposal. Directories on the
ignore list are never mapped.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import fnmatch
import importlib.util
import os
import re
import sys
from dataclasses import dataclass
from typing import Callable

MIN_MEMBERS = 3
CORE_SHARE = 0.8
IGNORE = {
    'cache': ('__pycache__', 'node_modules', '.venv', 'venv', '.tox', '.cache',
              '.pytest_cache', '.mypy_cache', '.ruff_cache'),
    'eval workspace': ('*-workspace',),
    'fixture': ('fixtures', '*-fixtures', '__fixtures__', 'testdata', 'corpus', '*-corpus', '__snapshots__'),
}
SKIP = ('.git', '.hg', '.svn', '.substrate')  # version control, and Substrate's own folder in a host
SCHEMA_DIRS = ('schema', 'schemas')
RANK = {'declared': 0, 'prefixed basename': 1, 'basename': 2, 'prefixed folder': 3, 'folder': 4}

FRONTMATTER = re.compile(r'---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)', re.S)
TOP_KEY = re.compile(r'^([A-Za-z_][\w-]*)[ \t]*:(.*)$', re.M)
FENCE = re.compile(r'^```.*?^```', re.S | re.M)
LEADING_COMMENTS = re.compile(r'\A(?:\s*<!--.*?-->)*\s*', re.S)


@dataclass(frozen=True)
class File:
    path: str
    frontmatter: dict[str, str] | None


@dataclass(frozen=True)
class Proposal:
    kind_name: str
    glob: str
    members: tuple[str, ...]
    signals: dict


@dataclass(frozen=True)
class Schema:
    kind_name: str
    source: str
    form: str
    keys: tuple[str, ...]
    glob: str | None


@dataclass(frozen=True)
class MapResult:
    proposals: tuple[Proposal, ...]
    schemas: tuple[Schema, ...]
    ignored: dict[str, str]
    unmapped: tuple[str, ...]


@dataclass(frozen=True)
class KindScore:
    kind: str
    files: int
    ignored: int
    matched: tuple[str, ...]
    merges: int
    splits: int
    misses: int
    precision: float | None
    recall: float | None


def parse_frontmatter(text: str) -> dict[str, str] | None:
    m = FRONTMATTER.match(text)
    if not m:
        return None
    return {k: v.strip().strip('"\'') for k, v in TOP_KEY.findall(m.group(1))}


def glob_match(glob: str, path: str) -> bool:
    def go(g: list[str], p: list[str]) -> bool:
        if not g:
            return not p
        if g[0] == '**':
            return any(go(g[1:], p[i:]) for i in range(len(p) + 1))
        return bool(p) and fnmatch.fnmatchcase(p[0], g[0]) and go(g[1:], p[1:])
    return go(glob.split('/'), path.split('/'))


def ignore_reason(dirname: str) -> str | None:
    for reason, patterns in IGNORE.items():
        if any(fnmatch.fnmatchcase(dirname, pat) for pat in patterns):
            return reason
    return None


def slug(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def singular(name: str) -> str:
    name = slug(name)
    return name[:-1] if len(name) > 3 and re.search(r'[^siu]s$', name) else name


def stem(name: str) -> str:
    return name[:-3] if name.endswith('.md') else name


def join(*parts: str) -> str:
    return '/'.join(p for p in parts if p)


def scan(root: str) -> tuple[dict[str, str], dict[str, str], dict[str, tuple[list[str], list[str]]]]:
    texts: dict[str, str] = {}
    ignored: dict[str, str] = {}
    tree: dict[str, tuple[list[str], list[str]]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root).replace(os.sep, '/')
        rel = '' if rel == '.' else rel
        keep = []
        for d in sorted(dirnames):
            reason = ignore_reason(d)
            if reason is None and d not in SKIP:
                keep.append(d)
            elif reason is not None:
                for sub, _, names in os.walk(os.path.join(dirpath, d)):
                    for n in names:
                        if n.endswith('.md'):
                            ignored[os.path.relpath(os.path.join(sub, n), root).replace(os.sep, '/')] = reason
        dirnames[:] = keep
        filenames = [n for n in filenames if os.path.exists(os.path.join(dirpath, n))]  # a broken link has nothing to read
        tree[rel] = (keep, sorted(filenames))
        for n in sorted(filenames):
            if n.endswith('.md'):
                with open(os.path.join(dirpath, n), encoding='utf-8', errors='replace') as fh:
                    texts[join(rel, n)] = fh.read()
    return texts, ignored, tree


def section(text: str, heading: str) -> str | None:
    m = re.search(rf'^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    return m.group(1) if m else None


def read_schemas(texts: dict[str, str]) -> list[Schema]:
    basenames = collections.Counter(p.rsplit('/', 1)[-1] for p in texts)
    schemas = []
    for path, text in sorted(texts.items()):
        parts = path.split('/')
        body = FENCE.sub('', text)
        identity, fields = section(body, 'Identity'), section(body, 'Fields')
        name = re.search(r'^- name:[ \t]*([\w-]+)', identity or '', re.M)
        if name and fields is not None:
            m = re.search(r'^### Required[ \t]*\n(.*?)(?=^###? |\Z)', fields, re.S | re.M)
            required = m.group(1) if m else ''
            keys = re.findall(r'^- `([\w-]+)\s*:', required, re.M) + re.findall(r'^- ([\w-]+) \(required\)', fields, re.M)
            schemas.append(Schema(name.group(1), path, 'document type', tuple(sorted(set(keys))), None))
        elif len(parts) > 1 and parts[-2] in SCHEMA_DIRS and basenames[parts[-1]] > 1:
            fm = parse_frontmatter(LEADING_COMMENTS.sub('', text, count=1)) or {}
            schemas.append(Schema(singular(stem(parts[-1])), path, 'schema folder', tuple(sorted(fm)), '**/' + parts[-1]))
    return schemas


def slot_dirs(tree: dict[str, tuple[list[str], list[str]]]) -> set[str]:
    slots = set()
    for parent, (subdirs, _) in tree.items():
        if len(subdirs) < 2:
            continue
        shared: collections.Counter[str] = collections.Counter()
        for d in subdirs:
            sub, files = tree[join(parent, d)]
            shared.update({'{}' + e[len(d):] if e == d or e.startswith(d + '.') else e for e in sub + files})
        top = max(shared.values(), default=0)
        if top >= 2 and 2 * top >= len(subdirs):
            slots.update(join(parent, d) for d in subdirs)
    return slots


@dataclass(frozen=True)
class Anchor:
    form: str
    glob: str
    kind_name: str
    segment: str | None
    container: str


def anchor(path: str, basenames: collections.Counter, slots: set[str]) -> Anchor:
    parts = path.split('/')
    if basenames[parts[-1]] >= MIN_MEMBERS:
        parent = parts[-2] if len(parts) > 1 else None
        return Anchor('basename', '**/' + parts[-1], singular(stem(parts[-1])), parent, join(*parts[:-2]))
    for i in range(len(parts) - 2, -1, -1):
        if join(*parts[:i + 1]) not in slots:
            tail = ['*'] * (len(parts) - i - 2) + ['*.md']
            return Anchor('folder', join('**', parts[i], *tail), singular(parts[i]), parts[i + 1], join(*parts[:i + 1]))
    return Anchor('folder', join(*['*'] * (len(parts) - 1), '*.md'), 'top-level', parts[0], '')


def prefix_of(segment: str) -> str | None:
    head, sep, rest = stem(segment).partition('-')
    return head if sep and rest and re.search('[a-z]', head, re.I) else None  # `2031-sun` and `0055-ebb` share a year or a number with others, and no type


def prefix_glob(a: Anchor, prefix: str) -> str:
    g = a.glob.split('/')
    if a.form == 'basename':
        return join(*g[:-1], prefix + '-*', g[-1])
    i = 2 if g[0] == '**' else 0
    g[i] = prefix + '-' + g[i]
    return '/'.join(g)


def candidates(paths: list[str], anchors: dict[str, Anchor]) -> list[Proposal]:
    groups: dict[str, list[str]] = collections.defaultdict(list)
    for p in paths:
        groups[anchors[p].glob].append(p)
    out = []
    for glob, members in groups.items():
        a = anchors[members[0]]
        out.append(Proposal(a.kind_name, glob, (), {'anchor': a.form}))
        prefix = {p: prefix_of(anchors[p].segment or '') for p in members}
        by_prefix = collections.defaultdict(list)
        for p in members:
            if prefix[p]:
                by_prefix[prefix[p]].append(p)
        for pre, group in sorted(by_prefix.items()):
            mixed = {anchors[p].container for p in group} & {anchors[p].container for p in members if prefix[p] != pre}
            if len(group) >= MIN_MEMBERS and mixed:
                out.append(Proposal(singular(pre), prefix_glob(a, pre), (), {'anchor': 'prefixed ' + a.form, 'prefix': pre}))
    return out


def bind(paths: list[str], proposals: list[Proposal]) -> list[Proposal]:
    proposals = sorted(proposals, key=lambda c: (RANK[c.signals['anchor']], c.glob.count('*'), c.glob))
    while True:
        owned: dict[int, list[str]] = collections.defaultdict(list)
        for p in paths:
            for i, c in enumerate(proposals):
                if glob_match(c.glob, p):
                    owned[i].append(p)
                    break
        keep = [c for i, c in enumerate(proposals)
                if len(owned[i]) >= (1 if c.signals['anchor'] == 'declared' else MIN_MEMBERS)]
        if len(keep) == len(proposals):
            return [dataclasses.replace(c, members=tuple(owned[i])) for i, c in enumerate(proposals)]
        proposals = keep


def with_core(p: Proposal, files: dict[str, File]) -> Proposal:
    fms = [files[m].frontmatter for m in p.members]
    present = [set(fm) for fm in fms if fm is not None]
    share = len(present) / len(fms)
    if 'declared_keys' in p.signals:
        required = set(p.signals['declared_keys'])
    else:
        required = set.intersection(*present) if present and share >= CORE_SHARE else set()
    outliers = [m for m, fm in zip(p.members, fms) if required and not required <= set(fm or ())]
    return dataclasses.replace(p, signals={**p.signals, 'frontmatter_share': round(share, 2),
                                           'required_keys': sorted(required), 'outliers': outliers})


def map_repo(root: str, skip: Callable[[str], bool] = lambda path: False) -> MapResult:
    """Group the markdown files under `root` into proposed kinds, but for those `skip` names."""
    texts, ignored, tree = scan(root)
    texts = {p: t for p, t in texts.items() if not skip(p)}
    schemas = read_schemas(texts)
    for s in schemas:
        ignored[s.source] = 'declared schema'
    files = {p: File(p, parse_frontmatter(t)) for p, t in texts.items() if p not in ignored}
    paths = sorted(files)
    basenames = collections.Counter(p.rsplit('/', 1)[-1] for p in paths)
    slots = slot_dirs(tree)
    anchors = {p: anchor(p, basenames, slots) for p in paths}
    declared = []
    for s in schemas:
        globs = [s.glob] if s.glob else sorted({anchors[p].glob for p in paths if (files[p].frontmatter or {}).get('type') == s.kind_name})
        declared += [Proposal(s.kind_name, g, (), {'anchor': 'declared', 'source': s.source, 'declared_keys': list(s.keys)})
                     for g in globs]
    proposals = [with_core(p, files) for p in bind(paths, declared + candidates(paths, anchors))]
    mapped = {m for p in proposals for m in p.members}
    return MapResult(tuple(proposals), tuple(schemas), dict(sorted(ignored.items())),
                     tuple(p for p in paths if p not in mapped))


def majority(labels: list[str | None]) -> str | None:
    counts = collections.Counter(labels).most_common()
    top = [y for y, n in counts if n == counts[0][1]]
    return top[0] if len(top) == 1 else None


def assign(result: MapResult, label: Callable[[str], str | None]) -> tuple[dict[str, str | None], dict[str, str | None]]:
    universe = sorted({*result.ignored, *result.unmapped, *(m for p in result.proposals for m in p.members)})
    labels = {p: label(p) for p in universe}
    return labels, {p.glob: majority([labels[m] for m in p.members]) for p in result.proposals}


def score(result: MapResult, label: Callable[[str], str | None]) -> list[KindScore]:
    labels, owner = assign(result, label)
    rows = []
    for kind in sorted({y for y in labels.values() if y}):
        truth = {p for p, y in labels.items() if y == kind}
        ignored = len(truth & set(result.ignored))
        matched = [p for p in result.proposals if owner[p.glob] == kind]
        members = [m for p in matched for m in p.members]
        hits = sum(labels[m] == kind for m in members)
        rows.append(KindScore(
            kind, len(truth), ignored, tuple(p.glob for p in matched),
            len({labels[m] or 'unlabelled' for m in members} - {kind}),
            max(0, len(matched) - 1),
            len(truth) - ignored - hits,
            hits / len(members) if members else None,
            hits / (len(truth) - ignored) if len(truth) > ignored else None))
    return rows


def summary(result: MapResult, rows: list[KindScore], label: Callable[[str], str | None]) -> dict:
    labels, owner = assign(result, label)
    sized = [r for r in rows if r.files >= MIN_MEMBERS]
    members = sum(len(p.members) for p in result.proposals)
    hits = sum(labels[m] == owner[p.glob] for p in result.proposals for m in p.members if owner[p.glob])
    truth = collections.Counter(y for y in labels.values() if y)
    good, seen, hit = 0, collections.Counter(), set()
    for p in result.proposals:
        y, n = collections.Counter(labels[m] for m in p.members).most_common(1)[0]
        if y and n / len(p.members) >= 0.8:
            seen[y] += 1
            good += seen[y] == 1
            if n / truth[y] >= 0.5:
                hit.add(y)
    kinds = {k for k, n in truth.items() if n >= MIN_MEMBERS}
    return {
        'proposals': len(result.proposals),
        'spurious': sum(owner[p.glob] is None for p in result.proposals),
        'kinds': len(sized),
        'recovered': sum(1 for r in sized if r.recall is not None and r.recall >= 0.5),
        'all_ignored': sum(1 for r in sized if r.files == r.ignored),
        'precision': hits / members if members else 0.0,
        'recall': hits / sum(r.files - r.ignored for r in sized) if sized else 0.0,
        'old_precision': good / len(result.proposals) if result.proposals else 0.0,
        'old_recall': len(hit & kinds) / len(kinds) if kinds else 0.0,
    }


def load_label(spec: str) -> Callable[[str], str | None]:
    path, _, name = spec.rpartition(':')
    module_spec = importlib.util.spec_from_file_location('labels', path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return getattr(module, name)


def fmt(x: float | None) -> str:
    return 'n/a' if x is None else f'{x:.2f}'


def report(root: str, result: MapResult, label: Callable[[str], str | None] | None) -> str:
    reasons = collections.Counter(result.ignored.values())
    mapped = sum(len(p.members) for p in result.proposals)
    total = mapped + len(result.unmapped) + len(result.ignored)
    out = [f'Root `{root}`: {total} markdown files. {len(result.ignored)} ignored '
           f'({", ".join(f"{r} {n}" for r, n in sorted(reasons.items())) or "none"}). '
           f'{mapped} mapped into {len(result.proposals)} proposals. {len(result.unmapped)} unmapped.', '']
    out += ['Declared schemas:', '']
    out += [f'- `{s.kind_name}` from `{s.source}` ({s.form}), keys {", ".join(s.keys) or "none"}.' for s in result.schemas] or ['- none']
    out += ['', '| Proposal | Glob | Members | Anchor | Required keys | Frontmatter | Outliers |', '|---|---|---|---|---|---|---|']
    for p in result.proposals:
        s = p.signals
        out.append(f'| {p.kind_name} | `{p.glob}` | {len(p.members)} | {s["anchor"]} | {", ".join(s["required_keys"]) or "none"} '
                   f'| {s["frontmatter_share"]:.2f} | {len(s["outliers"])} |')
    if label:
        rows = score(result, label)
        out += ['', '| Labelled kind | Files | Ignored | Proposals matched | Merges | Splits | Misses | Precision | Recall |',
                '|---|---|---|---|---|---|---|---|---|']
        for r in rows:
            globs = ', '.join(f'`{g}`' for g in r.matched) or 'none'
            out.append(f'| {r.kind} | {r.files} | {r.ignored} | {globs} | {r.merges} | {r.splits} | {r.misses} '
                       f'| {fmt(r.precision)} | {fmt(r.recall)} |')
        s = summary(result, rows, label)
        out += ['', f'Kinds with at least {MIN_MEMBERS} labelled files: {s["kinds"]}. Recovered (recall at least 0.50): '
                    f'{s["recovered"]}. Entirely ignored: {s["all_ignored"]}. Proposals matching no labelled kind: '
                    f'{s["spurious"]} of {s["proposals"]}.',
                f'File-level precision {s["precision"]:.2f}, recall {s["recall"]:.2f}. '
                f'Old proposal-level metric from `probes/cluster.py`: precision {s["old_precision"]:.2f}, recall {s["old_recall"]:.2f}.']
    out += ['', 'Unmapped:', ''] + [f'- `{p}`' for p in result.unmapped] + ['']
    outliers = [(p.kind_name, o) for p in result.proposals for o in p.signals['outliers']]
    out += ['Outliers (bound by the glob, missing a required key):', '']
    out += [f'- `{o}` in {k}' for k, o in outliers] or ['- none']
    return '\n'.join(out) + '\n'


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('root')
    ap.add_argument('--labels', help='<file.py>:<function> mapping a relative path to a kind or None')
    args = ap.parse_args(argv)
    result = map_repo(args.root)
    sys.stdout.write(report(args.root, result, load_label(args.labels) if args.labels else None))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
