# Changelog

What changed for people who use Substrate, newest first. Run `/substrate:setup` in a repository that uses Substrate to bring its files up to date.

## 0.32.2

### Fixed

- **The jobs on GitHub use the current versions of GitHub's own actions.** GitHub warned that the old ones run on a retired Node.js. GitHub lets no job change a workflow file, so run `/substrate:setup` once to bring this to a repository that has `ci`, `updates` or `waits`.

## 0.32.1

### Fixed

- **An edit that breaks a typed `.tsv` file is refused as you make it.** A wrong value, a missing one or a changed header is caught in Claude Code, as it is in Markdown files.
- **An edit that Substrate cannot check is no longer passed over in silence.** When `.substrate/manifest.md` or a type does not read, the edit still goes ahead, and you see a line that names the file and what is wrong with it.
- **`/document-enrich` keeps a link that somebody set after it looked.** It used to write over it. Now it says so, and you look again for a new proposal.
- **The steps for editing a typed file keep its `type:` line.** For resume notes and eval results they said to have no such line, and for goals, plans and your own types they left it out.
- **After `pre-commit install`, setup no longer says that the check is off.** It runs, and setup now sees that.
- **`list-types` finds the skills of goals and plans.** It called them missing. Upgrade now removes such a skill when its type is gone.
- **A type that cannot be brought over from the document plugin leaves nothing behind.** Its `logic.md` used to stay.
- **`check --staged` and `changed --staged` work with a manifest outside the folder they check, and `| head` ends a command without an error.**

## 0.32.0

### New

- **A plan can wait for work in another repository.** Put the address of a goal, one part of a goal or a plan on a step's `Depends on:` line, such as `https://github.com/ada/shop/blob/HEAD/docs/goals/shelves.md#part-2`. `python3 .substrate/substrate hear` fetches it and says when the step may start. Only what is on that repository's default branch counts. Nothing there is run or changed. Turn it on with the row `| .substrate/adapters/repository.md | adapter |` in `.substrate/manifest.md`. Once it is on, `hear` also asks about the other Markdown files on GitHub that your typed files link to.
- **A repository can look each day by itself.** Ask `/substrate:setup` for the part `waits`. A job on GitHub then opens one issue here when a step may start. It sees public repositories only, and fails when it could not tell.
- **A link to a file in another repository is no longer taken for a file in yours.** A plan can serve a goal that is elsewhere, and `plan done` prints the proof to put there.
- **`hear` follows a plan on the branch where it runs.** It used to read the copy at hand, so a step that had become ready could go unsaid.

## 0.31.0

### New

- **A repository can keep itself up to date.** Ask `/substrate:setup` for the part `updates`. A job on GitHub then looks for a newer Substrate each Monday and opens one pull request with the plan as its text. Nothing changes until you merge it. Files you edited stay as they are. Close the pull request to say no to that plan, or push a commit to it and the job leaves it to you. GitHub has to allow such a job to open a pull request, and the plan says where to turn that on. Updates to the jobs themselves still need `/substrate:setup`, since GitHub lets no job change them.
- **The check before each commit can turn itself on in every clone.** Git leaves it off in a new clone. Ask for the part `commit-check`, and it goes on when somebody starts Claude Code there. A clone that has git hooks of its own stays as it is.
- **One command turns that check on in the clone you are in:** `python3 .substrate/substrate commit-check`. It adds one file to `.git/hooks`. Setup used to offer `git config core.hooksPath .substrate/hooks`. Where you ran that, the check stays on.
- **Setup's plan says what a yes allows** when a part does more than add files.

## 0.30.0

### New

