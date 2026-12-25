"""`python3 .substrate/substrate contradiction --portfolio ROOT [--type KIND] [--min-shared N] [--max-clusters N] [--max-cluster-size N]`

Group a host's instances that may state contradicting facts, for the lint skill's semantic sweep to
judge. It calls no model and writes nothing. Two instances are related when:

    shared links    the link fields their kinds declare name at least N common targets (default 3)
    shared topics   their `tags`, `topics` or `categories` share an entry, case folded

A cluster is a set of instances joined by those relations, transitively, two or more of them.
Clusters rank by score: two points per shared link and one per shared topic over every related
pair inside. Past `--max-clusters` (default 50) the lowest go and `stats.truncated` is true; a
cluster past `--max-cluster-size` (default 12) keeps its largest members and is marked truncated.
Each cluster's `estimated_tokens` is a quarter of its members' body characters plus PROMPT, the
prompt's own share.

It prints one JSON object, `stats` and `clusters`, and exits 0, or exits 2 when ROOT is missing or
holds no manifest.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from . import lint, parse
from .lint import Host
from .validate import key

TOPICS = ("tags", "topics", "categories")
MIN_SHARED, MAX_CLUSTERS, MAX_CLUSTER_SIZE = 3, 50, 12
TOKENS_PER_CHAR = 0.25
PROMPT = 600


@dataclass(frozen=True)
class Signals:
    path: str
    kind: str
    links: frozenset[str]  # the host paths the links name, or a link's id when it names no file
    topics: frozenset[str]
    size: int  # body characters


@dataclass(frozen=True)
class Edge:
    a: int
    b: int
    links: tuple[str, ...]
    topics: tuple[str, ...]

    @property
    def score(self) -> int:
        return 2 * len(self.links) + len(self.topics)


@dataclass(frozen=True)
class Cluster:
    id: int
    docs: list[str]
    types: list[str]
    shared_links: list[str]
    shared_topics: list[str]
    score: int
    estimated_tokens: int
    truncated: bool


def _topics(value: object) -> frozenset[str]:
    items = value if isinstance(value, list) else str(value).strip("[] ").split(",") if isinstance(value, str) else []
    return frozenset(s for s in (str(i).strip().strip("'\"").casefold() for i in items) if s)


def signals(host: Host, kind: str | None = None) -> list[Signals]:
    out = []
    for inst in host.instances:
        if kind and inst.kind != kind:
            continue
        declared = host.kinds[inst.kind].links
        links = frozenset(host.resolve(inst.file, v) or key(v) for f in declared for v in lint.values(inst.fields.get(f.name)))
        topics = frozenset().union(*(_topics(inst.frontmatter.get(t)) for t in TOPICS))
        body = parse.split_frontmatter(inst.file.read_text(encoding="utf-8", errors="replace"))[1]
        out.append(Signals(inst.path, inst.kind, links, topics, len(body)))
    return out


def edges(docs: list[Signals], min_shared: int) -> list[Edge]:
    out = []
    for (i, a), (j, b) in itertools.combinations(enumerate(docs), 2):
        links, topics = tuple(sorted(a.links & b.links)), tuple(sorted(a.topics & b.topics))
        if len(links) >= min_shared or topics:
            out.append(Edge(i, j, links, topics))
    return out


def _groups(n: int, found: list[Edge]) -> list[list[int]]:
    parent = list(range(n))

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in found:
        parent[root(e.a)] = root(e.b)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(root(i), []).append(i)
    return [g for g in groups.values() if len(g) > 1]


def clusters(docs: list[Signals], found: list[Edge], max_clusters: int, max_size: int) -> tuple[list[Cluster], dict]:
    def inside(members: set[int]) -> list[Edge]:
        return [e for e in found if e.a in members and e.b in members]

    ranked = sorted(((g, sum(e.score for e in inside(set(g)))) for g in _groups(len(docs), found)), key=lambda t: (-t[1], -len(t[0])))
    kept = ranked[:max_clusters]
    out = []
    for n, (group, score) in enumerate(kept):
        members = sorted(group, key=lambda i: docs[i].size)[-max_size:] if len(group) > max_size else group
        within = inside(set(members))
        out.append(Cluster(
            id=n,
            docs=[docs[i].path for i in members],
            types=sorted({docs[i].kind for i in members}),
            shared_links=sorted({link for e in within for link in e.links}),
            shared_topics=sorted({t for e in within for t in e.topics}),
            score=score,
            estimated_tokens=int(sum(docs[i].size for i in members) * TOKENS_PER_CHAR) + PROMPT,
            truncated=len(group) > max_size,
        ))
    stats = {
        "total_docs_scanned": len(docs),
        "total_clusters": len(out),
        "estimated_total_tokens": sum(c.estimated_tokens for c in out),
        "truncated": len(ranked) > max_clusters,
    }
    return out, stats


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="substrate contradiction", description="Group a host's files that may contradict each other.")
    parser.add_argument("--portfolio", required=True, type=Path, help="the host's root")
    parser.add_argument("--type", help="only the files of this kind")
    parser.add_argument("--min-shared", type=int, default=MIN_SHARED, help=f"the shared link targets that relate two files (default {MIN_SHARED})")
    parser.add_argument("--max-clusters", type=int, default=MAX_CLUSTERS, help=f"the most clusters to print (default {MAX_CLUSTERS})")
    parser.add_argument("--max-cluster-size", type=int, default=MAX_CLUSTER_SIZE, help=f"the most files in one cluster (default {MAX_CLUSTER_SIZE})")
    args = parser.parse_args(argv)
    try:
        host = lint.load(args.portfolio)
    except lint.NoHost as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    docs = signals(host, args.type)
    found, stats = clusters(docs, edges(docs, args.min_shared), args.max_clusters, args.max_cluster_size)
    print(json.dumps({"stats": stats, "clusters": [asdict(c) for c in found]}, indent=2, sort_keys=True))
    return 0
