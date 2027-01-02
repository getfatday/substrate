# Change the status of a goal

`status` moves only along the arrows. A new goal starts at `open`.

```mermaid
stateDiagram-v2
    [*] --> open
    open --> delivered
    delivered --> open
```

| from | to | when |
|---|---|---|
| open | delivered | Every part has a link in `Proof` to where it landed, or the owner's words that dropped it. |
| delivered | open | The owner asked for another part. |

1. Read the file's `status`.
2. Find the row from it to the status you want. If there is none, change nothing, and tell the user which moves the current status allows.
3. Change only the `status:` line, and what the row's `when` asks for.
4. Run `python3 .substrate/substrate check --as goal <file>`. `status-transition` compares the file with the last commit, and allows one row of the table. Commit that move before you make the next one.