- **Stop a run, and every agent it started stops.** `python3 .substrate/substrate agent stop ID` now also stops each agent that this one started with `agent start`, and each that those started. Say what an agent works for with `agent start --for docs/plans/x.md job.md`, and `agent stop docs/plans/x.md` stops all that work for that plan. `agent docs/plans/x.md` shows them first. If one does not stop, the command names it. With an adapter of your own, add `session` to it, as `.substrate/kinds/adapter.md` says.
- **A plan ends on what has landed, and its goal gets the proof.** Write `Delivers: #2` in the step of a plan that completes part 2 of its goal. When all steps are in, run `python3 .substrate/substrate hear` and then `python3 .substrate/substrate plan done docs/plans/x.md`. It looks up that each pull request has merged, or that each commit is on your main branch, sets the plan to done and writes the links into the goal. If something has not merged, it says what and changes nothing.
- **Three things that passed before are refused now.** You cannot set a plan to `done` when a step has no `Landed:` line, or when its pull request is known not to have merged. `plan next` starts nothing from an approved plan that names nobody in `approved-by`. A draft plan whose `Goal:` line is a plain path has to make it a link, since a path led to no goal and nobody was told. Plans that are already done stay as they are.
- **An agent that Claude starts gets your workflow's rules.** When a session that runs the workflow starts an agent without naming `worker.md` first, the start is stopped once and Claude is told the line to add. To start an agent that should know nothing of the workflow, begin its description with `Blind`. Sessions that do not use the workflow notice nothing.
- **It was tested with a stand-in for Claude Code.** No real run was stopped with it yet, so look at `agent` once after your first stop.

### Fixed

- **Taking away or moving a file now names every file that still points at it.** It did so for a link in the text, and said nothing of a field, such as `depends-on: docs/refunds.md` or `requires: 6404`. Now a commit and `changed` name those too. Where the type declares the field as a link, the commit is refused until that link is changed, since the check would fail after it.

## 0.29.1

### Fixed

- **`/substrate:map` counts links that a file's path or text gives.** You can say that a translation follows the page of the same name in another folder, or that a line such as `See also:` holds a link. The draft said "0 seen" for those, also when they worked. Now it gives the number. The lines it offers to copy when you correct a link also hold the whole link, so pasting them loses nothing.

## 0.29.0

### New

- **Change one thing, and see everything that is now old because of it.** `python3 .substrate/substrate changed`, and each commit, name all of it under the file you changed: files written from it, the index and skills made from it, and texts for agents and adapters that were last tested with the old version. Each line gives the next step. `check` and `parts` say it in the same words, "is behind". Old tests are in `parts` alone, so `check` does not remind you of them. Nothing that passed before is refused now.
- **Your repository can bring a type's skill up to date without the plugin.** When you edit a type or the manifest, `check` says that the type's skill is behind, and `python3 .substrate/substrate index` writes it again. A skill you edited yourself is left alone.
- **A mended typo no longer hides an old translation.** Once a file has a `checked-at` line, only a new `checked-at` says that you read its source again. A file without that line works as before, so any edit counts. If you keep `checked-at` in some files, `check` may now name ones that were edited since but never checked again.
- **A type and its answers stay together.** Edit a type by hand, and `changed` tells you to make the same change in its `answers.json`. Edit the answers, and it names the files to generate again.
- **`changed` can cover a folder that has a manifest of its own.** Name that manifest in `also` at the top of `.substrate/manifest.md`, such as `also: [../library.manifest.md]` for the folder `library/`.
- **You can record a test of a type's own page.** `parts --tested` now takes the page of each type you wrote, as it takes a skill.

## 0.28.0

### New

- **You can ask in your own words to connect your ticket system.** Each repository that uses Substrate now has a small skill for it, with no plugin needed. Say "connect our issue tracker", and it opens the page that says how, `.substrate/kinds/adapter.md`. If your repository already has a skill or a type that answers to one of those words, yours keeps it.
- **An update keeps every adapter of yours.** An adapter is the file and the programs that reach one other system. If you wrote one in place of Substrate's, or under a name that Substrate takes later, the update used to stop and ask you to move it. Now yours stays and Substrate's stays out, and the plan says so. A copy of `jira` under a name of your own is no longer called left over. An adapter you take over with `--detach` needs no new try.
- **Setup says which adapters you have and which are on.** That is one line in its plan, with the row that turns one on. Setup turns none on by itself.
- **The check on GitHub now tries your adapters.** Run `/substrate:setup`, and the job that checks each push also runs `python3 .substrate/substrate try`, which tries each adapter your manifest names on its saved answers. A record of a try that somebody wrote by hand no longer passes. If a program of yours needs more than Python and the usual shell tools, add a step to the job that installs it. A pull request from a fork runs its own programs there, so the job holds no secret and its token can only read. Keep it that way.
- **Setup says how to turn on the check before each commit in every clone.** Git leaves it off in a new clone. Setup still gives you the command for the clone you are in, and now also names a step that can do it for everyone, such as `prepare` in `package.json`.
- **`try NAME --live` works for an adapter that cannot list its things.** It asks about what your files link to.
- **An adapter written for a newer Substrate says so.** `check` tells you to bring Substrate up to date, and no longer to change the number in the file.

