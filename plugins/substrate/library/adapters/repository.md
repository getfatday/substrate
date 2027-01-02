---
name: repository
description: Files in other repositories on GitHub, such as a goal, one part of it or a plan, so that a plan can wait for one.
contract: 1
links: 'https?://(?:www\.)?github\.com/([\w.-]+/[\w.-]+/blob/(?![0-9a-f]{40}/)[^\s?#]+\.md(?:#part-\d+)?)'
keys: [GH_TOKEN?, GITHUB_TOKEN?, GH_CONFIG_DIR?, XDG_CONFIG_HOME?, SSH_AUTH_SOCK?]
wait: 120
---

# Repository

A file in another repository goes by its address on GitHub, as the browser shows it. `HEAD` stands for the default branch, whatever its name:

| To wait for | Write |
|---|---|
| A goal | `https://github.com/ada/shop/blob/HEAD/docs/goals/shelves.md` |
| Part 2 of it | `https://github.com/ada/shop/blob/HEAD/docs/goals/shelves.md#part-2` |
| A plan | `https://github.com/ada/shop/blob/HEAD/docs/plans/hinges.md` |

For one step of a plan over there, link its pull request. A plan's file says how far each step is only on the branch where the plan runs.

To turn it on, add the row `| .substrate/adapters/repository.md | adapter |` at the top of `## Collections` in `.substrate/manifest.md`, run `python3 .substrate/substrate index`, then `python3 .substrate/substrate hear`.

It asks through `git`, which needs to be able to fetch that repository and no more. Nobody has to have a clone of it. It reads the newest commit of the default branch, so work that is on another branch, or that somebody has not pushed, is not done yet. It starts nothing that it finds there and writes nothing.

The types of that repository say what a file is and where its status stands. They are read by the checker that is here, as text. A part of a goal is `landed` once its `Proof` holds a link.

A repository that git cannot fetch is `not known`, with what git said, since GitHub says the same of one that is private and one that is not there. Only a file missing from a repository that did answer is `not there`.

## Two folders on one machine

Keep the address, and tell git where it is on this machine. Run this in the repository that waits:

`git config url."/home/ada/shop".insteadOf https://github.com/ada/shop`

Only that clone has the setting, and no commit carries it. Leave `--global` out. With it, the folder's own `git push` goes to itself, says `Everything up-to-date` and sends nothing.

Git then reads the branch that is checked out in that folder, as far as it is committed. Write the branch's name in the link, as in `blob/main/`, so that work on another branch there does not count.

## Abilities

| ability | of | runs | note |
|---|---|---|---|
| get | goal, part, plan, file | `python3 repository.py` | One fetch for each repository, with none of its history. A file of another type comes with that type's name and its status. One of no type is a `file` with `no status`, so no wait for it ends |

## States

These are the types that Substrate brings. To wait for a file of a type of your own, add its row here and a saved one in that state, then run `try repository`.

| of | state | means |
|---|---|---|
| goal | delivered | done |
| part | landed | done |
| part | dropped | given up |
| plan | done | done |

## Saved

| moment | id | of | state | text | note |
|---|---|---|---|---|---|
| before | ada/shop/blob/HEAD/docs/goals/shelves.md | goal | open | Every shelf holds | |
| before | ada/shop/blob/HEAD/docs/goals/shelves.md#part-1 | part | landed | The wood is cut | |
| before | ada/shop/blob/main/docs/goals/shelves.md#part-2 | part | open | The shelf is up | By the branch's own name |
| before | ada/shop/blob/HEAD/docs/goals/shelves.md#part-3 | part | dropped | The shelf is blue | |
| before | ada/shop/blob/HEAD/docs/plans/hinges.md | plan | in-progress | New hinges | |
| before | ada/shop/blob/HEAD/README.md | file | no status | Shop | It has no type |
| after | ada/shop/blob/HEAD/docs/goals/shelves.md | goal | delivered | Every shelf holds | |
| after | ada/shop/blob/HEAD/docs/goals/shelves.md#part-1 | part | landed | The wood is cut | As it was |
| after | ada/shop/blob/main/docs/goals/shelves.md#part-2 | part | landed | The shelf is up | |
| after | ada/shop/blob/HEAD/docs/goals/shelves.md#part-3 | part | dropped | The shelf is blue | As it was |
| after | ada/shop/blob/HEAD/docs/plans/hinges.md | plan | done | New hinges | |
| after | ada/shop/blob/HEAD/docs/goals/lamps.md | goal | open | Every lamp is lit | New |
