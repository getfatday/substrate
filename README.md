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
| `/substrate:map` | Reads your repository and proposes the kinds it finds. It writes them after you agree. |
| `/substrate:define` | Interviews you about a new kind of file, then writes its rules and a skill for it. |
| `/substrate:list-types` | Lists the kinds your repository has. |
| `/substrate:operate` | Picks the workflow that fits a task, then follows its steps. |
| `/substrate:events` | Lists the changes to your typed files, read from git history. |
| `/substrate:upgrade` | Updates the files Substrate wrote to the plugin's version. It keeps the copies you edited. |

The files Substrate writes into your repository run without the plugin. To check a repository, run `python3 .substrate/substrate check` in it. You need Python 3.11 or later.

## Report a problem

[Open an issue](https://github.com/getfatday/substrate/issues/new/choose) and fill in the form. Remove anything private first. Each accepted report becomes a test, and the fix ships in a new version.

Each release replaces the files here, so a pull request to this repository would be overwritten. Open an issue instead.

## License and credits

Substrate is under the [MIT License](LICENSE).

The workflow library is adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan, under its own [MIT License](plugins/substrate/library/workflow.claude-code/LICENSE).