## 0.27.0

### New

- **You can start an agent from your repository, tell it more and stop it.** Write what it should do into a file and run `python3 .substrate/substrate agent start job.md`. It prints which agent that is. `agent` lists each one that was started there and says how it is: working, blocked, done, stopped or failed. `agent send ID more.md` gives it another prompt once its turn has ended, and `agent stop ID` stops it. To turn this on for Claude Code, run an update, and then add the row `| .substrate/adapters/claude-code.md | adapter |` at the top of `## Collections` in `.substrate/manifest.md`.
- **Each answer says whether your message arrived.** It is `delivered`, `queued`, `refused`, `cannot` or `not known`, with the reason. After `not known` nothing is sent again by itself. While an agent is working, no program can tell it anything in Claude Code, so the answer is `cannot`, with what you or another agent can do in its place.
- **It starts an agent only when you or an agent type the command.** A started agent uses your account and costs what one you start by hand costs. It gets the permissions that one would get there, and no more. In a folder that you have not trusted in Claude Code, nothing starts.
- **Your prompt stays out of sight of other users of the machine.** It goes into a file in `.substrate/agents/` that only you can read, and that git ignores. The agent is told to read the workflow's `worker.md` first, where your repository has it.
- **You can connect an agent tool of your own.** Write an adapter with `start`, `send` and `stop`, in any language, and `python3 .substrate/substrate try NAME` holds it to the same tests on answers you saved. `.substrate/kinds/adapter.md` says how. Codex and Cursor cannot do this yet, and their files say why.
- **You see where the work is.** Claude Code may do an agent's work in a separate copy of your repository, on a branch of its own. `agent ID` names that folder, also after the agent was stopped. Bringing the work over is up to you.
- **It was tried on one real agent.** That one started, got a second prompt, and was stopped. Every other case was tested with a stand-in that behaves as the Claude Code docs say. Try it on something small first.

## 0.26.0

### Breaking changes

- **A link of yours can pass a change along, whatever you call it.** Mark it in its type with `"follows": true`, such as the `requires` field of a proposal. When a file changes, `changed` and the commit then name each file that links to it that way, and say to read it again. `depends-on` still does this by its name. `/substrate:define` asks about the mark, and `/substrate:map` proposes it when a page of your repository says that the field names what a file depends on. Strike it with `"follows": false`.
- **A translation or a template can follow its original without a word in its frontmatter.** Its type gives the pair of paths, such as `"path": "docs/{lang}/{page} -> docs/en/{page}"`.
- **A link can be a number with its word, such as `ADR-7` for `0007-tides.md`.** It worked for the bare `7` before. `map` now sees such fields as links too.
- **A commit makes one move of a file's status.** A commit that took a proposal straight from Draft to Final used to pass when the steps between were allowed. Now it is refused, and the message names the step to commit first. A merge and `check --base` still take several moves.
- **`changed` and `parts` see dead links in markdown files with no type.** They tell you, and no commit is refused for one.
- **Fewer wrong guesses about names.** `changed` no longer says that a file "may still mean it by" a common word such as `LICENSE`, and leaves out the files Substrate wrote.
- **`map` leaves out a status move it saw only once in your history, and says how many it left out.** A type it writes now shows an example from one of your files for each section.

## 0.25.0

### New

- **A type can have its things in another system.** Put a row such as `| jira:issue | jira-issue |` into `## Collections` in `.substrate/manifest.md`, where a folder would stand. Each issue is then a thing of your type `jira-issue`, with its states, links and hooks. A file that links to an issue, by its key or its link, is checked as if it linked to a file. `python3 .substrate/substrate parts SHOP-4` shows the issue and what links to it.
- **You hear what changed there, and what that sets off.** `python3 .substrate/substrate hear` lists the issues, compares them with the last time, and prints each change with its next step, from the same hooks and subscriptions as for a file. It works for a system that cannot say what changed.
- **You can try an event before it happens.** Write `{"source": "jira", "type": "edited", "subject": "SHOP-4", "data": {"state": "Done"}}` into a file and run `python3 .substrate/substrate hear --event FILE`. It prints what that would set off. It asks nobody and writes nothing down. For a real event, add `--live`, and the system itself is asked about that issue.
- **An issue that breaks your type never stops a commit.** `hear`, `changed` and `parts jira-issue` show which ones do and why, and `check` prints one line with the count.
- **There is an example for Jira.** An update puts `.substrate/adapters/jira.md` into your repository, with a type to copy. It was tried on made-up answers in the form Jira Cloud documents. Nobody has asked a real Jira with it, so run `python3 .substrate/substrate try jira --live` first.
- **`check` says what it could not check.** When a file names an issue that nobody has asked about yet, it prints one line that names the issue and the command that asks. It fails nothing.

