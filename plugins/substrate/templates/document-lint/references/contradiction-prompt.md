# The contradiction prompt

Check 6b of `document-lint` sends this prompt once for each cluster `scripts/contradiction-cluster.py` prints. The script picks which files to compare. This prompt says what counts as a contradiction.

## When

Send it for each cluster of two or more files. Never send it under `--dry-run`: there the skill reports the counts in the script's `stats` and stops.

## What goes in

For each cluster:

- its `id` and its files
- each file's path, its frontmatter, and the first 200 lines of its body
- the signals the script found, `shared_links` and `shared_topics`

The script has already capped the clusters, their size and their tokens.

## The prompt

```
Some files in a typed repository were grouped because they are related. Find the pairs that
contradict each other.

Two files contradict each other when one states a fact and the other states a fact about the
same subject that cannot also be true.

These count:
  - A: "the outbox shipped in March"          B: "the outbox is still being designed in June"
  - A: "the team reports to Lee"              B: "the team reports to Ana"
  - A: status: shipped                        B, about the same project: status: planned

These do not:
  - one file covers the subject in more depth
  - different words for the same fact
  - an old fact that is plainly dated, such as a log entry
  - different opinions on a question of taste
  - open questions, or options still being weighed
  - a file that names the other and overrules it on purpose, such as a decision that supersedes
    an earlier one

Answer with a JSON array and nothing else. Give one object per contradicting pair:

  {"a": "<path of one file>", "b": "<path of the other>", "evidence": "<one sentence: what each says>"}

Answer [] when no pair contradicts.

Cluster: {id}
Shared links: {shared_links}
Shared topics: {shared_topics}

----- {path} -----
{frontmatter and the first 200 lines of the body}

(one block per file in the cluster)
```

## What comes back

For each object in the answer:

1. Check that both `a` and `b` are files of the cluster. A model sometimes names a path that does not exist. Drop an object whose paths are not both there.
2. Add the other file's id to `contradiction-with` on each file. Make the field a list if it is missing or holds one value.
3. Set `inferred: true` on both files. This is required: `/document-verify-inferred` shows a person only the files that carry it.
4. Resolve nothing. The person decides which file is right, through `/document-verify-inferred`.

## Cost

- Send no more clusters than the script printed. Its `--max-clusters` is 50 by default.
- Give each cluster 60 seconds. When the answer is late or is not a JSON array, note it and skip the cluster.
- Skip a cluster whose `estimated_tokens` is over 20,000. A cluster that large means the signals are too coarse: suggest a higher `--min-shared`.
- `--dry-run` sends nothing.

## What to report

One line per flagged pair:

```
contradiction-flagged a={path} b={path} evidence="{evidence}"
```

and one line at the end:

```
semantic-sweep: clusters={N} pairs-flagged={M} model-calls={K} skipped={S}
```

The skill's report counts these.
