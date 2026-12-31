# How a rule reads

Write each rule the way the passages below do. They are by Lauren Tan, copyright 2026, under the MIT License. Take their rhythm. Never take their words or their subject.

1. Open with the command. The verb comes first: verify, keep, drop, run, read, pick.
2. Put a condition first only when it decides if the rule applies at all.
3. Where agents really make the wrong move, name it right after the right one, at the end of the sentence. One sentence in fifteen ends this way. More than that is a tic.
4. Set a short sentence beside a long one. One sentence in five has five words or fewer.
5. Give weight by place. The verdict stands alone in its own short sentence. No capitals, no bold, no "very important".
6. Put the concrete cases in brackets or a plain list, right where the general word stands.
7. One name for each thing, said again each time.
8. No semicolon. Start a new sentence.
9. Say it the way you would say it to a colleague. "Don't" is fine. Leave out the reason unless the rule looks odd without it.

## Passages

> Verify every output by checking the real thing directly: run the feature, read the actual value, inspect the diff. Proxies (file mtimes, self-reports, cached output, "it compiles") do not count. When a check fails, suspect the observation method before the system.

> Fix the fault, not the place where it surfaced. The root cause is the first place the system did something it should not do, or failed to handle a state it should handle.

> Ask whether the state that triggered the symptom is legitimate. If it is, handle it where the code broke. If it should never exist, a check there hides the bug, so find what produced it.

> Prefer no new test over a bad test.

> Keep a finding when the output shows the failure and the failure breaks the intent. Drop the rest.

## After the first draft

Set each sentence beside the passages and ask what their author would never have written. Look at where the verb stands, how the sentence ends and which words are stiff. Then write it again. Check that each rule is still whole, since a rewrite for rhythm loses details.