## 0.24.1

### Fixed

- **Setup no longer fails files that use `type:` for something of their own.** A value such as `type: Field Report` names no Substrate type, so the file passes, and you can edit it and commit it. A misspelled name of a type still fails.
- **A link can be a file's number.** In a field that links to papers, `7` names `paper-7` or `0007-tides`, and `7, 12` is two links. `/substrate:map` finds such fields, and the check then refuses a number that names no file.
- **`/substrate:map` writes only what its draft shows.** It no longer adds an `index.md` to your folders, and one you had is checked like the other files.
- **`/substrate:map` guesses better types.** A field that many files leave empty takes its type from the files that fill it. A list of numbers, or of names with links, passes under the type it gets. Files that share a year or a number in their names are no type of their own.
- **A new type for a folder inside another type's folder works at once.** `/substrate:define` puts it above the broader one in the manifest, and says so. Before, it got no files and you had to move the row.
- **A template can hold placeholders such as `date: {the day it was settled}`.** The check used to call that frontmatter broken.

## 0.24.0

### New

- **A plan can wait for a pull request or an issue.** Put its link on a step's `Depends on:` line, beside the steps it waits for. `python3 .substrate/substrate plan next` shows the step as waiting until the pull request is merged or the issue is closed. When one is closed without that, the plan tells you to change the line.
- **You ask, and it tells you what may start.** `python3 .substrate/substrate hear` asks about everything your files link to, writes down the answers, and prints what changed and which steps that frees. It runs only when you run it. No other command uses the network.
- **GitHub works once you name it.** An update puts `.substrate/adapters/github.md` into your repository. Add the row `| .substrate/adapters/github.md | adapter |` at the top of `## Collections` in `.substrate/manifest.md`. It uses `gh` where you are signed in, or a token in `GH_TOKEN`. A public repository needs neither.
- **A link to something that is not there is found.** When GitHub says that a pull request or an issue does not exist, `check` names the file that links to it. A link nobody asked about, or one in a repository you may not see, fails nothing.
- **Any other system can do the same.** In your own adapter's file, `links` says which links are its, and `## States` says which states mean done. Put a `?` after a key's name when the program can do without it.

## 0.23.0

### New

- **A repository can add an adapter of its own, for a system such as a ticket tracker.** It is a file of the type `adapter` and a program in any language, which says what is there, what one thing says and what changed. `.substrate/kinds/adapter.md` tells you how to write one. For now you can add and try an adapter. No other command reads from one yet.
- **`python3 .substrate/substrate try <name>` tells you whether your adapter works.** It asks the program what every adapter must answer, on answers of the system that you saved. It says in plain words what holds, what fails with the answer it got, and what it skipped and why. Add `--live` to ask the system itself too.
- **The check refuses an adapter that was not tried as it is now.** Change one of its files, and the check names that file and the command to run. It starts none of your programs.
- **An adapter runs only when the manifest names its file.** Checking a branch from somebody else runs nothing of theirs.
- **An adapter for a harness, such as Codex or Cursor, stays as it is.**

## 0.22.0

### New

- **A new type starts out connected.** When you make one with `/substrate:define`, you are asked what a change to one of its files should set off: another file to read again, a skill to run, somebody to tell, or nothing. From then on, `python3 .substrate/substrate changed` says so when such a file changes. "Nothing" is kept as your answer. You are not asked about types you already have.

## 0.21.0

### New

- When you sort a repository's files into types, the draft now also says which states a file goes through, which moves between them your git history shows and how often, and which fields link to other files. You correct each one in the draft before anything is written.
- A repository that already uses a `type:` line for something of its own can now use Substrate on those files. The draft keeps it as a field, and a type you write by hand can hold it too.
- A text field takes a plain number, such as `requires: 1193`.

