# Change the status of a hypothesis

`status` moves only along the arrows. A new hypothesis starts at `open`.

```mermaid
stateDiagram-v2
    [*] --> open
    open --> supported
    open --> refuted
    supported --> open
    refuted --> open
```

| from | to | when |
|---|---|---|
| open | supported | The test gave the result that supports the claim, and `Evidence` links it. |
| open | refuted | The test gave the result that refutes the claim, and `Evidence` links it. |
| supported | open | New evidence puts the result in doubt, or the claim changed. |
| refuted | open | New evidence puts the result in doubt, or the claim changed. |

1. Read the file's `status`.
2. Find the row from it to the status you want. If there is none, change nothing, and tell the user which moves the current status allows.
3. Change only the `status:` line, and what the row's `when` asks for.
4. Run `python3 .substrate/substrate check --as hypothesis <file>`. `status-transition` compares the file with the last commit, and allows one row of the table. Commit that move before you make the next one.
