---
name: principle-extend-dont-replace
description: "Apply when a type, kind, schema or module extends another, or when a repository's own type meets one with the same name. The extension keeps every guarantee and behavior of its base and declares each change it makes on purpose."
disable-model-invocation: true
---

# Extend, Don't Replace

An extension is a promise: anything that works with the base works with the extension. So it inherits the base's checks and its behavior by default, and adds to them. It changes what it inherits only on purpose, where a reader can see it.

- Add freely: new fields, sections, values, steps and rules
- Keep the base's guarantees: a required field stays required, a field keeps its type, a value stays allowed, a step stays reachable
- Inherit behavior, not only shape: the base's operations, hooks and logic come with the extension until it writes its own
- Declare every override with its reason, one change at a time, where the tooling reports it. A kind does this in its `## Overrides` table
- When a declared override grows long, the extension is a different type: give it its own name instead of bending the base

**When a repository's own type meets one with the same name:**
- Compare the two definitions before you choose
- The same type: migrate to the shared one, and keep the repository's extras as an extension
- Close to it: extend it, and declare each difference
- Different: rename the repository's type with the prefix `local-`, and only once its owner agrees
- Never let the repository's type replace the shared one in silence, and never make the shared one weaker to fit
