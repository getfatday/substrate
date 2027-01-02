# Substrate

Substrate is a Claude Code plugin that sorts a repository's files into kinds, such as decision records, runbooks and skills. It checks each file against the rules of its kind. It also includes a library of workflows for engineering tasks, such as fixing a bug or planning a feature.

## Install

In Claude Code, add the marketplace and install the plugin:

```sh
claude plugin marketplace add getfatday/substrate
claude plugin install substrate@substrate
```

On claude.ai, open **Customize**, then **Plugins**. Add `getfatday/substrate` as a marketplace, install the plugin, and start a new session.

## Start here

| Command | What it does |
|---|---|
| `/substrate:setup` | Sets Substrate up in your repository, and brings its files up to date after each update. It shows one plan, writes nothing until you say yes, and keeps the copies you edited. Its old name, `/substrate:upgrade`, still works. |
| `/substrate:map` | Describes the work in a repository, a folder or a prompt: who does what, who hands work to whom, and which document types are missing. Or proposes kinds for your files, and writes them after you agree. With `kinds`, lists the kinds your repository has. |
| `/substrate:define` | Interviews you about a new kind of file, then writes its rules and a skill for it. |
| `/substrate:bring-in` | Turns files you already have, such as old notes, into files of a kind. It keeps every line of them. |
| `/substrate:workflow` | Picks the workflow that fits a task, then follows its steps. |
| `/substrate:events` | Lists the changes to your typed files, read from git history. Or sends an event to the kinds that subscribe to it. |

The first question needs no setup. In any repository, even one that has never used Substrate, ask in your own words:

> What work happens in this repository, who does what, and which document types are missing?

The answer comes with one new file, `work-model.md`, where each row quotes the file it came from. Nothing else in the repository changes. Delete the file if you don't want it.

## Use it in Codex

The workflow library also runs in Codex. In a repository Substrate has set up, add the line `targets: [adapters/codex.md]` to `.substrate/manifest.md`, between the two `---` lines at its top, run `/substrate:setup`, and start a task in Codex with `$workflow`. It was tried on Codex CLI 0.180.0, but no OpenAI model has run it yet.

## Check a repository

The files Substrate writes into your repository run without the plugin. To check a repository, run `python3 .substrate/substrate check` in it. You need Python 3.11 or later.

A file can name the files it is written from, such as `depends-on: docs/goals/launch.md` in its frontmatter. When one of them changes, `check` says that the file is behind and gives the command that shows the change. Once you update the file, the files that depend on it are next. `/document-lint --behind --fix` works through them in order.

Your files may say it under another name, such as `requires`. The type of those files can mark that link, and then `changed` names each file that links to the one you edited. `/substrate:map` proposes the mark when one of your own pages says what the field means.

## Connect your own system

In a repository Substrate has set up, ask in your own words, such as "connect our ticket system". You get an adapter: a small program, in any language, that tells Substrate what is in that system, with saved answers that test it. Then a plan can wait for a ticket, and `python3 .substrate/substrate hear` says what changed there and what that sets off. It asks only when somebody runs it. An update keeps your adapter as it is. `.substrate/kinds/adapter.md` says how one works.

## Wait for another repository

A plan can wait for a goal, one part of a goal or a whole plan in another repository on GitHub. Ask for it in your own words, or put the file's address on the step's `Depends on:` line, such as `https://github.com/ada/shop/blob/HEAD/docs/goals/shelves.md#part-2`. `.substrate/adapters/repository.md` says how to turn it on and what it can read. `python3 .substrate/substrate hear` then looks, and says which step may start. Nothing is written there.

## See how the parts fit

Run `python3 .substrate/substrate parts` to see each kind, the words that open it, its skill, the playbook its steps come from and its files. It also lists each skill, agent or prompt of yours that should be tried again, once you have recorded a trial with `--tested`.

Name one thing, such as `parts deploy`, to see what it points at and what points at it. `parts --json` gives everything as data.

Run `python3 .substrate/substrate parts --words` to learn what each part is. It explains the nine words Substrate uses, then gives one line for each part, and for each rule and kind the reason it is there. Add a name, such as `parts --words lines-max`, to look up one.

Run `python3 .substrate/substrate changed` to see what you changed since the last commit and what should happen next: a file written from the one you edited, a step its type asks for, a link that now leads nowhere. Add `--staged` for what you are about to commit, or a commit or branch to compare with that.

## See what changed

Each version has [release notes](https://github.com/getfatday/substrate/releases) that say what is new, what is fixed and what stopped working. After an update, run `/substrate:setup` in each repository that uses Substrate.

Three parts do that kind of work for you. Ask for one in your own words, such as "keep this repository up to date with Substrate by itself", or run `/substrate:setup` and name it. The plan says what your yes allows.

- `updates` adds a job on GitHub that opens a pull request when there is a newer Substrate. Nothing changes until you merge it.
- `waits` adds a job on GitHub that looks each day at what your plans wait for in other repositories, and opens an issue when a step may start.
- `commit-check` turns the check before each commit on in every clone where somebody starts Claude Code. To turn it on in one clone, run `python3 .substrate/substrate commit-check`.

## Report a problem

[Open an issue](https://github.com/getfatday/substrate/issues/new/choose) and fill in the form. Remove anything private first. Each accepted report becomes a test, and the fix ships in a new version.

Each release replaces the files here, so a pull request to this repository would be overwritten. Open an issue instead.

## License and credits

Substrate is under the [MIT License](LICENSE).

The workflow library is adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan, under its own [MIT License](plugins/substrate/library/workflow.claude-code/LICENSE).
