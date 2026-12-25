# Enrichment settings

The enricher scores with its defaults until a kind's owner tunes it. The tuning lives in the kind's logic file, `.substrate/kinds/<kind>/logic.md` beside its definition, as an `## Enrichment` table with a `setting` and a `value` column, one row per setting. The enricher reads the table at scan time. This skill never parses it.

| setting | value | default |
|---|---|---|
| `stopwords` | words the scorer ignores, such as `[session, the, a]` | none |
| `score_threshold` | the least score a match needs to be proposed | 30 |
| `skip_fields` | link fields the scan leaves alone, such as `[parent-session]` | none |
| `extra_weight` | `token:<word>: <weight>` entries, comma-separated, that add to a target whose name holds the word | none |

## No tuning

Leave the table out. A kind with no logic file, or a logic file with no `## Enrichment` table or an empty one, scans with the defaults: no stopwords, a threshold of 30, every link field. A logic file holds at least one item, so a file with nothing but an empty table fails check. For a kind that needs no tuning, have no logic file at all.

## Skip a field another step fills

A hook fills `parent-session` when a session starts, so matching it by name would only add noise.

```markdown
## Enrichment

| setting | value |
|---|---|
| skip_fields | [parent-session] |
```

The scan then proposes only for `project` and every other link field not in the list.

## Ignore noisy words

Every file name starts with the same words, which overlap between unrelated files and inflate the score.

```markdown
## Enrichment

| setting | value |
|---|---|
| stopwords | [workmux, session, the, a, and, of, to, for, with, by] |
```

The scorer never counts these words. Dates and other numbers never count either: the scorer splits names into runs of letters only.

## Prefer a target

Files about `atlas` should match the Atlas project when several targets score alike.

```markdown
## Enrichment

| setting | value |
|---|---|
| extra_weight | token:atlas: 25 |
```

Any target whose name holds the word `atlas` gets 25 more. Give several entries in one cell, separated by commas, such as `token:atlas: 20, token:portfolio: 15`.

## Propose only strong matches

Short file names give weak matches, and the owner wants only the strong ones.

```markdown
## Enrichment

| setting | value |
|---|---|
| score_threshold | 50 |
```

Every target is still scored, and a best match below 50 is dropped, so the file gets a proposal to create its target instead. The default is 30. Higher is stricter. A score of 60 or more is `high`, 30 or more `medium`, and anything less `low`.

## All of them

```markdown
## Enrichment

| setting | value |
|---|---|
| stopwords | [workmux, session, and, the, a, of, with, for] |
| score_threshold | 40 |
| skip_fields | [parent-session, related-sessions] |
| extra_weight | token:atlas: 20, token:portfolio: 15 |
```

## What a proposal looks like

Every proposal has the same keys, whatever the settings:

```yaml
proposals:
  - instance_file: Sessions/2026-04-12_asset-cache-core.md
    kind: session
    field: project
    current_value: "[[Atlas Asset Cache]]"
    proposed_value: atlas-asset-cache
    proposed_create: null
    reason: normalize_legacy_wikilink
    confidence: high
    confirmed: false
```

`reason` names the scorers that matched: `slug_exact`, `source_contains_target`, `target_contains_source`, `token_overlap(...)`, `token_<word>`, and `pref_<word>` for an `extra_weight` entry. Read it to find a false match or to tune the threshold.

## A setting the enricher cannot read

A setting with a value the enricher cannot read keeps its default, and the scan goes on: an unknown setting, a threshold that is not a whole number, an empty list, an `extra_weight` entry not in `token:<word>: <weight>` form. The scan names each one on stderr as a `warning:` line, with the logic file it is in, so a typo shows at once. The defaults always win over a setting that does not read.
