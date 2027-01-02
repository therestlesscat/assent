"""The format of a plan and of a proposal for the core (#19): the files of plugin/formats/, which a project gets in .assent/formats/."""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "plugin")
FOLDER = os.path.join(PLUGIN, "formats")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


RULES = dict(re.findall(r'(?m)^- <a id="((?:rule|setting|adapter)\.[a-z0-9]+)"></a>\*\*[^*]+\*\*(.*)$', read(PLUGIN, "core", "WORKFLOW.md")))
FORMATS = {name: read(FOLDER, name) for name in os.listdir(FOLDER)} if os.path.isdir(FOLDER) else {}

def headings(name):
    return re.findall(r"(?m)^## (.*)$", FORMATS.get(name, ""))


# What each file lays out: its parts, in their order. One that goes missing here is missing in every project set up later.
# A project's own file decides, so a part added here reaches a project only where the update command offers it to the owner.
OFFER = ("a part was added, taken out or moved: a project that has the file gets it only where its owner is offered it. /assent:update-core offers it, and the start "
         "message names it until they have answered, by a record of its own: not by the `Core:` line, which an agent can raise without the command (issue19.decision.5)")
PARTS = {
    "proposal.md": ["The case", "Wording proposed", "Why it belongs in the core", "What it costs"],
    "plan.md": ["Words this plan uses", "What and why", "The change", "What it costs", "Tests", "Commits", "Not in this issue", "Questions"],
}


class Formats(unittest.TestCase):
    def test_a_rule_has_each_format_read_where_its_document_is_written(self):
        named = {key: re.findall(r"(?:^|(?<=\. ))([^.]+) is laid out as `\.assent/formats/([a-z]+\.md)` says \(\[setting\.formats\]\(#setting\.formats\)\)\.", text)
                 for key, text in RULES.items()}
        self.assertEqual({k: v for k, v in named.items() if v},
                         {"rule.headings": [("A plan", "plan.md")], "rule.finaltab": [("The Final", "plan.md")], "rule.proposecore": [("A proposal", "proposal.md")]})
        self.assertEqual({f for v in named.values() for _, f in v}, set(FORMATS))

    def test_each_file_holds_its_parts_in_their_order(self):
        self.assertEqual({name: headings(name) for name in PARTS}, PARTS, OFFER)
        # What another step, or a reader who has not seen the file, goes by.
        for name, said in (("plan.md", "Questions is named Decided"), ("proposal.md", "It is public: nothing in it identifies the project")):
            self.assertIn(said, FORMATS.get(name, ""), name)

    def test_what_a_file_means_beside_the_rules_is_said_in_one_place(self):
        words = RULES.get("setting.formats", "")
        for said in ("right before the document is written", "The file decides: a part that it does not name is left out, also where a rule names it.", "no such file, or an empty one, the rules alone say what they hold; where there is none, the update command adds the plugin's own",
                     "holds over the file", "goes into its file, not into a rule", "the owner is still asked each open question."):
            self.assertIn(said, words)
        self.assertIn("and for a plan its format ([setting.formats](#setting.formats))", RULES["rule.reviewroles"])
        self.assertIn("A change to how a plan or a proposal is laid out goes into its file ([setting.formats](#setting.formats)).", RULES["rule.loopchange"])
        self.assertIn("never into memory; one to how a plan or a proposal is laid out, into its file (setting.formats).", read(PLUGIN, "core", "LOOP.md"))

    def test_each_rule_a_format_names_is_there_and_not_retired(self):
        for name, text in FORMATS.items():
            for key in re.findall(r"`((?:rule|setting|adapter)\.[a-z0-9]+)`", text):
                self.assertIn(key, RULES, name)
                self.assertFalse(RULES[key].startswith(" Retired"), (name, key))

    def test_each_format_says_whose_it_is_and_what_a_part_that_does_not_apply_does(self):
        self.assertTrue(FORMATS)
        for name, text in FORMATS.items():
            self.assertIn("This file is the project's own, and it decides: a part taken out of it is left out, also where a rule of the loop names it. "
                          "Before it go only a rule of the project's own, in `.assent/WORKFLOW.md`, and what no file can leave out (`setting.formats`).", text, name)
            self.assertRegex(text, r"None is left out: [^.]*that does not apply[^.]* says why, such as ", name)

    def test_a_plans_headings_are_its_formats_alone(self):
        # #135: how a plan is laid out is the project's own, so the rule names the format and no heading of its own.
        self.assertIn("A plan is laid out as `.assent/formats/plan.md` says", RULES["rule.headings"])
        for heading in headings("plan.md"):
            self.assertNotIn(heading.lower(), RULES["rule.headings"].lower())

    def test_setup_the_update_command_and_the_readme_name_each(self):
        for text in (read(PLUGIN, "skills", "setup", "SKILL.md"), read(PLUGIN, "skills", "update-core", "SKILL.md"),
                     read(ROOT, "README.md").split("### Choose how plans are laid out\n")[-1]):
            for name in FORMATS:
                self.assertIn(name + "`", text)


if __name__ == "__main__":
    unittest.main()