### Fixed

- The check says so when a folder could not be opened, and no longer passes over it in silence.
- The check runs on a machine that has no git. It then leaves out what only git can tell.
- An update removes a file of the checker that Substrate no longer has. The plan names it, and one you edited stays.
- Setup shows its plan in about half the time.

## 0.20.0

### New

- **Set Substrate up, update it and repair it with one command.** Run `/substrate:setup` in a repository, or ask for it in your own words. It shows one plan: how many files it would add, change or remove, in which folders, and which files of yours it adds lines to. It writes nothing until you say yes to that plan. An error puts every file back.
- **Keep your edits without answering twice.** The plan names each Substrate file you edited and shows the difference. A plain yes keeps it. You can also take the new version or keep yours for good, in the same answer.
- **Get lost files back.** When some of Substrate's files are gone from a repository, the plan names them, and a yes puts them back.
- **Take only the parts you want.** The first run can leave out the workflow library and the three skills that check files. You can add each later.
- **No command installs Substrate without asking any more.** `/substrate:define` and `/substrate:map` used to add more than 300 files the first time, with one line about it or none. They now show you the setup plan first. `/substrate:define migrate`, which moves the document plugin's types over, shows its own plan before it changes a file.
- **See what you could do next.** After a yes, setup lists what it found, such as files with no type. It does each only when you say so.
- **`/substrate:upgrade` still works.** It is the old name and does the same. A script that ran `skills/upgrade/scripts/run.py`, or `run.py materialize` in `skills/define/scripts/`, now calls `python3 -m scripts.substrate.upgrade` or `python3 -m scripts.substrate.materialize` in the plugin's folder.

## 0.19.0

### New

- **Ask what any part of Substrate is, and why it is there.** `python3 .substrate/substrate parts --words` explains the nine words Substrate uses, then gives one line for each part of your repository. Each rule and each type Substrate ships also says why it exists. Add a name, such as `parts --words lines-max`, to look up one. A type of your own can say it too, with a `why:` line in its file, or `why` in its answers when `/substrate:define` wrote it.

## 0.18.0

### New

- A commit now says what it sets off: the hook a move runs, a file written from the one you changed, a skill made from a type you edited by hand. It speaks only of the files in that commit, and it refuses nothing new.
- A plan that is done names the parts of its goal that have no proof yet.
- The index no longer points at a skill that the repository does not have.

## 0.17.0

### New

- See what a change sets off. `python3 .substrate/substrate changed` lists what differs from your last commit and the next step for each: a file written from the one you edited, a step its type asks for, a text to try again. `--staged` and a commit or branch name work too.
- See what one file points at and what points at it, with `python3 .substrate/substrate parts` and its name. `parts --json` gives every file and link as data, for your own scripts.
- A commit is now refused when it adds a link that leads nowhere, or deletes or moves a file that others still name. Links that were broken before do not stop you.
- The check before each commit is faster, about twice as fast in a repository of 8,000 files.

## 0.16.0

### New

- **See how your repository fits together.** `python3 .substrate/substrate parts` prints each type, the words that open it, its skill, the playbook its steps come from and its files. It works this out from the files each time, so it cannot go stale.
- **Know which texts for agents to try again.** After you try a skill, an agent, a playbook, a principle or a prompt, `parts --tested` records it. `parts` lists the text again once its words change or a rule in its playbook does, and names the rule. An edit alone does not clear it. The steps of the five types say when to run it.
- **Keep one-off skills out, if you want to.** Add a `## One-off skills` table to your manifest, with a skill and a reason in each row. `check` then refuses any other skill that opens by itself and comes from no type. Skills that Substrate gave you need no row. Without the table it says nothing.

## 0.15.0

### New

- **Ask for an agent, a skill, a playbook, a principle or a prompt in plain words.** Each is now a type of its own, as a plan or a goal is. "Write a skill for cutting a release" opens its steps, which start from the one playbook for writing such a text and end with a check. In our test all 20 plain requests opened the right type, and none of 5 did before.
- **Upgrade adds the five to a repository that took the workflow library.** A skill, a command or a type of yours that answers to the same word keeps it, and upgrade says so. Agents and skills you wrote before are not checked until you map them.
- **`prompt` is a new type.** A prompt in `prompts/` is a file you can review and try before a script sends it. It needs no field.
- An agent in a repository that gave Substrate a name of its own now looks for the workflow skill by that name.
- The index lists each type's skill once.

