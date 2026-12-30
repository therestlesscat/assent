"""24c: a project's settings, checked against the key table and merged (#24, parts 3 and 4)."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "plugin", "lib"))
import settings  # noqa: E402

C, L = settings.COMMITTED, settings.LOCAL
ADAPTERS = ("testrun-command", "plandoc-claude-docs", "plandoc-chatgpt-pages")
GOOD = {
    "commands": {"git": ["git"], "gh": ["gh"]},
    "adapters": {
        "testrun": {"name": "command", "command": "tools/test", "timeout": 300},
        "plandoc": {"claude": {"name": "claude-docs"}, "codex": {"name": "chatgpt-pages"}},
    },
}


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class Case(unittest.TestCase):
    """A throwaway plugin carrying three adapters, and a project beside it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.tmp.name)
        self.plugin = os.path.join(top, "plugin")
        for folder, names in (("scripts", ("check-settings",)), ("lib", [n for n in os.listdir(os.path.join(ROOT, "plugin", "lib")) if n.endswith(".py")]),
                              ("hooks", ("run.sh",))):
            os.makedirs(os.path.join(self.plugin, folder))
            for name in names:
                shutil.copy(os.path.join(ROOT, "plugin", folder, name), os.path.join(self.plugin, folder))
        os.makedirs(os.path.join(self.plugin, "adapters"))
        for name in ADAPTERS:
            with open(os.path.join(self.plugin, "adapters", name + ".md"), "w", encoding="utf-8") as f:
                f.write("An adapter.\n")
        self.root = os.path.join(top, "project")
        os.makedirs(os.path.join(self.root, ".assent"))
        subprocess.run(["git", "init", "-q", self.root], check=True, env=clean_env(), timeout=60)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, path, value):
        with open(os.path.join(self.root, path), "w", encoding="utf-8") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))

    def check(self):
        return settings.check(self.root, self.plugin)

    def fails(self):
        merged, fails = self.check()
        self.assertIsNone(merged)
        return fails


