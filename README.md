# ![Assent — Delegate the coding, not the engineering.](docs/images/assent-banner.png)

Assent is a plugin for Claude Code and Codex that puts you in charge of planning and committing changes. You approve the plan before the agent writes code, and you review the staged changes before it commits. In the standard workflow, two fresh agents with different jobs review both the plan and the implementation before you do.

[Install](#install) · [Set up a project](#set-up-a-project) · [Update](#update) · [Troubleshooting](#troubleshooting)

![The standard Assent workflow. Fresh agents review the plan before you approve it and the tested change before you finish your review. A push requires a separate request.](docs/images/assent-workflow.png)

## How it works

1. **Decide what to build.** The agent drafts a plan for the issue. Two fresh agents review it, unless you [choose others](#choose-your-reviewers): the architect asks whether it is the right design, and the breaker builds it and tries to make it fail. You answer numbered questions in the document and decide when to start. For a change of a few lines, you can agree to take the short path and plan in chat.
2. **Review what changed.** When you give the go-ahead, the agent posts the plan on the issue and starts building. For each commit, it runs the tests and has two fresh agents review the change before handing it to you: the checker looks for what is untrue, and the breaker for what fails.
3. **Finish the review.** Inspect the staged changes in your preferred tool and give the agent your feedback. Once you finish the review, the agent commits. It pushes only when you ask.

**Short answers work.** Use `ar` to take a recommendation, or `y` when a question lists no options, a letter to choose a listed option, or `ar all` to accept every open recommendation. A sequence such as `ar ar` answers questions in order.

**Choose your review tool.** Assent waits for your word. If you name a tool, the agent reads its instructions and records the procedure in your project's local workflow. For example, [agent-review.nvim](https://github.com/therestlesscat/agent-review.nvim) shows changes in Neovim and sends your comments back to Claude Code or Codex.

### A decision in practice

Suppose a user requests the same download twice. You choose how the app should respond. The agent updates the plan and waits for you to authorize the build.

[![Illustrative terminal exchange. You choose B to reuse the active download. The agent then asks whether to post the plan and start building.](docs/images/assent-terminal.png)](docs/media/assent-walkthrough.mp4)

[View the 21-second walkthrough](docs/media/assent-walkthrough.mp4) · Silent, simulated exchange. The wording and layout are illustrative.

## Install

Use **Python 3.8 or newer**. On Windows, Claude Code also needs **Git for Windows** for Git Bash. Codex on Windows needs Git but can run without Git Bash. Both clients install only the `plugin/` directory.

### Claude Code

```sh
claude plugin marketplace add therestlesscat/assent
claude plugin install assent@assent
```

### Codex

```sh
codex plugin marketplace add therestlesscat/assent
codex plugin add assent@assent
```

> [!IMPORTANT]
> **Trust the loading hook after installation and every plugin update.** Codex trusts the plugin's files as a whole. Without trust, the hook cannot deliver the workflow, and `codex exec` gives no warning.

1. Start `codex` and type `/hooks`.
2. Open **SessionStart**, select **Loading assent's workflow**, and press `t` to trust it.
3. Check that the box shows `[x]`. Once trusted, Enter or Space toggles the hook on or off.
4. Start a new session for the change to take effect.

## Set up a project

Run setup inside the project. Only you can start it.

| Action | Claude Code | Codex |
| --- | --- | --- |
| Set up this project | `/assent:setup` | `$assent:setup` |
| Propose lessons before `/clear` | `/assent:learnings` | `$assent:learnings` |
| Finish an update of the core | `/assent:update-core` | `$assent:update-core` |

Choose where each agent writes plans, the full test command and timeout, and any alternative spellings of `git` and `gh` on this machine. Setup shows you each proposed file change, waits for approval, then writes the files and runs the settings and key checks.

### Choose your reviewers

Two agents review each plan, the architect and the breaker, and two each commit, the checker and the breaker. Setup writes this default into `.assent/settings.json`:

```json
"reviews": {
  "plan": ["architect", "breaker"],
  "commit": ["checker", "breaker"],
  "roles": {
    "architect": {
      "claude": { "model": "default", "effort": "default" },
      "codex": { "model": "default", "effort": "default" }
    },
    "checker": {
      "claude": { "model": "default", "effort": "default" },
      "codex": { "model": "default", "effort": "default" }
    },
    "breaker": {
      "claude": { "model": "default", "effort": "default" },
      "codex": { "model": "default", "effort": "default" }
    }
  }
}
```

To change it, edit it there. What you leave out stays as it is here. Where the file has no `reviews`, or `.assent/roles/` lacks a built-in role's file, `/assent:update-core` (`$assent:update-core` in Codex) adds it. The list is then yours: it stays as it is if assent's own default changes. To use one of the examples below, change the lines that are there, as a key set twice counts only once, the last.

- **How many agents:** one for each name in a list. Each one costs tokens at every review. Only the breaker breaks the code on purpose to see whether the tests notice: without it, no reviewer does. An empty list, `[]`, switches that review off, and the agent tells you each time that none ran.
- **Model and effort:** for each role, in Claude Code and in Codex. `default` is the session's own, or the one in `CLAUDE_CODE_SUBAGENT_MODEL` where you have set that in Claude Code. Claude Code takes a short model name, such as `opus`, and not a version, which goes in [an agent file](#an-exact-model-version-in-claude-code); Codex takes the model's full name.
- **Their instructions:** a file for each in `.assent/roles/`. Setup writes the built-in ones there in full: edit one, such as `breaker.md`, and the reviewer follows yours. They are the project's from then on: a later version of assent does not change them yet, edited or not. Any other name is a role of your own. How every reviewer works, such as in a clone and never in your files, stays in the plugin.
- **On this machine only:** the same settings in `.assent/settings.local.json`. A list there takes the place of the committed one, and picks from the same role files.

For example, a third reviewer for each commit, and the breaker on a model of its own:

```json
"reviews": {
  "commit": ["checker", "breaker", "security"],
  "roles": {
    "breaker": {
      "claude": { "model": "opus", "effort": "high" },
      "codex": { "model": "gpt-6.3-astra", "effort": "high" }
    }
  }
}
```

The new role's file, `.assent/roles/security.md`:

```markdown
# Security

Your question: how could someone misuse this change?

- Who chooses each value that reaches it, and what could they gain by choosing it badly?
- What can be read or changed now that could not before, and by whom?
- Name the worst case, and how likely someone is to try it.
```

The agent asks the plugin for these right before each review, so a change counts at once, also in a session that is already running. A misspelled role or a missing file is named and left out, and the rest holds.

#### An exact model version in Claude Code

Claude Code starts an agent only on a short model name. An exact version goes in an agent file of your own, which a role then names. Copy the built-in file of that role, such as [`breaker.md`](plugin/agents/breaker.md), to `.claude/agents/exact-breaker.md`. Change its name and add a `model` line, so that it starts like this, and keep the rest as it is:

```markdown
---
name: exact-breaker
description: 'Reviews a plan or a prepared commit of the assent loop by trying to make it fail. Started by the loop alone, with a brief.'
model: inherit  # the session's own; or an exact version, such as claude-opus-5-5
omitClaudeMd: true
tools: Bash, PowerShell, Read, Grep, Glob, Edit, Write
---
```

Then name it for that role:

```json
"reviews": {
  "roles": {
    "breaker": { "claude": { "agent": "exact-breaker" } }
  }
}
```

- **Model:** `inherit` is the session's own. Put your version in its place. With no `model` line it is what the settings call `default`: the session's too, or the one in `CLAUDE_CODE_SUBAGENT_MODEL` where you have set that.
- **Effort:** with no `effort` line it is the session's. An agent on another model does not get that, so add a line with your version, such as `effort: high`.
- **In the settings,** a model or an effort is not set beside `agent`, as the file holds them. Set in `.assent/settings.local.json`, they take its place on that machine.
- **One file for each role,** as each holds its own role's rules. An agent of yours that is no such copy, such as a general code reviewer, would have none of them. For a role you wrote yourself, copy [`reviewer.md`](plugin/agents/reviewer.md).
- **After an update of assent** your copy keeps the old rules. Where the built-in file has changed, copy it again.
- **A new file** counts from your next message, and from the next run in Codex and with `claude -p`. Until then, and where the file is missing, the built-in reviewer runs and you are told. A changed file counts from then too, and runs as it was before that.
- **One version for everything:** to pin what `opus` means for the whole project, reviewers or not, set `ANTHROPIC_DEFAULT_OPUS_MODEL` under `env` in `.claude/settings.json`, and no agent file is needed.
- **In Codex** `agent` names one from `.codex/agents/`: a TOML file with a `name`, a `description` and, as its `developer_instructions`, the built-in file's text below its second `---`. You need it only for more than a model and an effort, as `model` takes a version there.

<details>
<summary><strong>Files setup creates or updates</strong></summary>

| Path | Purpose |
| --- | --- |
| `.assent/core/` | A project copy of `LOOP.md`, `WORKFLOW.md`, `WORKFLOW-BACKGROUND.md`, `CHANGES.md`, the license and the selected test and plan document adapters. |
| `.assent/WORKFLOW.md` | Project rules and values for core settings. Most of these values still need to be written. |
| `.assent/settings.json` | Tool-readable settings for the adapters, test command, timeout and reviewers. |
| `.assent/roles/` | What each built-in reviewer is told to do, yours to edit. |
| `.assent/formats/` | How a plan and a proposal for the core are laid out, yours to edit. |
| `.assent/settings.local.json` | Machine-specific spellings of Git and GitHub CLI commands, if any. |
| `.gitignore` | Keeps `.assent/settings.local.json` out of Git. |
| `CLAUDE.md` | Imports the loop, adapters, local workflow and settings in full for Claude Code. |
| `AGENTS.md` | Lists the same files at the top for Codex sessions without trusted hooks. |

Assent recognizes its own repository by the opening version line (`<!-- assent core ...`) in `plugin/core/WORKFLOW.md`. Setup skips the copy there and the hook supplies the adjacent `LOOP.md`.

</details>

### Choose how plans are laid out

How the agent lays out a plan, and an issue that proposes a change to assent's own rules, is a file in `.assent/formats/`: its parts and their order. Setup writes the built-in ones there:

| File | What it lays out |
| --- | --- |
| `plan.md` | A plan: in its doc, in the chat, and as it is posted on its issue |
| `proposal.md` | An issue in assent's own repository that proposes a change to its rules |

Edit a file, and the agent follows yours: it reads the file each time it writes such a document. For example, to have each plan say what happens to stored data, add this to `plan.md`, above `## What it costs`:

```markdown
## Migration
What happens to data that is already stored.
```

What you see in a file is what you get: a heading you take out is left out. A part that does not apply keeps its heading and says why, so that you can tell it from one that was forgotten. Whatever a file leaves out, the agent still asks you each open question.

The files are the project's: a later version of assent does not change them, edited or not. A rule of your own in `.assent/WORKFLOW.md` goes before them. A project set up before they were there gets them from `/assent:update-core` (`$assent:update-core` in Codex), which adds each one that is missing, changes none that is there, and says which differ from the built-in ones. To have no format for one, empty its file: a deleted one is offered again at each start.

Other documents, such as an issue, a comment or a commit message, are written as assent's rules say.

## What the agent reads

Each project keeps a copy of the shared rules alongside its own workflow. The agent starts with a short guide and reads detailed instructions as it reaches each step.

![At session start the agent loads LOOP.md, the local workflow, adapters and settings. At each step it reads the relevant 2 to 23 KB of WORKFLOW.md.](docs/images/assent-context.png)

| Core file | What it explains |
| --- | --- |
| [LOOP.md](plugin/core/LOOP.md) | When each step starts and which rules always apply. |
| [WORKFLOW.md](plugin/core/WORKFLOW.md) | The detailed rules for each step. |
| [WORKFLOW-BACKGROUND.md](plugin/core/WORKFLOW-BACKGROUND.md) | The cases that led to those rules. |
| [CHANGES.md](plugin/core/CHANGES.md) | What changed between versions. |

**Context and cost.** The startup guide is about 8 KB. Each step reads 2–23 KB of the roughly 92 KB workflow. Reviewers also read the plan or change and surrounding code. Token use depends on the model and material. A review runs two agents, or one for a commit of documentation alone, unless [your settings](#choose-your-reviewers) name others. Before running any others at once, the agent explains the cost and asks for approval.

### Session startup

The loading hook runs when either client starts a session, after `/clear`, and after each compaction. It reports anything that needs your attention. Codex displays the notice after your first prompt.

<details>
<summary><strong>How Assent updates the project copy and checks local rules</strong></summary>

- **Newer plugin core.** The hook replaces the project's core files, license and already selected adapters. It gives the session the intervening changelog and reports the uncommitted copy at each start until you commit it.
- **Older plugin.** The hook leaves the project copy alone and asks you to update that client's plugin.
- **Local rules.** If the local workflow's `Core:` version trails the core, the hook checks the intervening changelog for added, changed, retired or removed rules, settings and adapters referenced locally, and names each removed one that no local rule references. It also flags local proposals adopted through issues. You decide whether to remove, keep or reword each affected rule. The agent updates `Core:` with your approval. Until then, each start repeats the list.
- **Older Claude imports.** When an update first brings in `LOOP.md`, Assent tells the session once if `CLAUDE.md` still imports the entire core. Codex shows you the notice once. Claude Code repeats it until you replace that import with `LOOP.md` yourself or rerun setup. The previous behavior continues in the meantime.
- **Prompt timing.** Interactive Claude Code reads the updated copy on the first prompt. A session launched with `claude -p` has already read the old copy before the hook runs. If it still has the old core, it is instructed to ask for `/clear`.

</details>

<details>
<summary><strong>What the hook delivers and what you see</strong></summary>

Claude Code imports the files through `CLAUDE.md`. In Codex, a single command reading a long file can lose the middle. The hook supplies the complete startup guide, adapters, local workflow and settings. If the project has no `LOOP.md` yet, it supplies the full core instead.

The hook tells both clients about a missing core copy and tells Claude Code if its imported `LOOP.md` is missing. In a Git worktree, ignored files are absent, so the hook points to the main checkout's `.assent/settings.local.json` and supplies its full contents to Codex. Claude Code receives only the command that says who reviews when there is nothing else to report.

On screen, you'll see pending core changes, affected local rules, missing files, mistakes in your reviewer settings, copy or hook failures, and an older installed plugin. For example:

```text
assent: the core was updated from 0.22.0.121 to 0.23.0.122.
  To finish the update, type /assent:update-core and send it.
  The agent then asks you about 2 local rules that may need a change, and prepares the commit.
  What changed: .assent/core/CHANGES.md
```

The hook stays quiet when no action is needed. It ignores unrelated uncommitted files and newer published versions you have yet to install.

</details>

## Turn a correction into a rule with `learnings`

Before `/clear`, run **`/assent:learnings` in Claude Code** or **`$assent:learnings` in Codex**. You start this step. The agent proposes one line per lesson and suggests where it belongs. You choose what to save.

![A fix arrives after review. You run Assent’s learnings command, approve the proposed rule, and the agent saves it to the local workflow. Approved lessons can go to the local workflow, AGENTS.md or memory. A later session reads the rule and asks before committing a late fix.](docs/images/assent-learnings.png)

*The three-minute gap comes from [issue #77](https://github.com/therestlesscat/assent/issues/77). That lesson is now one of Assent's shared rules, so every project already has it. The example illustrates how you could capture one like it with `learnings` in your own project.*

Under `rule.learnings`, a lesson can go into the project’s local workflow, `AGENTS.md` or memory. Saving a project rule in the local workflow makes it available to future sessions, even if you switch between Claude Code and Codex.

You can separately ask at any time to propose a shared core rule. The agent checks `rule.corefit`, searches this repository's existing issues, and shows you the full issue text. It files the proposal only with your approval.

## Update

### Claude Code updates

For this marketplace, automatic updates are off by default. To enable them, open `/plugin` → **Marketplaces** → **assent** → **Turn on auto-update**. This option appears only under Marketplaces. Claude Code then fetches updates in the background within about ten minutes of the first message in a session.

To update manually, run these commands in the project.

```sh
claude plugin marketplace update assent
claude plugin update assent@assent
```

Run `/reload-plugins` or restart Claude Code. An open session keeps its loaded plugin version even after `/clear`.

<details>
<summary><strong>Switch a Claude Code installation from rc to main</strong></summary>

A marketplace added with `#rc` stays on that branch. Removing the marketplace also uninstalls Assent from **every project**. To switch, run:

```sh
claude plugin marketplace remove assent
claude plugin marketplace add therestlesscat/assent
claude plugin install assent@assent
```

For a project or local installation, run the install command inside each relevant project with its original `--scope project` or `--scope local` option.

</details>

### Codex updates

Codex fetches updates at startup. To fetch one immediately:

```sh
codex plugin marketplace upgrade assent
```

Start a new session, [trust the hook again](#codex), then start another session to use it.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Codex misses workflow instructions | Check `/hooks` after each update. Without a trusted, enabled hook, Codex falls back to the files listed in `AGENTS.md` and may truncate long files. |
| Codex ignores the hook response | On Linux and macOS, Codex uses `$SHELL -lc`. Output from your login profile can make Codex treat the response as plain text or discard it. Keep shell startup quiet. |
| Claude Code on Windows reports a startup failure | Install Git for Windows. Claude Code runs the hook in Git Bash. Its PowerShell fallback cannot launch this hook, so startup actions and setup's copy and check commands fail. The core still loads through `CLAUDE.md`. |
| Startup says hooks are off | Check for Python 3.8+. Without it, core replacement, Codex workflow delivery and setup checks are skipped. Codex falls back to `AGENTS.md`. In a project that is set up, both agents receive and display a one-line notice, Codex after the first prompt. |

<details>
<summary><strong>How the launcher finds Python</strong></summary>

Every hook and every command except `assent-copy` uses Python. The launcher looks for `python3`, `python` or `py`. It skips the Microsoft Store alias on Windows and the macOS `/usr/bin/python3` placeholder before Apple's Command Line Tools are installed.

On Windows, Codex runs the launcher in Windows PowerShell 5.1 and looks for `py -3`, `python` or `python3`. The launcher tells Python Install Manager to avoid installing Python. Only the manager's own configuration file or an administrator's policy can override that request.

</details>

## Development and license

Use [main](https://github.com/therestlesscat/assent/tree/main) for ready-to-use changes. Work in progress lands on [rc](https://github.com/therestlesscat/assent/tree/rc) first. Until v1, the development version combines three numbers updated with plugin changes and the repository commit count, for example `0.23.0.124`.

Assent uses the [MIT license](LICENSE). Setup places a copy in `.assent/core/LICENSE`. Existing projects receive it with the next newer core or when setup runs again. It covers the files in that directory only. Your project's own files keep their existing licensing.
