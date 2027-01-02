"""The update-core command (#111), read against the plugin it ships in: only the owner starts it, it names the core's
keys and repeats none of rule.coreupdate's sentences, and it is the command the hook, setup and the README name."""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PLUGIN = os.path.join(ROOT, "plugin")
SKILLS = os.path.join(PLUGIN, "skills")
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
import keycheck  # noqa: E402


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


SKILL = read(SKILLS, "update-core", "SKILL.md")
CORE = read(PLUGIN, "core", "WORKFLOW.md")


class UpdateCore(unittest.TestCase):
    def test_only_the_owner_starts_it_in_either_agent(self):
        front = re.match(r"---\n(.*?)\n---\n", SKILL, re.S).group(1).splitlines()
        self.assertIn("name: update-core", front)
        self.assertIn("disable-model-invocation: true", front)
        self.assertRegex("\n".join(front), r"(?m)^description: [^:]+$")  # a second colon would end the value early
        self.assertEqual(read(SKILLS, "update-core", "agents", "openai.yaml"), "policy:\n  allow_implicit_invocation: false\n")

    def test_each_core_key_it_names_is_defined_and_it_repeats_no_step_of_the_rule(self):
        named = {r.key for r in keycheck.references("SKILL.md", SKILL)}
        self.assertTrue({"rule.coreupdate", "rule.issuefirst"} <= named)
        self.assertEqual(sorted(named - {d.key for d in keycheck.definitions("core/WORKFLOW.md", CORE)}), [])
        sentences = [s for s in re.split(r"(?<=[.;]) ", re.search(r"\*\*rule\.coreupdate:\*\* (.*)", CORE).group(1)) if len(s) > 40]
        self.assertTrue(sentences)
        for s in sentences:
            self.assertNotIn(s, SKILL)

    def test_a_plugin_newer_than_the_copy_and_nothing_left_both_stop_it(self):
        self.assertRegex(SKILL, r"carries a newer core than the copy,.* start a new session and to run this again there, and stop\.")
        self.assertIn("Where nothing is left, say so and stop.", SKILL)
        # Codex runs no hook of an updated plugin until it is trusted again, and Claude Code's shell reads no file of the plugin's.
        self.assertIn("only once it is trusted again, with `/hooks`, after each update of the plugin", SKILL)
        self.assertIn("read that file with the Read tool, not the shell", SKILL)

    def test_it_looks_from_the_projects_top_and_commits_nothing_itself(self):
        # git reads a plain path from the session's folder: in a subfolder it would find nothing left to commit.
        self.assertIn("`git status --short -- :/.assent`", SKILL)
        self.assertIn("It is committed only once the owner's review of it has finished.", SKILL)
        # Told only that, a small model committed the update before the review in 4 of 5 sessions where git commit was allowed (#19).
        self.assertIn("Stage it, show the owner its message whole, ask for their review, and end there: run no `git commit` before they have answered.", SKILL)
        self.assertIn("with no build review (`rule.waivereview`)", SKILL)  # #18

    def test_it_adds_the_default_reviewers_only_where_there_are_none(self):
        # #122: a project set up before setup wrote them has none, also where its core is up to date.
        self.assertIn("`.assent/settings.json` where that has no `reviews`", SKILL)
        self.assertLess(SKILL.index("or it has none, as in a project set up before setup wrote it: then step 4 is still to do."), SKILL.index("Where nothing is left, say so and stop."))
        step = re.search(r"(?ms)^4[.] (.*?)^5[.] ", SKILL)[1]
        # A script, as an agent told to do it by hand wrote the default over a project's own reviewers.
        self.assertIn('run `"${CLAUDE_PLUGIN_ROOT}/scripts/add-defaults"`, with no `bash` or `sh` before it', step)
        self.assertIn('"<plugin>/hooks/run.ps1" add-defaults`', step)
        self.assertIn("Never do this by hand: where it adds nothing or cannot run, change nothing.", step)
        self.assertNotIn('"reviews": {', SKILL)
        self.assertIn("the copy, the local workflow, that block and those files", SKILL)

    def test_it_adds_the_reviewers_instructions_that_are_missing_and_leaves_the_owners(self):
        self.assertIn("So it is where `.assent/roles/` lacks `architect.md`, `checker.md` or `breaker.md`, but for a role whose settings name an `agent`, and where `.assent/formats/` lacks `plan.md` or `proposal.md`.", SKILL)  # #123

    def test_without_the_hooks_note_it_finds_what_the_hook_would_and_raises_no_line_it_cannot_check(self):
        self.assertIn('newer than the `Core:` line, and those marked "Proposed for core: assent#N" where a line of such a version ends "From assent#N"', SKILL)
        self.assertIn("Where the `Core:` line or `CHANGES.md` is missing, the rules cannot be listed", SKILL)
        self.assertIn("raise no line until then", SKILL)

    def test_it_runs_the_key_check_before_its_commit_and_names_removed_keys_as_code(self):  # #134
        step = SKILL.split("\n5. ", 1)[1].split("\n6. ", 1)[0]
        self.assertIn('`"${CLAUDE_PLUGIN_ROOT}/scripts/check-keys"`, with no `bash` or `sh` before it', step)
        self.assertIn('"<plugin>/hooks/run.ps1" check-keys`', step)
        self.assertLess(step.index("check-keys"), step.index("prepare one commit"))
        self.assertIn("A local rule kept or reworded names a removed key as code, not as a link.", SKILL)
        self.assertIn("Pass on what it says: a local rule that links a key the core removed goes back to step 2.", step)
        core = open(os.path.join(ROOT, "plugin", "core", "WORKFLOW.md"), encoding="utf-8").read()
        self.assertIn("A rule the newer core removed that no local rule names is named to the owner too, with its "
                      "changelog line; a local rule kept or reworded names a removed key as code, not as a link.", core)
        self.assertIn("so is a removed rule, setting or adapter of the core, which a text that still names it names as "
                      "code, but a changelog or a backgrounds file, which keep their links as history.", core)

    def test_setup_and_the_readme_name_it_and_the_hook_names_only_commands_there_are(self):
        for text in (read(SKILLS, "setup", "SKILL.md"), read(ROOT, "README.md")):
            self.assertIn("`/assent:update-core`", text)
            self.assertIn("`$assent:update-core`", text)
        named = set(re.findall(r"assent:([a-z][a-z-]*)", read(PLUGIN, "lib", "load.py")))
        self.assertIn("update-core", named)
        for name in named:
            self.assertTrue(os.path.isfile(os.path.join(SKILLS, name, "SKILL.md")), name)


if __name__ == "__main__":
    unittest.main()