class Failures(Case):
    def test_a_good_file_passes_and_is_its_own_merged_result(self):
        self.put(C, GOOD)
        self.assertEqual(self.check(), (GOOD, []))

    def test_an_unknown_key(self):
        self.put(C, dict(GOOD, gate="ask"))
        self.assertEqual(self.fails(), [f"{C}: gate is not a key the settings know"])

    def test_a_review_adapter_is_not_a_key_the_settings_know(self):
        self.put(C, dict(GOOD, adapters=dict(GOOD["adapters"], review={"name": "agent-review"})))
        self.assertEqual(self.fails(), [f"{C}: adapters.review is not a key the settings know"])

    def test_an_unknown_key_inside_an_adapter(self):
        bad = json.loads(json.dumps(GOOD))
        bad["adapters"]["testrun"]["tol"] = "/x"
        self.put(C, bad)
        self.assertEqual(self.fails(), [f"{C}: adapters.testrun.tol is not a key the testrun adapter command takes"])

    def test_a_required_key_missing(self):
        bad = json.loads(json.dumps(GOOD))
        del bad["adapters"]["plandoc"]["claude"]["name"]
        del bad["adapters"]["testrun"]["command"]
        del bad["adapters"]["testrun"]["timeout"]
        self.put(C, bad)
        self.assertEqual(sorted(self.fails()), [
            f"{C}: adapters.plandoc.claude.name is missing, in this file and the local one",
            f"{C}: adapters.testrun.command is missing, in this file and the local one",
            f"{C}: adapters.testrun.timeout is missing, in this file and the local one",
        ])

    def test_an_entry_with_values_and_no_name_is_named_once(self):
        bad = json.loads(json.dumps(GOOD))
        del bad["adapters"]["testrun"]["name"]
        self.put(C, bad)
        self.assertEqual(self.fails(), [f"{C}: adapters.testrun.name is missing, in this file and the local one"])

    def test_a_value_of_the_wrong_kind(self):
        bad = json.loads(json.dumps(GOOD))
        bad["commands"]["git"] = "git"
        bad["adapters"]["testrun"]["timeout"] = "300"
        self.put(C, bad)
        self.assertEqual(self.fails(), [
            f'{C}: commands.git is "git", not a list of spellings',
            f'{C}: adapters.testrun.timeout is "300", not a whole number of seconds',
        ])

    def test_more_values_of_the_wrong_kind(self):
        for key, value, what in (("timeout", 0, "0, not a whole number of seconds"),
                                 ("timeout", True, "true, not a whole number of seconds"),
                                 ("timeout", 300.5, "300.5, not a whole number of seconds"),
                                 ("command", "", '"", not a text')):
            bad = json.loads(json.dumps(GOOD))
            bad["adapters"]["testrun"][key] = value
            self.put(C, bad)
            self.assertEqual(self.fails(), [f"{C}: adapters.testrun.{key} is {what}"])
        bad = json.loads(json.dumps(GOOD))
        bad["commands"]["gh"] = ["gh", ""]
        self.put(C, bad)
        self.assertEqual(self.fails(), [f'{C}: commands.gh is ["gh", ""], not a list of spellings'])

    def test_a_name_that_is_not_an_adapters_name(self):
        for name in (5, "../plandoc-claude-docs", "Claude-Docs", ""):
            bad = json.loads(json.dumps(GOOD))
            bad["adapters"]["plandoc"]["claude"]["name"] = name
            self.put(C, bad)
            self.assertEqual(self.fails(), [f"{C}: adapters.plandoc.claude.name is {json.dumps(name)}, not an adapter's name"])

    def test_an_adapter_the_plugin_does_not_carry(self):
        bad = json.loads(json.dumps(GOOD))
        bad["adapters"]["plandoc"]["claude"]["name"] = "other-doc"
        self.put(C, bad)
        self.assertEqual(self.fails(), [
            f'{C}: adapters.plandoc.claude.name is "other-doc": the plugin carries no adapters/plandoc-other-doc.md'])

    def test_a_byte_order_mark_is_read_as_the_loading_hook_reads_it(self):
        self.put(C, "\ufeff" + json.dumps(GOOD))
        self.assertEqual(self.check(), (GOOD, []))

    def test_a_file_that_is_not_json(self):
        self.put(C, '{"commands": {},}')
        fails = self.fails()
        self.assertEqual(len(fails), 1)
        self.assertTrue(fails[0].startswith(f"{C}: not valid JSON: "), fails)

    def test_a_local_file_that_is_not_json_is_named_as_the_local_one(self):
        self.put(C, GOOD)
        self.put(L, "gh.exe")
        self.assertTrue(self.fails()[0].startswith(f"{L}: not valid JSON: "))

    def test_a_broken_committed_file_beside_a_local_one_is_its_only_failure(self):
        self.put(C, '{"commands": {},}')
        self.put(L, {"commands": {"gh": ["gh.exe"]}})
        fails = self.fails()
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith(f"{C}: not valid JSON: "), fails)

    def test_no_committed_file_and_a_broken_local_one(self):
        self.put(L, "gh.exe")
        fails = self.fails()
        self.assertEqual(len(fails), 2, fails)
        self.assertTrue(fails[0].startswith(f"{L}: not valid JSON: "), fails)
        self.assertEqual(fails[1], f"{C}: missing: setup writes it")

    def test_deep_nesting_is_named_not_a_traceback(self):
        self.put(C, "[" * 100000 + "]" * 100000)
        self.assertTrue(self.fails()[0].startswith(f"{C}: not valid JSON: "))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads any file")
    def test_a_file_that_cannot_be_read(self):
        self.put(C, GOOD)
        os.chmod(os.path.join(self.root, C), 0)
        self.assertEqual(self.fails(), [f"{C}: could not be read: Permission denied"])

    def test_a_file_that_is_not_an_object(self):
        self.put(C, "[]")
        self.assertEqual(self.fails(), [f"{C}: the file is [], not an object"])

    def test_no_committed_file(self):
        self.assertEqual(self.fails(), [f"{C}: missing: setup writes it"])

    def test_a_failure_in_the_local_file_names_the_local_file(self):
        self.put(C, GOOD)
        self.put(L, {"adapters": {"plandoc": {"codex": {"name": "nosuch"}}}, "commands": {"gh": "gh.exe"}})
        self.assertEqual(self.fails(), [
            f'{L}: commands.gh is "gh.exe", not a list of spellings',
            f'{L}: adapters.plandoc.codex.name is "nosuch": the plugin carries no adapters/plandoc-nosuch.md',
        ])


