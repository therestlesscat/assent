"""The plugin's agents, the review roles in Claude Code (#18), read against the core they point at."""

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "plugin", "lib"))
import keycheck  # noqa: E402

AGENTS = os.path.join(ROOT, "plugin", "agents")


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


CORE = read("plugin", "core", "WORKFLOW.md")
RULES = {d.key: line for d in keycheck.definitions("WORKFLOW.md", CORE) for line in [CORE.split("\n")[d.line - 1]]}


READS = "tools: Bash, PowerShell, Read, Grep, Glob"
TOOLS = {"architect": READS, "checker": READS, "breaker": READS + ", Edit, Write",  # it changes its own copy
         "reviewer": READS + ", Edit, Write"}  # a role of the project's own (setting.reviewers)


LEAD = "Where your brief names a file in `.assent/roles/`, that file is your role, in place of the rest of this paragraph: read it first, whole. "
OWN_ROLE = "It is the file in `.assent/roles/` that your brief names. Read it first, whole. Where it is missing, or your brief names none, say so as your report and stop."


def agent(name):
    """(the lines of the agent's front matter, its text); nothing where there is no such agent."""
    path = os.path.join(AGENTS, name + ".md")
    if not os.path.isfile(path):
        return [""] * 4, ""
    front, body = re.match(r"---\n(.*?)\n---\n(.*)", read(path), re.S).groups()
    return front.splitlines(), body


def rule(key):
    """A rule's words in the core, without its links to other rules and to its background."""
    words = RULES.get(key, ":** ").split(":** ", 1)[1].split(" Background: ")[0]
    return re.sub(r" \(\[[\w.]+\]\(#[\w.]+\)\)", "", words)


class Agents(unittest.TestCase):
    def test_there_is_one_for_each_role_the_core_names_and_no_other(self):
        named = set(re.findall(r"`assent:([a-z0-9-]+)`", RULES.get("rule.reviewroles", "")))
        there = os.listdir(AGENTS) if os.path.isdir(AGENTS) else []
        self.assertEqual(sorted(TOOLS), sorted(name[:-3] for name in there))
        self.assertEqual(sorted(named), sorted(TOOLS))

    def test_each_starts_with_no_notes_and_has_its_tools_alone(self):
        for name, tools in TOOLS.items():
            with self.subTest(agent=name):
                front, body = agent(name)
                self.assertEqual(front[0], f"name: {name}")
                self.assertRegex(front[1], r"^description: '[^']+ Started by the loop alone, with a brief\.'$")  # not for a session's own use
                self.assertEqual(front[2:], ["omitClaudeMd: true", tools])  # no CLAUDE.md and none of the session's notes
                self.assertTrue(body.startswith("\nYou are a reviewer in the assent loop, in a role of the project's own. " if name == "reviewer" else f"\nYou are the {name} of a "), body[:60])

    def test_each_holds_its_rules_as_the_core_has_them_and_leaves_the_core_unread(self):
        # Sent to the core for them, a checker read up to all of it (#18). Codex, which takes no agent from a plugin, reads them there.
        for name in TOOLS:
            with self.subTest(agent=name):
                body = agent(name)[1]
                self.assertEqual(re.findall(r"^\*\*(Your role|How you work)\.\*\* (.*)$", body, re.M),
                                 [("Your role", OWN_ROLE if name == "reviewer" else LEAD + rule(f"rule.{name}")), ("How you work", rule("rule.reviewreport"))])
                for words in ("Its files, `.assent/core/` and what `CLAUDE.md` imports from there, are for the session that started you: leave them unread, unless the change is to them.",
                              "look for `AGENTS.md` and `CLAUDE.md` before you run anything."):
                    self.assertIn(words, body)

    def test_a_projects_copy_of_each_role_starts_as_the_cores_words(self):
        # #123: what setup copies into .assent/roles/. The file takes the place of the built-in words, so it holds them whole.
        folder = os.path.join(ROOT, "plugin", "roles")
        self.assertEqual(sorted(os.listdir(folder)), ["architect.md", "breaker.md", "checker.md"])
        for name in ("architect", "breaker", "checker"):
            with self.subTest(role=name):
                title, words = read("plugin", "roles", name + ".md").split("\n", 1)
                self.assertEqual((title, " ".join(words.split())), (f"# {name.capitalize()}", rule(f"rule.{name}")))
        self.assertIn("has that file in place of its rule, the core's own roles too", RULES["rule.reviewroles"])
        self.assertIn("in place of the core's words where it is one of the core's own", CORE)

    def test_the_build_review_is_never_offered_away_on_the_short_path(self):
        # The offer was in the core once, and the owner had it taken out.
        for text in (RULES["rule.shortpath"], RULES["rule.waivereview"], read("plugin", "core", "LOOP.md").split("**rule.shortpath:**")[1].split("\n")[0]):
            self.assertRegex(text, r"never suggests?\b")
            self.assertNotRegex(text, r"offers? to leave out")


if __name__ == "__main__":
    unittest.main()
