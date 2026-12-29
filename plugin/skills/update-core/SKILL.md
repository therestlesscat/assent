---
name: update-core
description: Finish an update of assent's core in this project - settle the local rules it may have made stale, and prepare the commit. Only when the user asks for it.
disable-model-invocation: true
---

# Finish an update of the core

The owner started this; never start it yourself. When the plugin is updated, its hook replaces this project's copy of the core, `.assent/core/`, at the next session's start. This finishes that update. It changes no file but the local workflow, `.assent/WORKFLOW.md`, and what a local rule's change needs.

1. See what is left, and say it in a line or two. Each path here is from the project's top folder, `git rev-parse --show-toplevel`, wherever the session runs:
   - `git status --short -- :/.assent` shows whether the update is committed.
   - The first line of `.assent/core/WORKFLOW.md` names the copy's version, and the `Core:` line of `.assent/WORKFLOW.md` the version the local rules were last checked against. A project that keeps the core itself, as assent's own repository does, has no copy: `plugin/core/WORKFLOW.md` stands for it.
   - Where the plugin carries a newer core than the copy, the hook has not run since the plugin was updated: ask the owner to start a new session and to run this again there, and stop. In Codex the hook runs only once it is trusted again, with `/hooks`, after each update of the plugin: say that first. The plugin's core is `core/WORKFLOW.md` in its folder, `${CLAUDE_PLUGIN_ROOT}`; where that is still a name in braces, as in Codex, its folder is two folders above the one that holds this file. In Claude Code, read that file with the Read tool, not the shell.
   - Where nothing is left, say so and stop.
2. Where the `Core:` line is behind, read `rule.coreupdate` in the core, and settle each local rule with the owner as it says, and as any rule of the local workflow that changes it says. The rules are those the hook's note at this session's start lists. With no such note, they are the ones that name a key the changelog, `CHANGES.md` beside the core, gives as added, changed or retired in a version newer than the `Core:` line, and those marked "Proposed for core: assent#N" where a line of such a version ends "From assent#N". Where the `Core:` line or `CHANGES.md` is missing, the rules cannot be listed: say so, settle with the owner what is missing first, and raise no line until then.
3. Once they are settled, or where there is none, raise the `Core:` line to the copy's version. Starting this command is the owner's yes to that line.
4. Prepare one commit of what the update changed and git does not hold yet, the copy and the local workflow, as this project's workflow has a commit prepared and reviewed, but with no build review (`rule.waivereview`). It is committed only once the owner's review of it has finished. An edit there that is not the update's is named to the owner and left out. The commit is maintenance, and needs no issue (`rule.issuefirst`).
