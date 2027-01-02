# Change the status of a plan

`status` moves only along the arrows. A new plan starts at `draft`.

```mermaid
stateDiagram-v2
    state "in-progress" as in_progress
    [*] --> draft
    draft --> approved
    approved --> in_progress
    in_progress --> done
    done --> [*]
```

| from | to | when |
|---|---|---|
| draft | approved | Each PR does one thing, is useful by itself, and has one check that can pass or fail, the done predicate in its Live box. That check fails on trunk with the PRs it waits for or, when the PR changes no behavior, compares its output with trunk's. Where a PR falls short, split it or rewrite its check, leave the status at draft, and ask for the go on the changed plan. Else, on the operator's go, set approved-by to their name and approved-on to its date. |
| approved | in-progress | The first PR started. |
| in-progress | done | Every PR has landed or is dropped. Run `python3 .substrate/substrate plan done <file>`, which looks that up, makes this move, and writes the proof into the goal. |

`done` is final: nothing moves out of it.

1. Read the file's `status`.
2. Find the row from it to the status you want. If there is none, change nothing, and tell the user which moves the current status allows.
3. Change only the `status:` line, and what the row's `when` asks for.
4. Run `python3 .substrate/substrate check --as plan <file>`. `status-transition` compares the file with the last commit, and allows one row of the table. Commit that move before you make the next one.
