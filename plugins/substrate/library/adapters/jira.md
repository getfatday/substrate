---
name: jira
description: The issues of a Jira Cloud site, so that a type can have its things there in place of a folder. An example to copy and change.
contract: 1
links: 'https://[\w-]+\.atlassian\.net/browse/([A-Z][A-Z0-9_]*-\d+)'
keys: [JIRA_SITE, JIRA_EMAIL, JIRA_TOKEN, JIRA_QUERY]
wait: 120
---

# Jira

This is an example. It was tried on saved answers in the form of Jira Cloud's public REST API, version 3, with issues that somebody made up. Nobody has asked a real Jira with it.

| key | What it holds |
|---|---|
| `JIRA_SITE` | Your site, such as `https://shop.atlassian.net` |
| `JIRA_EMAIL` | The account that asks |
| `JIRA_TOKEN` | An API token of that account |
| `JIRA_QUERY` | Which issues to list, in Jira's query language, such as `project = SHOP`. An issue that comes into this list later counts as new |

Jira refuses a query with no limit in it. Whatever the query leaves out is still asked about, by its key, when a file here links to it. So for a large site, a query for the issues you work on is enough.

## A type for them

1. Add the row `| .substrate/adapters/jira.md | adapter |` at the top of `## Collections` in `.substrate/manifest.md`.
2. Set the four keys and run `python3 .substrate/substrate try jira --live`. It asks your Jira, and it only reads.
3. Copy `jira/jira-issue.md` into `.substrate/kinds/`. Put the statuses of your own Jira into its Fields and its Lifecycle, and the fields and hooks you want.
4. Add `| jira:issue | jira-issue |` to `## Collections` in the manifest, and a row for `jira-issue` with the path of your copy to `## Kinds`, written as in the rows there. Then run `python3 .substrate/substrate index`.
5. Run `python3 .substrate/substrate hear jira`. It lists the issues, and from the next time on it says what changed.

When Jira sends an event to something of yours, such as a workflow, let that run this with the key of the issue: `echo '{"subject": "SHOP-4"}' | python3 .substrate/substrate hear jira --event - --live`.

An issue gives these fields, each only when it has one: `title`, `issue-type`, `priority`, `assignee`, `labels`, `due`, `parent` and `blocked-by`, the keys of the issues that block it. For one of your own, add a line to `tell` in `jira/jira.py`, and try the adapter again.

## What it cannot tell

- It has no `changes`. A Jira search never shows a deleted issue, and it reads a date in the time zone of whoever asks. So `hear` compares the whole list with the last one.
- Jira says of an issue you may not see what it says of one that is not there. In a project you may not see, an issue is `not known`. One that is hidden in a project you do see is told as `not there`.
- Each `atlassian.net` link is taken for a link to your site.

## Abilities

| ability | of | runs | note |
|---|---|---|---|
| list | issue | `python3 jira.py` | A hundred to a page |
| get | issue | `python3 jira.py` | A hundred to a question, and one more for each that did not come |

## States

Add each status of your own that ends the work, and save an issue in it.

| of | state | means |
|---|---|---|
| issue | Done | done |
| issue | Canceled | given up |

## Saved

| moment | id | of | state | text | note |
|---|---|---|---|---|---|
| before | SHOP-1 | issue | Done | Put a price on each shelf | |
| before | SHOP-2 | issue | In Progress | Show the price at the till | SHOP-3 blocks it |
| before | SHOP-3 | issue | To Do | Agree on how a price is rounded | On the second page |
| before | SHOP-4 | issue | To Do | Print prices on paper | |
| after | SHOP-1 | issue | Done | Put a price on each shelf | As it was |
| after | SHOP-2 | issue | In Review | Show the price at the till | |
| after | SHOP-3 | issue | Done | Agree on how a price is rounded | |
| after | SHOP-5 | issue | Canceled | Show prices in Roman numerals | New, and SHOP-4 is gone |
| part | SHOP-1 | issue | Done | Put a price on each shelf | The second page did not come |
| part | SHOP-2 | issue | In Progress | Show the price at the till | |