## 0.14.1

### Fixed

- **`/substrate:upgrade` improves the types you defined yourself.** When Substrate writes better instructions, the upgrade now writes yours again from the answers you gave when you defined the type. Before, it left the old instructions in place and called them current.
- **Your own edits stay.** If you changed a type's instructions by hand, the upgrade keeps your text, shows the difference, and says how to add your change to the answers so the next version keeps it too.
- **Missing or broken answers are named.** The upgrade warns you, says which file it is, and leaves that type as it was.

## 0.14.0

### New

- **A skill gets tried on an agent before it reaches you.** Ask `/substrate:workflow` to write a skill, and it first watches fresh agents do the job without one. It writes only for what went wrong, then gives them the job again with the skill. When nothing goes wrong, it writes none and asks you for a case that did. This takes longer and costs more than before.
- **Playbooks, principles and rules get the same care.** Ask for any text that agents follow, and it goes the same way. A test or a lint comes first when one can catch the mistake. Fixing a typo stays a quick edit.

## 0.13.0

### New

- **Ask how other projects solved something before you build it.** `/substrate:workflow` has a new playbook, "Prior art". Ask how others do a thing, and it reads three to five real systems, then tells you what to copy, what to do differently and what nobody has solved.
- **Agents look at what people already use before they design something new.** The "Exhaust the Design Space" principle now asks for that first, then for the prototypes. Small changes stay small.

## 0.12.1

### Fixed

- **Worktree cleanup no longer deletes work nobody saved.** A worktree that held only new files was marked safe to delete. Cleanup now holds back new files, commits on no branch and work done since the check, and shows you what would go before it asks.
- **Skills clean up the copies they give their agents.** An agent removes a copy with nothing in it, and names each one it keeps and what it holds. You have nothing to do.

## 0.12.0

### New

- **You can test a repaired skill before you keep it.** When you turn a mistake into a lesson for a document type, `/substrate:define` can now repeat the request that went wrong, with the skill as you last committed it and as it is now, and show you both results. It tells you the price first and works in copies, so your files stay as they are. It needs the `claude` command.
- **A document type's folder no longer has to hold an `index.md`.** Set `"index": false` in the type's `answers.json` when a program reads every file in the folder, or when many branches add files to it at once.

## 0.11.1

### Fixed

- **`/substrate:workflow` asks before it posts to team chat or updates a ticket.** It used to do both without asking. When you ask for a message or an update yourself, it goes ahead. Work you can undo and eval runs still go ahead without a question.

## 0.11.0

### New

- **The skill of a document type can learn from its mistakes.** When a file comes out wrong, say so to `/substrate:define`, or run `/reflect`. The mistake goes into the type's answers as a lesson, with a request that repeats it, and the skill is written again with the new rule. In our test on decision records, the repaired skill passed every check and the old one passed 68%.
- **A new decision record can start as accepted.** The example in `/substrate:define` made every record start as proposed, even for a decision already made, and it gave a `rejected` status that no move reached. If you made a decision-record type from it, add `"accepted"` to `start` in `.substrate/kinds/<name>/answers.json` and run `/substrate:define --regenerate <name>`.

## 0.10.3

### Fixed

- **`/ketchup` has its handwritten text again.** The generated text did as well in tests, but the handwritten skills are what we measure generated ones against, so they stay. You have nothing to do.

## 0.10.2

### Fixed

- **`/ketchup` has a new text.** It still catches you up and lists each decision that waits on you. In tests beside the old text it did as well, with replies about as long. It is the first skill whose text is generated from the event model.

## 0.10.1

### Fixed

- **A broken symbolic link no longer stops `check`.** `check` crashed on a link to a missing file, so it checked nothing. Now it checks every other file. When a collection covers the link, one line names it, and the check still passes. The other commands that read your files, such as `/substrate:define` and `/substrate:map`, no longer crash on it either.

## 0.10.0

### New

- **Every change is released as soon as it is ready.** Each version now has its own tag, a [GitHub release](https://github.com/getfatday/substrate/releases) and an entry in `CHANGELOG.md` that says what changed for you. Before, changes waited for a daily release and had no notes.
