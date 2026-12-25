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
| draft | approved | The operator gave the go: set approved-by and approved-on. |
| approved | in-progress | The first PR started. |
| in-progress | done | Every box of every PR is checked. |

`done` is final: nothing moves out of it.

1. Read the file's `status`.
2. Find the row from it to the status you want. If there is none, change nothing, and tell the user which moves the current status allows.
3. Change only the `status:` line, and what the row's `when` asks for.
4. Run `python3 .substrate/substrate check --as plan <file>`. It checks the file as it stands and has no history to compare, so make only a move a row above allows.
