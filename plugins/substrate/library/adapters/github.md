---
name: github
description: Pull requests and issues on GitHub, so that a plan can wait for one, and a link to one that is not there is found.
contract: 1
links: 'https?://(?:www\.)?github\.com/([\w.-]+/[\w.-]+/(?:pull|issues)/\d+)'
keys: [GH_TOKEN?, GITHUB_TOKEN?, GH_CONFIG_DIR?, XDG_CONFIG_HOME?]
wait: 60
---

# GitHub

It asks through `gh`, where this machine has it and it is signed in, so nothing more needs to be set. Anywhere else it asks over the web, with the token in `GH_TOKEN` or `GITHUB_TOKEN`. With neither it asks as anybody may, which is enough for a public repository and about 60 questions an hour.

A repository that whoever asks may not see looks to GitHub like one that is not there. So a thing in it is `not known`, and only one in a repository that can be seen is `not there`.

## Abilities

| ability | of | runs | note |
|---|---|---|---|
| get | pull request, issue | `python3 github.py` | One question for each thing, a few at a time |

## States

A pull request or an issue that is `open` is still going.

| of | state | means |
|---|---|---|
| pull request | merged | done |
| pull request | closed | given up |
| issue | closed | done |
| issue | not planned | given up |
| issue | duplicate | given up |

## Saved

| moment | id | of | state | text | note |
|---|---|---|---|---|---|
| before | getfatday/substrate/pull/12 | pull request | open | Say which shelf a note is on | |
| before | getfatday/substrate/pull/13 | pull request | closed | Sort the shelves by color | Closed with no merge |
| before | getfatday/substrate/issues/14 | issue | open | A shelf with no notes is not listed | |
| before | getfatday/substrate/issues/15 | issue | not planned | Keep notes on paper too | |
| before | getfatday/substrate/issues/16 | issue | duplicate | Empty shelves are missing | |
| after | getfatday/substrate/pull/12 | pull request | merged | Say which shelf a note is on | It was merged |
| after | getfatday/substrate/pull/13 | pull request | closed | Sort the shelves by color | As it was |
| after | getfatday/substrate/issues/14 | issue | closed | A shelf with no notes is not listed | |
| after | getfatday/substrate/issues/15 | issue | not planned | Keep notes on paper too | |
| after | getfatday/substrate/issues/16 | issue | duplicate | Empty shelves are missing | |
| after | getfatday/substrate/issues/17 | issue | open | A note can be on two shelves | New |
