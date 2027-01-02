---
name: work-model
description: "The work that happens in a repository, a folder or a prompt: who acts, what they read and change, what each step starts, and what holds the rules. Every row quotes its source."
why: "It shows who hands work to whom and which types are missing, with a quote behind each line."
rules: [field-required, field-type, field-unknown, section-required, work-traced]
---

# Work model

A work model is one markdown file that says how work moves through one source: a repository, a folder of code, or a saved prompt. The map skill writes it as `work-model.md` in the source's own folder. A repository may keep it anywhere, since its `type: work-model` line binds it. `source` names the folder its evidence paths start from, relative to the model's own folder, and may be left out when the two are the same.

```markdown
---
type: work-model
---

# Work in the billing service

## Actors

| actor | does | evidence |
|---|---|---|
| clerk | opens and approves invoices | README.md "A clerk opens each invoice" |
| mailer | sends approved invoices | src/mailer.js "queue.process(send)" |

## Documents

| document | lives | states | type | evidence |
|---|---|---|---|---|
| invoice | `invoices/*.md` | draft, approved, sent | none | README.md "draft, then approved, then sent" |
| price list | `prices.json` | | none | src/total.js "require('./prices.json')" |

## Steps

| # | actor | reads | does | result | moves | starts | evidence |
|---|---|---|---|---|---|---|---|
| 1 | clerk | price list | writes the invoice | the invoice can be checked | invoice: draft | 2 | README.md "A clerk opens each invoice" |
| 2 | clerk | invoice: draft | approves it | the invoice may go out | invoice: approved | 3 | README.md "approves it by hand" |
| 3 | mailer | invoice: approved | emails the customer | the customer has it | invoice: sent | | src/mailer.js "queue.process(send)" |

## Rules

| when | then | held by | evidence |
|---|---|---|---|
| an invoice is not approved | it is not sent | `src/mailer.js` | src/mailer.js "if (!invoice.approved) return" |

## Gaps

- Nothing says what happens to an invoice the mailer fails to send.
```

- **Actors.** Whoever or whatever acts: people, agents, scripts and services are all actors, and no row says which is which. Name one by its role.
- **Documents.** What the steps read or change. `states` lists the states it goes through, in order, and is empty for something that is only read, written once or added to. A name or a state holds no comma or colon, since the steps list them with those. `type` is the kind of this repository that covers it, or `none`.
- **Steps.** `reads` lists the documents the step needs, and `moves` the ones it changes, each as `<document>: <state>`: the state it has to be in, or the state it is now in. Leave the state off when the document has none, or when any will do. `result` is what is true once the step is done. `starts` lists the numbers of the steps this one sets off. Separate the entries of a list with commas.
- **Rules.** `held by` names what stops a break: a hook, a CI job, a line of code, or `words` when nothing does.
- **Gaps.** What the work needs and nothing in the source states.

`evidence` is a path, then a short quote from that file in double quotes, copied exactly. Runs of spaces and line breaks count as one space, and a `|` is written `\|`.

`work-traced` fails a row with no evidence, a quote that is not in its file, a path outside the source, two steps with one number, and a step that names an actor, a document, a state or a step that the file does not define.

## Fields

| name | type | required | source | pattern |
|---|---|---|---|---|
| source | string | no | frontmatter | |
| actors | record | yes | table | Actors |
| documents | record | no | table | Documents |
| steps | record | yes | table | Steps |
| rules | record | no | table | Rules |

## Sections

| heading | required |
|---|---|
| Gaps | yes |
