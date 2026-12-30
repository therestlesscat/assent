"""plugin/lib/add-reviewers.py (#122, #123): the default reviewers for a project that lacks them, and nothing else changed."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PLUGIN = os.path.join(ROOT, "plugin")
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
import reviewers  # noqa: E402

OWN = {"model": "default", "effort": "default"}
DEFAULT = dict(reviewers.DEFAULT, roles={role: {"claude": OWN, "codex": OWN} for role in reviewers.ROLES})
S = ".assent/settings.json"
ROLES = [f".assent/roles/{role}.md" for role in reviewers.ROLES]


class Add(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "a project")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", self.root], check=True, timeout=60, env=self.env)
        self.put(".assent/WORKFLOW.md", b"# Local workflow\n")

    def put(self, path, data):
        os.makedirs(os.path.dirname(os.path.join(self.root, path)), exist_ok=True)
        with open(os.path.join(self.root, path), "wb") as f:
            f.write(data)

    def get(self, path):
        with open(os.path.join(self.root, path), "rb") as f:
            return f.read()

    def add(self, cwd="."):
        r = subprocess.run([sys.executable, os.path.join(PLUGIN, "lib", "add-reviewers.py")], cwd=os.path.join(self.root, cwd),
                           capture_output=True, text=True, timeout=60, env=self.env)
        self.assertEqual(r.stderr, "")
        return r.returncode, [l[len("add-reviewers: "):-1] for l in r.stdout.splitlines()]

    def test_a_project_with_none_gets_the_default_and_the_rest_stays(self):
        body = '{\n   "adapters": {"a": "\u00e9}"},\n\t"commands": {}\n}'
        for text in (body, body + "\n", body.replace("\n", "\r\n") + "\r\n", "\ufeff" + body, "{}", "{ }\n\n"):
            with self.subTest(text=text):
                self.put(S, text.encode("utf-8"))
                self.assertEqual((self.add()[0], self.add()[1][0]), (0, S + " has reviews already: left as it is"))
                new = self.get(S).decode("utf-8")
                value, was = json.loads(new.lstrip("\ufeff")), json.loads(text.lstrip("\ufeff"))
                self.assertEqual(value, dict(was, reviews=DEFAULT))
                at = text.rindex("}")
                self.assertTrue(new.startswith(text[:at].rstrip()) and new.endswith(text[at:]), new)
                self.assertEqual(new.count("\n"), new.count("\r\n") if "\r\n" in text else new.count("\n"))

    def test_the_block_is_laid_out_as_the_readme_shows_it(self):
        self.put(S, b"{}")
        self.add()
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            shown = re.search(r'```json\n("reviews": \{.*?)\n```', f.read(), re.S)[1]
        self.assertEqual(self.get(S).decode("utf-8"), "{\n" + "\n".join("  " + l for l in shown.split("\n")) + "\n}")

    def test_what_is_there_is_never_changed(self):
        for reviews in ('{"commit": ["breaker"]}', "{}", "null", "[]"):
            with self.subTest(reviews=reviews):
                body = f'{{"reviews": {reviews}}}'.encode("utf-8")
                self.put(S, body)
                self.put(".assent/roles/breaker.md", b"Mine.\r\n")
                code, said = self.add()
                self.assertEqual((code, said[0], self.get(S), self.get(".assent/roles/breaker.md")), (0, S + " has reviews already: left as it is", body, b"Mine.\r\n"))
                # Until #123 such a file was added to the built-in words, so its owner is told that it now stands alone.
                self.assertIn(".assent/roles/breaker.md is there already: left as it is. It is all that the breaker is told to do, and no longer added to the built-in words", said)

    def test_each_built_in_role_gets_its_instructions(self):
        self.put(S, b"{}")
        os.makedirs(os.path.join(self.root, "sub"))
        code, said = self.add("sub")  # a session can start in a subfolder
        self.assertEqual((code, said[1:]), (0, [p + ": added, the built-in instructions" for p in ROLES]))
        for path in ROLES:
            with open(os.path.join(PLUGIN, "roles", os.path.basename(path)), "rb") as f:
                self.assertEqual(self.get(path), f.read())

    def test_a_role_on_an_agent_of_the_projects_own_gets_no_file(self):
        # Its agent's file holds the instructions, and a built-in one beside it would overrule them.
        for path in (S, ".assent/settings.local.json"):
            with self.subTest(path=path):
                self.put(S, b'{"reviews": {}}')
                self.put(path, b'{"reviews": {"roles": {"breaker": {"claude": {"agent": "my-breaker"}}, "checker": {"claude": {"agent": "default"}}}}}')
                code, said = self.add()
                self.assertEqual((code, said[3]), (0, ".assent/roles/breaker.md: not added, as the breaker runs on an agent of the project's own, whose file holds its instructions"))
                self.assertEqual(sorted(os.listdir(os.path.join(self.root, ".assent", "roles"))), ["architect.md", "checker.md"])

    def test_with_a_settings_file_it_cannot_add_to_it_adds_nothing_at_all(self):
        # The screen names nothing there either: the owner's typing the command is no yes to it.
        nothing = "Nothing was added, there or in .assent/roles/"
        self.assertEqual(self.add(), (1, [f"{S} is missing. {nothing}"]))
        self.assertFalse(os.path.exists(os.path.join(self.root, S)))
        for body in (b'{"adapters": {,}}', b"[]", b"", b'{"a": "\xff"}'):
            with self.subTest(body=body):
                self.put(S, body)
                self.assertEqual((self.add(), self.get(S)), ((1, [f"{S} is no valid JSON, which is the owner's to put right. {nothing}"]), body))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".assent", "roles")))

    @unittest.skipIf(os.name == "nt", "needs links")
    def test_nothing_is_written_through_a_link(self):
        # git shows no change behind one, so the owner's review would not either.
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "s.json"), "wb") as f:
            f.write(b"{}")
        os.symlink(os.path.join(outside, "s.json"), os.path.join(self.root, S))
        code, said = self.add()
        self.assertEqual((code, len(said), os.listdir(outside)), (1, 1, ["s.json"]))
        os.remove(os.path.join(self.root, S))
        self.put(S, b"{}")
        os.symlink(outside, os.path.join(self.root, ".assent", "roles"))
        self.assertEqual((self.add()[0], os.listdir(outside)), (1, ["s.json"]))

    @unittest.skipIf(os.name == "nt", "needs a limit on a file's size")
    def test_a_write_that_fails_half_way_leaves_what_was_there(self):
        # As on a full disk: the settings cut in the middle would have been the owner's to put right.
        body = ('{"adapters": "' + "x" * 3000 + '"}\n').encode("utf-8")
        for limit in (3200, 300):  # the settings, then the instructions
            with self.subTest(limit=limit):
                self.put(S, body if limit > 300 else b'{"reviews": {}}')
                was = self.get(S)
                r = subprocess.run([sys.executable, "-c", "import resource, runpy, signal, sys; signal.signal(signal.SIGXFSZ, signal.SIG_IGN); "
                                    f"resource.setrlimit(resource.RLIMIT_FSIZE, ({limit}, {limit})); sys.argv = ['x']; runpy.run_path({os.path.join(PLUGIN, 'lib', 'add-reviewers.py')!r}, run_name='__main__')"],
                                   cwd=self.root, capture_output=True, text=True, timeout=60, env=self.env)
                self.assertEqual((r.returncode, self.get(S)), (1, was), r.stderr)
                self.assertIn("could not be written (OSError: File too large), so it was left as it was", r.stdout)
                self.assertEqual([f for f in os.listdir(os.path.join(self.root, ".assent")) if f.endswith(".tmp")], [])
                for path in ROLES:
                    if os.path.exists(os.path.join(self.root, path)):
                        self.assertGreater(len(self.get(path)), 800, path)
                        os.remove(os.path.join(self.root, path))

    @unittest.skipIf(os.name == "nt", "needs a mode")
    def test_the_settings_files_mode_stays(self):
        self.put(S, b"{}")
        os.chmod(os.path.join(self.root, S), 0o640)
        was = os.stat(os.path.join(self.root, S)).st_ino
        self.add()
        self.assertNotEqual(os.stat(os.path.join(self.root, S)).st_ino, was)  # moved over whole, never written in place
        self.assertEqual(os.stat(os.path.join(self.root, S)).st_mode & 0o777, 0o640)

    def test_one_that_cannot_be_added_does_not_stop_the_rest(self):
        self.put(S, b"{}")
        os.makedirs(os.path.join(self.root, ".assent", "roles"))
        with open(os.path.join(PLUGIN, "lib", "add-reviewers.py"), encoding="utf-8") as f:
            code = f.read()
        broken = code.replace('with open(path, "xb"):', 'if name == "architect":\n        raise PermissionError(13, "Permission denied")\n    with open(path, "xb"):')
        self.assertNotEqual(code, broken)
        r = subprocess.run([sys.executable, "-c", f"import sys; sys.argv = ['x']; __file__ = {os.path.join(PLUGIN, 'lib', 'add-reviewers.py')!r}; exec(compile({broken!r}, __file__, 'exec'))"],
                           cwd=self.root, capture_output=True, text=True, timeout=60, env=self.env)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn(".assent/roles/architect.md could not be written (PermissionError: Permission denied), so it was left as it was.", r.stdout)
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, ".assent", "roles"))), ["breaker.md", "checker.md"])

    def test_a_folder_that_is_not_set_up_is_left_alone(self):
        os.remove(os.path.join(self.root, ".assent", "WORKFLOW.md"))
        r = subprocess.run([sys.executable, os.path.join(PLUGIN, "lib", "add-reviewers.py")], cwd=self.root, capture_output=True, text=True, timeout=60, env=self.env)
        self.assertEqual((r.returncode, r.stdout, os.listdir(os.path.join(self.root, ".assent"))), (2, "", []))
        self.assertIn("assent is not set up", r.stderr)


if __name__ == "__main__":
    unittest.main()
