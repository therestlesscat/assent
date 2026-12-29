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
        self.assertIn("with no build review (`rule.waivereview`)", SKILL)  # #18

    def test_without_the_hooks_note_it_finds_what_the_hook_would_and_raises_no_line_it_cannot_check(self):
        self.assertIn('newer than the `Core:` line, and those marked "Proposed for core: assent#N" where a line of such a version ends "From assent#N"', SKILL)
        self.assertIn("Where the `Core:` line or `CHANGES.md` is missing, the rules cannot be listed", SKILL)
        self.assertIn("raise no line until then", SKILL)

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
