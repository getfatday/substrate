---
name: setup
description: Set Substrate up in this repository, bring it up to date, or put back files it has lost, all from one plan that waits for your yes. Use for /setup or /upgrade, right after the plugin was installed or updated, to bring this repo up to date with Substrate, when a check or a skill says to run setup or upgrade, when skills that Substrate generated are stale or drifted, or when some of Substrate's files are gone or broken.
argument-hint: "[<repository>]"
---

# Set up

A script works out what the repository needs, prints it as one plan, and writes it once the user agreed to that plan. Write, restore or install no Substrate file in any other way.

1. Run `python3 <this skill's folder>/scripts/run.py <root>`. `<root>` is the repository the user named, or the top of this one. It writes nothing.
2. Send the plan as it is printed, down to `## Differences`. From there on, show only the files under "Edited here", and say in one line each what the plugin's version would lose. Then ask for a yes, in the same message as any choice the plan names.
3. Stop until the user answers. The request that started this is not the yes, since it came before the plan.
4. On a yes, run the command again with `--yes <id>` from the plan and with each choice they made, all in one command. If it prints another plan, something changed since: send that one and wait again.
5. Send what it prints, and ask about each line under "What may come next". Do only the ones they say yes to. Each skill named there asks for its own yes before it writes.

When it says something has to be cleared first, or that it put every file back, send that and ask how to go on.
