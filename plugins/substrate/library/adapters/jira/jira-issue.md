---
name: jira-issue
description: An issue in Jira. Its text stays there, and this says what one looks like to the files here.
why: "A file that links to an issue has to know whether it is still open, and somebody has to hear when it moves."
rules: [field-required, field-type, link-unresolved, status-transition]
---

# Jira issue

An example to copy to `.substrate/kinds/` and change. The states are the names of your statuses, as Jira shows them. `status` holds the state, and each other field comes from `jira.py` under the same name.

## Fields

| name | type | required | target | values |
|---|---|---|---|---|
| status | enum | yes | | To Do, In Progress, In Review, Done, Canceled |
| title | string | yes | | |
| assignee | string | no | | |
| due | date | no | | |
| parent | link | no | jira-issue | |
| blocked-by | links | no | jira-issue | |

## Lifecycle

| from | to |
|---|---|
| | To Do |
| To Do | In Progress |
| In Progress | In Review |
| In Review | In Progress |
| In Review | Done |
| To Do | Canceled |
| In Progress | Canceled |
