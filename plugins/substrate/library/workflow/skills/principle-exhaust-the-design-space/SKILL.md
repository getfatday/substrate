---
name: principle-exhaust-the-design-space
description: "Apply before you design something new to the codebase: a format, a system, a way of working, a novel interaction. Open two or three things people already use for it and read what went wrong for them. Then build 2-3 competing prototypes for what is still open, and compare them side by side before committing."
disable-model-invocation: true
---

# Exhaust the Design Space

New to this codebase is not new. Somebody has probably built it, and has paid for the mistakes.

- Start with what is here. A pattern the repository already follows, or a dependency that does the whole job, ends the search.
- Open two or three things that people really use for this (the code, the docs, the changelog). What you remember about a tool does not count, and neither does an article about it.
- Read what went wrong for them. Fixes, reverts and "do not" lines hold it.
- Use their word for a thing before you coin one.
- Say in the design what you take, what you do differently and why. Leave out a finding that changed nothing.
- Build 2-3 competing prototypes for what is still open, and compare them side by side before you commit.

Ten minutes is enough for most designs. If you cannot reach the web, say so in the design. When a wrong choice is costly to undo, run the **Prior art** playbook first. A change inside a design that exists needs none of this.

It also applies to product design decisions where user experience depends on feel, not logic.
