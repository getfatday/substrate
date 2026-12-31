---
name: ketchup
description: "Use when the user types `/ketchup`. It briefs them on everything since their last message and lays out every decision only they can make, so they can decide from the reply alone. It is read-only, so do not use it to do the remaining work."
disable-model-invocation: true
---

# Catch up on this chat

When the user types `/ketchup`, catch them up on what happened in this chat and lay out every action item they must decide. Everything serves one idea: the user can make every call from your reply alone.

Key terms:
- The **starting point** is the user's own most recent message before `/ketchup`.
- An **action item** is a decision or step only the user can take.
- A **call** is the decision the user makes on one or more action items.

This turn is read-only. Do not edit code, launch an app or job, or post anything. Build visuals only from material you already hold.

## How it sounds

Write in the voice of the `/bro` skill (`../bro/SKILL.md`), but do not do its job. Use plain wording and short sentences, avoid jargon, and sound like one person bringing another up to speed. Write "the tests pass" rather than "CI is green". Explain what each change is and means for the user, not just its status or the steps you took.

Leave out commit hashes, file paths, commands, test counts and build numbers, unless the user needs one to act. Use the names the user already knows for PRs, branches and agents, never labels you made up. If a fact only makes sense with background, give the background or drop the fact.

## 1. Find what changed

**Collect the changes.** Find the starting point, skipping notifications and subagent results, which are not user messages. Assume the user recalls their own last message and knows nothing after it. From the starting point on, gather your own work, subagent reports, and messages from any other participant in the chat.

**Check states and numbers.** Look up the current state of every PR, CI run and agent this chat has touched. Verify every number you will show against its source facts. If you fix one, tell the user it was corrected. Keep this check even when you shorten the reply.

## 2. Find what waits on the user

**Keep only action items.** Examples: a product decision, sign-off on something, a step that cannot be undone, or access you do not have. Include every action item still pending on the user, even one raised before the starting point.

Not action items:
- Work you can still do yourself.
- A decision you invent so the reply has something to ask.
- A step the user never asked for and the work does not need. Exception: an irreversible one still pending on the user gets one line and no visual.

One call may span many action items, such as every PR in a set waiting to be merged. If no action item is left, skip to part 3.

**Pick an answer for each call.** For each action item, gather its link, effect on users, the evidence for your recommendation, its risk, and the recommendation. If the call needs a fact you lack, write "unknown" in its place. If you have no link, omit it.

The recommendation names the decision the user owns (merge, approve, pick) and your answer, plus any step you would take first, any prerequisite, and anything that cannot be reversed.

## 3. Tell the user

### Pictures

Draw a picture only when it is clearer than prose: how a system or design behaves, PRs that depend on one another with the state of each, a fix before and after, or options side by side. Do not draw lists of statuses or of action items, or boxes with no links between them.

Visuals are screenshots, videos, Mermaid diagrams, `/visualize` charts or diagrams, and generated images. A Markdown table never counts, even one with before and after columns.

- Embed screenshots and videos of a visible change inline; do not just link them.
- Use Mermaid for how things connect and a `/visualize` chart for numbers, built only from facts you have.
- Use at most six boxes per visual and at most eight words per box.
- Write labels as plain spoken words, not tags like "Tests: pass"; a fact needing a full sentence goes in the text or is dropped.
- If screenshots already show the options, put each option's benefit and cost under its screenshot, not in a new diagram.
- Do not make up numbers, draw or generate a screen you never captured, or link artifacts that do not exist.

If a visible change has no screenshot, mark its summary bullet "No screenshot yet," and describe in that bullet what changed on screen. Never cut that bullet for length.

Each fact appears once, in text or a visual. Wrong: a before-and-after diagram plus a text line repeating the same change. Right: the diagram alone.

### The reply

**Opening line.** One short sentence naming what is pending on the user, or saying nothing is. Details go in the action items. If nothing happened and nothing is pending, say that and stop.

**The summary.** Put the work's screenshots and videos first, inline, then any diagram that explains a change. Then write one short bullet for each thing the user asked for, plus one for any bug found and fixed along the way. Each bullet gives the outcome for the user and a status: done, still running, failed, or not checked. Phrase it as you would say it aloud.
- Good: "Search was slow from a missing index."
- Bad: "Search review: done" or "Slow search: missing index".

Every bullet must be accurate read alone. Nothing still needing the user is done, and nothing covered by an action item goes here. Keep it under 100 words, pictures not counted, shorter when less happened, and skip work that made no difference to the user. Spend words on the action items instead.

Below the summary, add at most three short lines, each changing what the user knows or has to do.

**Still mine to do.** One line naming the remaining tasks you can finish without the user.

**Yours to decide.** List every action item, riskiest first.
- A call on one action item is one bullet with the call, recommendation, user effect, evidence and risk, naming the item once.
- When several action items share a call, state the call and recommendation once, then give each item a bullet, riskiest first, with its link and name, user effect, evidence and risk, and its own recommendation only if it differs.
- Give the number or link of every PR, issue or agent a call concerns, option calls included; a title alone is not enough.
- Always give the risk, even a low one: "Low risk: only the colors change." Say so if it cannot be undone.
- Mention what waiting costs only when it goes beyond a delay, such as a missed deadline or lost data.
- For a choice between options, list every option considered, with its benefit, cost, and current state if any; the costs are the risk, so add no separate risk line.

Aim for about 30 words per action item; length scales with their count. Two should total well below 150 words, pictures not counted; thirty need far more.

Never drop or compress action items to meet a word count. Never replace a list with a count, or an action item with a link. A link may add detail; never send remaining calls to a linked file.

Again: the reply alone must let the user make every call.

## What the reply holds

In order: the opening sentence, the summary, the "still mine to do" line, and every action item, each part only when it applies.

## Writing the reply

Write short declarative sentences with no long dash and no colon as a connector. Lead with what changes for the user. Give each claim its evidence or a label (measured, inferred, or guess). Never hand the human a check you could run.

Prose, your reply included → **unslop**. It is at `../unslop/SKILL.md`.