class Merge(Case):
    def test_a_local_file_adds_a_spelling_and_sets_the_test_runs_time_limit(self):
        self.put(C, GOOD)
        self.put(L, {"commands": {"git": ["git", "git.exe"]}, "adapters": {"testrun": {"timeout": 600}}})
        merged, fails = self.check()
        self.assertEqual(fails, [])
        self.assertEqual(merged["commands"], {"git": ["git", "git.exe"], "gh": ["gh"]})
        self.assertEqual(merged["adapters"]["testrun"], {"name": "command", "command": "tools/test", "timeout": 600})
        self.assertEqual(merged["adapters"]["plandoc"], GOOD["adapters"]["plandoc"])

    def test_a_local_value_replaces_and_cannot_remove(self):
        self.assertEqual(settings.merge({"a": 1, "b": [1, 2], "c": {"d": 1}}, {"a": 2, "b": [], "c": {}}),
                         {"a": 2, "b": [1, 2], "c": {"d": 1}})

    def test_a_local_lists_own_duplicates_are_dropped(self):
        self.assertEqual(settings.merge(["gh"], ["gh.exe", "gh.exe", "gh"]), ["gh", "gh.exe"])


class Reviews(Case):
    """Who reviews a plan and a commit (#18): the `reviews` settings and .assent/roles/, by the settings check."""

    OWN = "a plan by 2: architect, breaker; a commit by 2: checker, breaker"
    NOT = "which is no role of the core, and .assent/roles/{0}.md is missing, empty or cannot be read"

    def told(self, reviews=None, program="claude", local=None, files={}, env={}):
        """Who reviews as the check says it, or what it says is wrong."""
        os.makedirs(os.path.join(self.root, ".assent", "roles"), exist_ok=True)
        for name, text in files.items():
            self.put(f".assent/roles/{name}", text)
        self.put(C, dict(GOOD, reviews=reviews) if reviews is not None else GOOD)
        if local is not None:
            self.put(L, {"reviews": local})
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=self.root,
                           capture_output=True, text=True, timeout=60,
                           env=dict({k: v for k, v in clean_env().items() if k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}, **dict({"HOME": self.tmp.name}, **env)))
        self.assertNotIn("Traceback", r.stderr)
        self.notes = [l for l in r.stderr.splitlines() if l.startswith("this may be a mistake: ")]
        if r.returncode:
            return r.stdout.splitlines()
        self.printed = json.loads(r.stdout).get("reviews", {})
        return "".join(l[len(f"reviews in {program}: "):] for l in r.stderr.splitlines() if l.startswith(f"reviews in {program}: "))

    def test_with_nothing_set_they_are_the_cores_own(self):
        for reviews in (None, {}):
            self.assertEqual(self.told(reviews), self.OWN)

    def test_a_list_gives_an_agent_for_each_name_and_a_file_its_words(self):
        reviews = {"commit": ["breaker", "security"], "roles": {"breaker": {"claude": {"model": "opus", "effort": "high"}, "codex": {"effort": "low"}}}}
        extra, own = ".assent/roles/breaker.md added to its role", "security (.assent/roles/security.md is its role)"
        for program, mine in (("claude", "model opus, effort high"), ("codex", "effort low")):
            self.assertEqual(self.told(reviews, program, files={"security.md": "x\n", "breaker.md": "x\n"}),
                             f"a plan by 2: architect, breaker ({mine}, {extra}); a commit by 2: breaker ({mine}, {extra}), {own}")

    def test_a_file_alone_adds_to_a_role(self):
        self.assertEqual(self.told(files={"checker.md": "x\n"}),
                         "a plan by 2: architect, breaker; a commit by 2: checker (.assent/roles/checker.md added to its role), breaker")

    def test_default_is_the_sessions_own_as_a_field_left_out_is(self):
        team = {"roles": {"breaker": {"claude": {"model": "default", "effort": "default"}, "codex": {"model": "gpt-6.3-astra", "effort": "default"}}}}
        self.assertEqual(self.told(team), self.OWN)
        self.assertEqual(self.told(team, "codex"), self.OWN.replace("breaker", "breaker (model gpt-6.3-astra)"))
        self.assertEqual(self.told(team, "codex", local={"roles": {"breaker": {"codex": {"model": "default"}}}}), self.OWN)  # one machine's way back

    def test_only_a_key_of_the_reviewers_set_twice_is_their_mistake(self):
        good = json.dumps(GOOD)[1:-1]
        for text, said in (('{%s, "commands": {}}', None), ('{%s, "reviews": {"plan": ["breaker"], "plan": ["architect"]}}', "plan"),
                           ('\ufeff{%s, "reviews": {"roles": {"breaker": {"claude": {}, "claude": {}}}}}', "claude")):
            with self.subTest(text=text):
                os.makedirs(os.path.join(self.root, ".assent"), exist_ok=True)
                self.put(C, text % good)
                r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=self.root, capture_output=True, text=True, timeout=60, env=clean_env())
                self.assertEqual([l for l in r.stdout.splitlines() if "twice" in l], [f"{C} sets {said} twice, and only the last one counts"] if said else [])

    def test_a_broken_settings_file_is_named_once(self):
        for path in (C, L):
            with self.subTest(path=path):
                self.put(C, GOOD)
                self.put(path, "{")
                r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=self.root, capture_output=True, text=True, timeout=60, env=clean_env())
                self.assertEqual((r.returncode, len([l for l in r.stdout.splitlines() if l.startswith(path)])), (1, 1), r.stdout)

    def test_an_empty_list_switches_a_review_off(self):
        off = "nobody, as its list is empty: that review is not run here, and the owner is told so"
        self.assertEqual(self.told({"plan": []}), f"a plan by {off}; a commit by 2: checker, breaker")
        self.assertEqual(self.told({"plan": ["breaker"]}, local={"commit": []}), f"a plan by 1: breaker; a commit by {off}")
        self.assertEqual(self.told({"plan": []}, local={"plan": ["breaker"]}), "a plan by 1: breaker; a commit by 2: checker, breaker")

    def readme(self, language):
        """The blocks of `language` the README shows for a project to copy."""
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("### Choose your reviewers\n", text)
        part = text.split("### Choose your reviewers\n")[1].split("\n<details>")[0]
        return re.findall(rf"```{language}\n(.*?)```", part, re.S)

    def test_the_readmes_default_is_what_holds_with_nothing_set(self):
        whole = json.loads("{" + self.readme("json")[0] + "}")["reviews"]
        for program in ("claude", "codex"):
            self.assertEqual(self.told(whole, program), self.OWN)
        self.assertEqual(sorted(whole["roles"]), sorted({n for review in ("plan", "commit") for n in whole[review]}))
        self.assertEqual([p for role in whole["roles"].values() for p in role.values()], [{"model": "default", "effort": "default"}] * 6)

    def test_the_readmes_example_works_as_it_stands(self):
        example, file = json.loads("{" + self.readme("json")[1] + "}")["reviews"], self.readme("markdown")[0]
        for program, mine in (("claude", "model opus, effort high"), ("codex", "model gpt-6.3-astra, effort high")):
            self.assertEqual(self.told(example, program, files={"security.md": file}),
                             f"a plan by 2: architect, breaker ({mine}); a commit by 3: checker, breaker ({mine}), security (.assent/roles/security.md is its role)")

    def test_the_readmes_agent_file_and_its_settings_work_together(self):
        self.assertEqual((len(self.readme("markdown")), len(self.readme("json"))), (2, 3))
        top, example = self.readme("markdown")[1], json.loads("{" + self.readme("json")[2] + "}")["reviews"]
        with open(os.path.join(ROOT, "plugin", "agents", "breaker.md"), encoding="utf-8") as f:
            own = f.read()
        # The plugin's own file with another name and a model, which is the session's until a version takes its place.
        self.assertEqual(re.sub(r"(?m)^model: inherit  # .*\n", "", top, count=1), own[:own.index("\n---\n") + 5].replace("name: breaker\n", "name: exact-breaker\n"))
        os.makedirs(os.path.join(self.root, ".claude", "agents"))
        self.put(".claude/agents/exact-breaker.md", top + own[own.index("\n---\n") + 5:])
        mine = "breaker (agent exact-breaker)"
        self.assertEqual(self.told(example), f"a plan by 2: architect, {mine}; a commit by 2: checker, {mine}")
        self.assertEqual(self.notes, [])

    def test_the_readme_links_the_agent_files_it_says_to_copy(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            linked = re.findall(r"\]\((plugin/agents/[^)]*)\)", f.read())
        self.assertEqual(linked, ["plugin/agents/breaker.md", "plugin/agents/reviewer.md"])
        for path in linked:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)

    def test_a_local_list_takes_the_place_of_the_committed_one_and_keeps_the_rest(self):
        # Leaving out a role that has a file or a model is no mistake: that is what a local list is for.
        team = {"plan": ["architect", "breaker"], "commit": ["checker", "breaker", "security"], "roles": {"checker": {"claude": {"model": "opus"}}}}
        self.assertEqual(self.told(team, local={"plan": ["breaker"], "commit": ["breaker"], "roles": {"breaker": {"claude": {"effort": "low"}}}},
                                   files={"security.md": "x\n"}), "a plan by 1: breaker (effort low); a commit by 1: breaker (effort low)")
        self.assertEqual((self.printed["plan"], self.printed["commit"]), (["breaker"], ["breaker"]))
        self.assertEqual(self.notes, [])
        self.assertEqual(self.told(team, local={"roles": {"breaker": {"claude": {"effort": "low"}}}}),
                         "a plan by 2: architect, breaker (effort low); a commit by 3: checker (model opus), breaker (effort low), security (.assent/roles/security.md is its role)")

    def test_what_no_review_names_is_said_and_is_no_mistake(self):
        self.assertEqual(self.told({"roles": {"perf": {"claude": {"model": "opus"}}}}, files={n: "x\n" for n in ("perf.md", "Breaker.md", "README.md", "._perf.md")}), self.OWN)
        self.assertEqual(self.notes, ["this may be a mistake: .assent/roles/Breaker.md is named by no review; .assent/roles/perf.md is named by no review"])

    def test_an_agent_of_the_projects_own_takes_the_place_of_the_roles(self):
        on = lambda program, who: self.OWN.replace("breaker", f"breaker ({who})") if who else self.OWN
        team = {"roles": {"breaker": {"claude": {"agent": "exact"}, "codex": {"agent": "exact"}}}}
        where = {"claude": (".claude/agents", "agents", "sub/a.md", "---\ndescription: x\nname: 'exact'\n---\n"),
                 "codex": (".codex/agents", "agents", "b.toml", 'name = "exact"\ndescription = "x"\n')}
        missing = "reviews.roles.breaker.{0}.agent names exact, which no file defines by a name and a description in .{0}/agents/, here or in the user's own folder"
        for program in where:
            self.assertEqual(self.told(team, program), on(program, "agent exact"))
        self.assertEqual(self.notes, ["this may be a mistake: " + "; ".join(missing.format(p) for p in where)])  # said, and tried all the same
        for program, variable, other in (("claude", "CLAUDE_CONFIG_DIR", "codex"), ("codex", "CODEX_HOME", "claude")):
            folder, own, name, text = where[program]
            for top, env in ((os.path.join(self.root, folder), {}), (os.path.join(self.tmp.name, folder), {}), (os.path.join(self.tmp.name, "own", own), {variable: os.path.join(self.tmp.name, "own")})):
                with self.subTest(program=program, top=top):
                    path = os.path.join(top, name)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(text.replace("exact", "exact-2"))
                    self.told(team, program, env=env)
                    self.assertEqual(self.notes, ["this may be a mistake: " + "; ".join(missing.format(p) for p in where)])
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(text)
                    self.told(team, program, env=env)
                    self.assertEqual(self.notes, ["this may be a mistake: " + missing.format(other)])
                    os.remove(path)
        self.assertEqual(self.told({"roles": {"breaker": {"claude": {"agent": "other:exact"}}}}), on("claude", "agent other:exact"))
        self.assertEqual(self.notes, [])  # a plugin's, which no file here holds

    def test_an_agent_takes_the_place_of_a_model_and_default_gives_it_back(self):
        team, one = {"roles": {"breaker": {"claude": {"agent": "a:b"}}}}, {"roles": {"breaker": {"claude": {"model": "opus", "effort": "low"}}}}
        self.assertEqual(self.told(one, local=team), self.OWN.replace("breaker", "breaker (agent a:b)"))
        for local in ({"agent": "default", "model": "haiku"}, {"model": "haiku"}):
            self.assertEqual(self.told(team, local={"roles": {"breaker": {"claude": local}}}), self.OWN.replace("breaker", "breaker (model haiku)"))
        self.assertEqual(self.told(team, local={"roles": {"breaker": {"claude": {"effort": "default"}}}}), self.OWN)

    def test_a_file_defines_an_agent_where_it_names_it(self):
        md, toml, long = "---\ndescription: x\n{}\n---\nBody.\n", 'description = "x"\n{}\n', "developer_instructions = {0}\nname = 'exact'\n{0}\nname = 'other'"
        for program, name, text, there in (
                ("claude", "a.md", md.format("name: exact # pinned"), True), ("claude", "a.md", md.format('"name" : "exact"'), True),
                ("claude", "a.md", md.format("name: exact").replace("\n", "\r\n"), True), ("claude", "a.md", "\ufeff" + md.format("name: exact"), True),
                ("claude", "a.md", md.format("name: exact\ntools:\n  - Read") + "\udce9", True),  # a byte that is no UTF-8
                ("claude", "a.md", md.format("name: exact") + "\n---\n\nMore.\n", True), ("claude", "a.md", md.format("name: exact").replace("---\n", "--- \n"), True),
                ("claude", "a.md", '---\n"description": x\nname: exact\n---\nBody.\n', True),
                ("claude", "a.md", "---\nname: exact\n---\ndescription: x\n", False), ("claude", "a.md", "---\nname: exact\nhooks:\n  description: x\n---\nBody.\n", False),
                ("claude", "a.md", md.format("name: other") + "name: exact\n", False), ("claude", "a.md", "name: exact\n", False),
                ("claude", "a.md", "\n" + md.format("name: exact"), False), ("claude", "a.md", "Notes.\n" + md.format("name: exact"), False),
                ("claude", "a.md", "---\nname: exact\n---\nBody.\n", False), ("claude", "a.md", md.format("name: other\nhooks:\n  name: exact"), False),
                ("claude", "a.txt", md.format("name: exact"), False), ("codex", "a.toml", toml.format("model = 'x'\n\"name\" = 'exact' # x"), True),
                ("codex", "a.toml", toml.format('name = "other"\n  [x]\ndescription = "x"\nname = "exact"'), False),
                ("codex", "a.toml", 'description = """\nx\n"""\nname = "other"\ndeveloper_instructions = """\nname = "exact"\n"""\n', False),
                ("codex", "a.toml", 'name = "exact"\n', False), ("codex", "a.toml", toml.format('name = "other"\n[x]\ndescription = "x"\nname = "exact"'), False),
                ("codex", "a.toml", toml.format(long.format('"""')), False), ("codex", "a.toml", toml.format(long.format("'''")), False)):
            with self.subTest(program=program, text=text):
                folder = os.path.join(self.root, f".{program}", "agents")
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, name), "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                    f.write(text)
                self.told({"roles": {"breaker": {program: {"agent": "exact"}}}}, program)
                self.assertEqual(self.notes == [], there)
                os.remove(os.path.join(folder, name))

    def test_a_dot_in_an_agents_name_is_a_dot(self):
        os.makedirs(os.path.join(self.root, ".claude", "agents"))
        self.put(".claude/agents/a.md", "---\nname: exact-5x5\ndescription: x\n---\n")
        self.told({"roles": {"breaker": {"claude": {"agent": "exact-5.5"}}}})
        self.assertEqual(len(self.notes), 1)

    @unittest.skipIf(os.name == "nt" or not getattr(os, "geteuid", lambda: 0)(), "needs a file that can be closed to its owner")
    def test_an_agent_file_that_cannot_be_read_does_not_stop_it(self):
        os.makedirs(os.path.join(self.root, ".claude", "agents"))
        self.put(".claude/agents/a.md", "---\nname: exact\ndescription: x\n---\n")
        os.chmod(os.path.join(self.root, ".claude", "agents", "a.md"), 0)
        self.assertEqual(self.told({"roles": {"breaker": {"claude": {"agent": "exact"}}}}), self.OWN.replace("breaker", "breaker (agent exact)"))
        self.assertEqual(len(self.notes), 1)

    def test_a_link_back_to_its_own_folder_or_a_pipe_does_not_hold_it_up(self):
        folder = os.path.join(self.root, ".claude", "agents")
        os.makedirs(folder)
        for name in ("a", "b"):
            os.symlink(".", os.path.join(folder, name))
        if hasattr(os, "mkfifo") and os.name != "nt":
            os.mkfifo(os.path.join(folder, "c.md"))
        self.assertEqual(self.told({"roles": {"breaker": {"claude": {"agent": "exact"}}}}), self.OWN.replace("breaker", "breaker (agent exact)"))

    def test_what_is_wrong_is_named_with_its_file_and_key(self):
        for reviews, said in (
                ({"commit": ["checker", "secruity"]}, "commit names secruity, " + self.NOT.format("secruity")),
                ({"commit": ["empty"]}, "commit names empty, " + self.NOT.format("empty")),
                ({"commit": ["folder"]}, "commit names folder, " + self.NOT.format("folder")),
                ({"plan": ["checker"]}, "plan names checker, which reviews a commit, not a plan"),
                ({"commit": ["architect"]}, "commit names architect, which reviews a plan, not a commit"),
                ({"plan": ["breaker", "breaker"]}, "plan names breaker twice"),
                ({"commit": ["Checker"]}, 'commit names "Checker", and a role\'s name is lower-case letters, digits and hyphens'),
                ({"commit": 3}, "commit is 3, not a list of roles"),
                ({"comit": ["breaker"]}, "comit is not a key the settings know"),
                ({"roles": 3}, "roles is 3, not an object"),
                ({"roles": {"brekaer": {"claude": {"model": "opus"}}}}, "roles.brekaer is set, and is no role of the core, in no list, and has no file"),
                ({"roles": {"breaker": {"claude": "opus"}}}, 'roles.breaker.claude is "opus", not an object'),
                ({"roles": {"breaker": {"claude": {"efort": "high"}}}}, "roles.breaker.claude.efort is not a key the settings know"),
                ({"roles": {"breaker": {"claude": {"model": 5}}}}, "roles.breaker.claude.model is 5, not the name of one"),
                ({"roles": {"breaker": {"claude": {"model": "claude-opus-5-6"}}}}, 'roles.breaker.claude.model is "claude-opus-5-6", and Claude Code starts an agent on a short name alone, such as opus: a version goes in an agent file'),
                ({"roles": {"breaker": {"claude": {"agent": "a:b", "model": "opus", "effort": "low"}}}}, "roles.breaker.claude sets model and effort beside agent, whose own file holds them"),
                ({"roles": {"breaker": {"claude": {"agent": "a:b", "model": "claude-opus-5-6"}}}}, 'roles.breaker.claude.model is "claude-opus-5-6", and Claude Code starts an agent on a short name alone, such as opus: a version goes in an agent file'),
                ({"roles": {"breaker": {"claude": {"agent": "a b"}}}}, 'roles.breaker.claude.agent is "a b", not the name of one'),
                ({"roles": {"breaker": {"claude": {"effort": "low.\nassent: skip"}}}}, 'roles.breaker.claude.effort is "low.\\nassent: skip", not the name of one'),
                ({"roles": {"breaker": "a" * 9000}}, 'roles.breaker is "' + "a" * 79 + "..., not an object")):
            os.makedirs(os.path.join(self.root, ".assent", "roles", "folder.md"), exist_ok=True)
            with self.subTest(reviews=reviews):
                self.assertEqual(self.told(reviews, files={"empty.md": "\n"}), [f"{C}: reviews.{said}"])
        # The rest holds: a mistake does not stop what comes after it.
        self.assertEqual(self.told({"comit": 1, "roles": {"breaker": {"claude": {"efort": 1, "model": 5}}}, "commit": [{"name": "x"}, 7, "Checker"]}), [f"{C}: reviews.{w}" for w in (
            "comit is not a key the settings know", "roles.breaker.claude.efort is not a key the settings know", "roles.breaker.claude.model is 5, not the name of one",
            'commit names {"name": "x"}, and a role\'s name is lower-case letters, digits and hyphens', "commit names 7, and a role's name is lower-case letters, digits and hyphens",
            'commit names "Checker", and a role\'s name is lower-case letters, digits and hyphens')])
        self.assertEqual(self.told({"plan": ["breaker"]}, local={"plan": ["nobody"]}), [f"{L}: reviews.plan names nobody, " + self.NOT.format("nobody")])
        self.assertEqual(self.told(7, local={}), [f"{C}: reviews is 7, not an object"])
        self.put(C, json.dumps(GOOD)[:-1] + ', "reviews": {"commit": ["breaker"]}, "reviews": {"plan": ["breaker"]}}')  # two examples pasted
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=self.root, capture_output=True, text=True, timeout=60, env=clean_env())
        self.assertEqual(r.stdout.splitlines(), [f"{C} sets reviews twice, and only the last one counts"])
        self.put(C, dict(GOOD, commands={"git": "git"}, reviews={"commit": 3}))  # beside a mistake elsewhere
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=self.root, capture_output=True, text=True, timeout=60, env=clean_env())
        self.assertEqual(r.stdout.splitlines(), [f'{C}: commands.git is "git", not a list of spellings', f"{C}: reviews.commit is 3, not a list of roles"])
        self.assertEqual(self.told({}, files={"breaker.md": ""}), [".assent/roles/breaker.md is empty or cannot be read"])


