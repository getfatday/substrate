---
type: plan
status: draft
---

# <The change, in a few words>

Goal: <the link to the goal this plan serves. Drop this line when it serves none.>

## What changes

<What the plan changes and why, in a few sentences. Name what stays as it is.>

## Landing order and dependencies

<The PR ids in landing order. Say which PRs are independent and branch from trunk, which wait for which, and the files each may touch. Name every part of the goal by its number, as `#1`: the PR that moves it, or what must be known before a PR can.>

Eval: <the link to the preregistration of the eval that gates a PR, which the Eval playbook writes. Drop this line when no eval gates one.>

## PR <id>: <subject>

- [ ] Depends on: <the PR ids it waits for, the link to each thing it waits for outside this plan, or trunk>
- [ ] Files: <the files it may touch>
- [ ] Change: <the one change it builds>
- [ ] Result: <what you see once it lands>
- [ ] Unit: <the tests it adds and what each asserts>
- [ ] Live: <the real surface it drives, a concrete scenario and the done predicate>
- [ ] Perf: <the metric, the probe, the trunk baseline measured first, and the number that fails>

Delivers: <the number of each part of the goal that is there once this PR has merged, with a `#` before it. The run writes that part's proof from this line. Drop it when this PR completes no part.>

Description: <the link to the PR's description, which Opening a PR writes when the PR opens>

<Write one such section per PR, in landing order. Say in its Change box when the PR changes an interaction and waits for the operator's review before merge.>

## What stays unproven

<What no box above proves, and why.>