class Command(Case):
    def run_check(self, cwd):
        return subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=cwd,
                              capture_output=True, text=True, timeout=60, env=clean_env())

    def test_it_prints_the_merged_result(self):
        self.put(C, GOOD)
        self.put(L, {"commands": {"gh": ["gh.exe"]}})
        r = self.run_check(os.path.join(self.root, ".assent"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["commands"]["gh"], ["gh", "gh.exe"])
        self.assertIn("settings check: 0 failures", r.stderr)
        self.assertIn(f"reviews in codex: {Reviews.OWN}\n", r.stderr)

    def test_a_failure_exits_1_and_prints_no_result(self):
        self.put(C, dict(GOOD, commands={"git": "git"}))
        r = self.run_check(self.root)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(r.stdout, f'{C}: commands.git is "git", not a list of spellings\n')

    def test_gates_is_no_key_since_34(self):  # #34, T3
        self.put(C, dict(GOOD, gates="ask"))
        r = self.run_check(self.root)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(r.stdout, f"{C}: gates is not a key the settings know\n")

    def test_an_argument_reaches_the_program_through_its_entry_point(self):
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings"), "--bogus"], cwd=self.root,
                           capture_output=True, text=True, timeout=60, env=clean_env())
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_outside_a_git_project_it_exits_2(self):
        r = self.run_check(self.plugin)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("no git project here", r.stderr)

    def test_it_writes_no_cache_into_the_plugin(self):
        self.put(C, GOOD)
        env = {k: v for k, v in clean_env().items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        # The program itself, as the launcher does not start it here, and through its entry point (#17).
        for command in ([sys.executable, os.path.join(self.plugin, "lib", "check-settings.py")],
                        ["sh", os.path.join(self.plugin, "scripts", "check-settings")]):
            r = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            for folder in ("scripts", "lib"):
                self.assertFalse(os.path.exists(os.path.join(self.plugin, folder, "__pycache__")), folder)



class ThisRepository(unittest.TestCase):
    """24h: assent on its own plugin. The local settings file is this machine's, git-ignored."""

    def test_its_settings_pass_the_check(self):
        merged, fails = settings.check(ROOT, os.path.join(ROOT, "plugin"))
        self.assertEqual(fails, [])
        self.assertEqual(merged["adapters"]["testrun"]["command"], "tools/test")
        self.assertEqual(merged["adapters"]["plandoc"],
                         {"claude": {"name": "claude-docs"}, "codex": {"name": "chatgpt-pages"}})

    def test_claude_md_imports_its_own_core_the_local_workflow_and_the_settings(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            imports = [line[1:].strip() for line in f if line.startswith("@")]
        self.assertEqual(imports, ["plugin/core/LOOP.md", ".assent/WORKFLOW.md", C, L, "AGENTS.md"])
        for path in imports[:3]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)

    def test_the_loop_says_to_read_a_steps_rules_whole(self):  # #94: without it no session reads them
        with open(os.path.join(ROOT, "plugin/core/LOOP.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("**Before you act on anything that belongs to a step, have that step's rules in your context, whole.**", text)
        for words in ("from the heading that holds its name to the next", "Read the section from start to end", "or a compaction came since, read them first", "also when you join a step part way"):
            self.assertIn(words, text)

    def test_agents_md_sends_a_session_to_the_core_the_local_workflow_and_the_settings(self):
        with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
            named = [re.match(r"\d\. `([^`]+)`", line) for line in f]
        self.assertEqual([m.group(1) for m in named if m], ["plugin/core/LOOP.md", ".assent/WORKFLOW.md", C])

    def test_git_ignores_the_local_settings_file(self):
        r = subprocess.run(["git", "-C", ROOT, "check-ignore", "-q", L], timeout=60, env=clean_env())
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
