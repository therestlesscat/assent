"""24e: the loading hook, given a project (#24, part 6); #26: the copy's replacement (part 1) and the
note (part 2), which says nothing of guards since #34; #17: the hook in Python, lib/load.py, started by the
launcher.

Each case runs on both systems: through run.sh under this machine's Python, and through run.ps1 under
the Windows Python it finds where `powershell.exe` and `wslpath` are (WSL on Windows), its projects in
the Windows temporary folder so Windows' git reads them. Both must hand the same text."""

import functools
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
HOOKS = os.path.join(ROOT, "plugin", "hooks")
LIB = os.path.join(ROOT, "plugin", "lib")
COPY, LOCAL = ".assent/core/WORKFLOW.md", ".assent/WORKFLOW.md"
LOOP = ".assent/core/LOOP.md"
SET, LOCALSET = ".assent/settings.json", ".assent/settings.local.json"
ADAPTERS = ".assent/core/adapters/"
SETUP = "run assent's setup ($assent:setup)"
HEAD = "assent: this project's workflow, handed whole at the session's start. Each file follows its own heading line.\n"
LOOP_HEAD = ("assent: this project's workflow, handed at the session's start in place of the files AGENTS.md lists. "
             "Each file below is whole and follows its own heading line. The rules of each step are not below: LOOP.md says when "
             "to read them.\n")
SETTINGS = {"adapters": {"testrun": {"name": "command", "command": "make test", "timeout": 60},
                         "plandoc": {"claude": {"name": "claude-docs"}, "codex": {"name": "chatgpt-pages"}}}}
with open(os.path.join(ROOT, "plugin", "core", "WORKFLOW.md"), encoding="utf-8") as _f:
    CORE_LINE = _f.readline()  # the plugin's own version line, so the copy is never replaced here (#26)
FILES = {
    COPY: CORE_LINE + "\n# The loop\n\n- <a id=\"rule.keys\"></a>**rule.keys:** Keys.\n",
    ADAPTERS + "testrun-command.md": "Run the test command.\n",
    ADAPTERS + "plandoc-chatgpt-pages.md": "Write the plan in a page.\n",
    ADAPTERS + "plandoc-claude-docs.md": "Write the plan in a doc.\n",
    # Its `Core:` line names the plugin's core, so the update check (#5) has nothing to say here.
    LOCAL: f"# Local workflow\n\nCore: {CORE_LINE.split()[3]}, the copy beside this file.\n\nThe code word is HERON-4.\n",
    SET: json.dumps(SETTINGS, indent=2) + "\n",
    LOCALSET: '{"commands": {"git": ["git", "git.exe"]}}\n',
}
def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PLUGIN_", "CLAUDE"))}


def context(stdout):
    """What the session is given: the JSON answer's additionalContext, "" where it holds none (#69)."""
    return json.loads(stdout).get("hookSpecificOutput", {}).get("additionalContext", "") if stdout else ""


def text(*paths, notes=(), files=FILES):
    """The text the hook hands: its heading, each note, then each file under its heading line."""
    out = HEAD + "".join(f"\nassent: {n}\n" for n in notes)
    return out + "".join(f"\n===== {p} =====\n\n{files[p]}" for p in paths)


@functools.lru_cache(None)
def windows_temp():
    if not (shutil.which("powershell.exe") and shutil.which("wslpath")):
        return None
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[System.IO.Path]::GetTempPath()"],
                       capture_output=True, text=True, timeout=60, check=True)
    if not r.stdout.strip():  # wslpath would make it the current folder, this repository
        raise OSError("powershell.exe did not say where the temporary folder is")
    return subprocess.run(["wslpath", "-u", r.stdout.strip()], capture_output=True, text=True,
                          timeout=60).stdout.strip() or None


class Bash(unittest.TestCase):
    """Each case, on the bash side."""

    windows = False

    def text(self, *paths, notes=(), files=FILES):
        """The text the hook hands here, the same on both systems."""
        return text(*paths, notes=notes, files=files)

    def cc_note(self):
        """The note Claude Code is given in these cases' project: none, as it has nothing to say (#34)."""
        return []

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=self.temp_dir())
        self.root = os.path.join(os.path.realpath(self.tmp.name), "project")
        os.makedirs(os.path.join(self.root, "sub"))
        subprocess.run(["git", "init", "-q", self.root], check=True, timeout=60, env=clean_env())
        for path, body in FILES.items():
            self.put(path, body)

    def tearDown(self):
        self.tmp.cleanup()

    def temp_dir(self):
        return None

    def put(self, path, body, raw=False):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(body if raw else body.encode("utf-8"))

    def drop(self, path):
        os.remove(os.path.join(self.root, path))

    def stdin(self, cwd):
        return json.dumps({"session_id": "s", "hook_event_name": "SessionStart", "source": "startup", "cwd": cwd})

    check = 'run sh "/plugin/scripts/check-settings" in the project'  # the settings check as Codex runs it (#17)

    def run_hook(self, cwd=None, plugin_root="/plugin", claude_plugin_root=None, here=ROOT, stdin=None):
        """The hook run as Codex runs it: PLUGIN_ROOT and CLAUDE_PLUGIN_ROOT both set to the plugin's folder."""
        env = clean_env()
        if plugin_root:
            env["PLUGIN_ROOT"] = plugin_root
        if plugin_root or claude_plugin_root:
            env["CLAUDE_PLUGIN_ROOT"] = claude_plugin_root or plugin_root
        return subprocess.run(["sh", os.path.join(HOOKS, "run.sh"), "load"],
                              input=self.stdin(cwd or self.root) if stdin is None else stdin,
                              capture_output=True, text=True, timeout=60, env=env, cwd=here)

    def handed(self, **kwargs):
        r = self.run_hook(**kwargs)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout:
            return None
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        return out["additionalContext"]

    def test_a_project_is_handed_whole_in_order_from_a_subfolder(self):
        self.assertEqual(self.handed(cwd=os.path.join(self.root, "sub")),
                         self.text(COPY, ADAPTERS + "testrun-command.md",
                              ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def test_the_loop_is_handed_in_place_of_the_core(self):  # #94; without LOOP.md the core is handed, as above
        self.put(LOOP, CORE_LINE + "\n# The loop, in short\n")
        whole = self.text(LOOP, ADAPTERS + "testrun-command.md", ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET,
                          files=dict(FILES, **{LOOP: CORE_LINE + "\n# The loop, in short\n"}))
        self.assertEqual(self.handed(), whole.replace(HEAD, LOOP_HEAD))

    def test_a_missing_copy_is_named_and_the_rest_handed(self):
        self.drop(COPY)
        self.assertEqual(self.handed(), self.text(
            ADAPTERS + "testrun-command.md", ADAPTERS + "plandoc-chatgpt-pages.md",
            LOCAL, SET, LOCALSET, notes=[f"{COPY}, the copy of the core, is missing: {SETUP}."]))

    def test_settings_that_are_not_json_are_named_and_the_core_still_handed(self):
        self.put(LOCALSET, '{"adapters": ')
        self.assertEqual(self.handed(), self.text(
            COPY, LOCAL, notes=[f"{LOCALSET} is not a JSON object, so the settings were not read: {self.check}."]))

    def test_a_broken_committed_file_beside_a_good_local_one_hands_neither(self):
        self.put(SET, '{"adapters": ')
        self.assertEqual(self.handed(), self.text(
            COPY, LOCAL, notes=[f"{SET} is not a JSON object, so the settings were not read: {self.check}."]))

    def test_a_missing_adapter_and_local_workflow_are_named(self):
        self.drop(ADAPTERS + "testrun-command.md")
        self.drop(LOCAL)
        self.assertEqual(self.handed(), self.text(
            COPY, ADAPTERS + "plandoc-chatgpt-pages.md", SET, LOCALSET, notes=[
                f"{ADAPTERS}testrun-command.md, the testrun adapter the settings choose, is missing: {SETUP}.",
                f"{LOCAL}, the local workflow, is missing: {SETUP}."]))

    def test_the_local_settings_choose_over_the_committed_ones(self):
        self.put(LOCALSET, '{"adapters": {"plandoc": {"codex": {"name": "claude-docs"}}}}\n')
        files = dict(FILES, **{LOCALSET: '{"adapters": {"plandoc": {"codex": {"name": "claude-docs"}}}}\n'})
        self.assertEqual(self.handed(), self.text(
            COPY, ADAPTERS + "testrun-command.md", ADAPTERS + "plandoc-claude-docs.md",
            LOCAL, SET, LOCALSET, files=files))

    def test_an_adapter_name_that_is_a_path_is_not_read(self):
        self.put(SET, json.dumps({"adapters": {"testrun": {"name": "../../WORKFLOW"}}}))
        files = dict(FILES, **{SET: json.dumps({"adapters": {"testrun": {"name": "../../WORKFLOW"}}})})
        self.assertEqual(self.handed(), self.text(COPY, LOCAL, SET, LOCALSET, files=files))

    def test_no_settings_files_hand_no_adapter(self):
        self.drop(SET)
        self.drop(LOCALSET)
        self.assertEqual(self.handed(), self.text(COPY, LOCAL))

    def test_a_byte_order_mark_is_not_handed(self):
        self.put(LOCAL, b"\xef\xbb\xbf" + FILES[LOCAL].encode(), raw=True)
        self.put(SET, b"\xef\xbb\xbf" + FILES[SET].encode(), raw=True)
        self.assertEqual(self.handed(), self.text(
            COPY, ADAPTERS + "testrun-command.md",
            ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def test_text_that_is_not_ascii_is_handed_as_it_is(self):
        files = dict(FILES, **{LOCAL: FILES[LOCAL].replace("HERON-4", "HÉRON-4 — été")})
        self.put(LOCAL, files[LOCAL])
        self.assertEqual(self.handed(), self.text(
            COPY, ADAPTERS + "testrun-command.md",
            ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET, files=files))

    def test_without_plugin_root_it_hands_only_the_note_as_in_claude_code(self):
        r = self.run_hook(plugin_root=None, claude_plugin_root="/plugin")
        self.assertEqual((r.returncode, context(r.stdout).splitlines()), (0, self.cc_note()), r.stderr)

    def test_a_plugin_root_that_is_not_this_plugins_hands_only_the_note(self):
        r = self.run_hook(plugin_root="/elsewhere", claude_plugin_root="/plugin")
        self.assertEqual((r.returncode, context(r.stdout).splitlines()), (0, self.cc_note()), r.stderr)

    def same_folder_two_ways(self):
        sub = os.path.join(self.root, "sub")
        return sub, sub + "/."

    def test_the_plugins_folder_spelled_two_ways_still_hands_the_project(self):
        plugin_root, claude_plugin_root = self.same_folder_two_ways()
        self.assertEqual(self.handed(plugin_root=plugin_root, claude_plugin_root=claude_plugin_root), self.text(
            COPY, ADAPTERS + "testrun-command.md", ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def former_project(self):
        """The project as it was set up under the plugin's former name (#102)."""
        os.rename(os.path.join(self.root, ".assent"), os.path.join(self.root, ".reverse-ponytail"))
        return self.files()

    def files(self):
        """{path: what it holds} of the project's files, git's own left out."""
        out = {}
        for d, _, names in os.walk(self.root):
            for name in names if ".git" not in d.split(os.sep) else ():
                with open(os.path.join(d, name), "rb") as f:
                    out[os.path.relpath(os.path.join(d, name), self.root)] = f.read()
        return out

    def test_a_project_of_the_former_name_is_told_to_move_in_both_agents(self):
        before = self.former_project()
        for codex, setup, now in ((True, "$assent:setup", "read whole, in order, the files AGENTS.md lists for this workflow"),
                                  (False, "/assent:setup", "the files CLAUDE.md loads from it hold, as they stand")):
            r = self.run_hook() if codex else self.run_hook(plugin_root=None, claude_plugin_root="/plugin")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(r.stdout, "the project is told nothing")
            self.assertEqual(json.loads(r.stdout)["systemMessage"],
                             "assent: this project was set up while the plugin was named reverse-ponytail, so assent does not "
                             f"run in it yet: run assent's setup ({setup}), which offers to move .reverse-ponytail/ to .assent/.")
            self.assertEqual(context(r.stdout),
                             "assent: this project's workflow is still in .reverse-ponytail/, the folder this plugin used under "
                             "its former name, so assent does not keep its core current. Tell the owner: run assent's setup "
                             f"({setup}), which offers to move it. Until then {now}.\n")
        self.assertEqual(self.files(), before)

    def test_another_programs_folder_of_the_same_name_is_left_alone(self):
        self.former_project()
        self.put(".assent/verify.py", "pass\n")
        self.put(".assent/a-plan/plan.md", "# A plan\n")
        self.assertIn("still in .reverse-ponytail/", self.handed() or "")  # the former project is told all the same
        shutil.rmtree(os.path.join(self.root, ".reverse-ponytail"))
        r = self.run_hook()
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_a_branch_from_before_the_move_is_told_not_to_commit_the_machines_settings(self):
        self.former_project()
        self.put(LOCALSET, "{}\n")  # git leaves it there when a branch from before the move is checked out
        before = self.files()
        for codex in (True, False):
            r = self.run_hook() if codex else self.run_hook(plugin_root=None, claude_plugin_root="/plugin")
            self.assertEqual(json.loads(r.stdout or "{}").get("systemMessage"),
                             "assent: this branch is from before the project moved to .assent/, so assent does not run in it: it "
                             f"gets the move by a merge. Do not commit {LOCALSET} here: it holds this machine's own settings.")
            self.assertIn("do not commit it here. Until the merge " + ("read whole, in order," if codex else "the files CLAUDE.md loads"),
                          context(r.stdout))
        self.assertEqual(self.files(), before)

    def test_a_folder_that_holds_the_core_alone_is_the_plugins(self):
        for path in (LOCAL, SET, LOCALSET):
            self.drop(path)
        self.put(".reverse-ponytail/WORKFLOW.md", "left behind\n")
        self.assertIn(f"{LOCAL}, the local workflow, is missing", self.handed())

    def test_a_moved_project_is_no_former_one(self):
        whole = self.handed()
        self.put(".reverse-ponytail/WORKFLOW.md", "left behind\n")
        self.assertIn(FILES[LOCAL], whole)
        self.assertEqual(self.handed(), whole)

    def test_machine_settings_left_by_a_move_in_another_clone_are_named(self):
        left = ".reverse-ponytail/settings.local.json"
        self.put(left, "{}\n")
        self.assertNotIn(left, self.handed())  # this machine's settings are where they belong: nothing to say
        self.drop(LOCALSET)
        r = self.run_hook(plugin_root=None, claude_plugin_root="/plugin")
        self.assertIn(f"this machine's settings are still in {left} and are not read: move that file to {LOCALSET}. "
                      "A branch from before the move lists it as new: do not commit it there.",
                      json.loads(r.stdout or "{}").get("systemMessage", ""))
        self.assertIn(f"this machine's settings are still in {left}, so they are not read", self.handed())

    def test_settings_that_are_empty_null_or_a_list_are_not_read(self):
        for body in ("", "null", "[]"):
            self.put(LOCALSET, body)
            self.assertEqual(self.handed(), self.text(COPY, LOCAL, notes=[
                f"{LOCALSET} is not a JSON object, so the settings were not read: {self.check}."]), body)

    def test_a_local_entry_that_is_not_an_object_takes_the_adapter_away(self):
        body = '{"adapters": {"plandoc": {"codex": {"name": 5}}, "testrun": "command"}}\n'
        self.put(LOCALSET, body)
        self.assertEqual(self.handed(), self.text(COPY, LOCAL, SET, LOCALSET, files=dict(FILES, **{LOCALSET: body})))

    def test_keys_are_matched_with_their_case(self):
        body = json.dumps({"adapters": {"Plandoc": {"codex": {"name": "chatgpt-pages"}}, "testrun": {"Name": "command"}}})
        self.put(SET, body)
        self.assertEqual(self.handed(), self.text(COPY, LOCAL, SET, LOCALSET, files=dict(FILES, **{SET: body})))

    def test_input_with_no_cwd_reads_the_hooks_own_folder(self):
        r = self.run_hook(here=os.path.join(self.root, "sub"), stdin="{}")
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"], self.text(
            COPY, ADAPTERS + "testrun-command.md",
            ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def test_a_folder_that_is_no_project_is_handed_nothing(self):
        shutil.rmtree(os.path.join(self.root, ".assent"))
        self.assertIsNone(self.handed())

    def test_the_cores_own_repository_hands_its_own_core_and_no_adapter(self):
        core = "<!-- assent core 0.1.0 -->\n\n" + FILES[COPY]
        self.put("plugin/core/WORKFLOW.md", core)
        self.drop(COPY)
        self.assertEqual(self.handed(), self.text("plugin/core/WORKFLOW.md", LOCAL, SET, LOCALSET,
                                                  files=dict(FILES, **{"plugin/core/WORKFLOW.md": core})))

    def test_a_copy_wins_over_the_cores_own_file(self):
        self.put("plugin/core/WORKFLOW.md", "<!-- assent core 0.1.0 -->\n\nIts own.\n")
        self.assertEqual(self.handed(), self.text(
            COPY, ADAPTERS + "testrun-command.md",
            ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def test_a_plugin_core_workflow_with_no_version_line_is_no_core(self):
        self.put("plugin/core/WORKFLOW.md", "# The project's own\n")
        self.drop(COPY)
        got = self.handed() or ""
        self.assertNotIn("The project's own", got)
        self.assertIn(f"{COPY}, the copy of the core, is missing", got)

    def raw_command(self):
        return ["sh", os.path.join(HOOKS, "run.sh"), "load"]

    def test_without_jq_codex_is_handed_its_files(self):
        if type(self) is not Bash:
            self.skipTest("the Linux side's")
        tools = os.path.join(self.tmp.name, "nojq")
        os.makedirs(tools)
        for tool in ("sh", "python3", "git", "readlink"):
            os.symlink(shutil.which(tool), os.path.join(tools, tool))
        env = dict(clean_env(), PLUGIN_ROOT="/plugin", CLAUDE_PLUGIN_ROOT="/plugin", PATH=tools)
        r = subprocess.run([os.path.join(tools, "sh"), os.path.join(HOOKS, "run.sh"), "load"], input=self.stdin(self.root),
                           capture_output=True, text=True, timeout=60, env=env, cwd=ROOT)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"], self.text(
            COPY, ADAPTERS + "testrun-command.md", ADAPTERS + "plandoc-chatgpt-pages.md", LOCAL, SET, LOCALSET))

    def where(self, path):
        return path

    def test_it_writes_lf_line_ends(self):
        env = dict(clean_env(), PLUGIN_ROOT="/plugin", CLAUDE_PLUGIN_ROOT="/plugin", WSLENV="PLUGIN_ROOT:CLAUDE_PLUGIN_ROOT")
        r = subprocess.run(self.raw_command(), input=self.stdin(self.where(self.root)).encode("utf-8"), capture_output=True,
                           timeout=120, env=env, cwd=ROOT)
        self.assertTrue(r.stdout, r.stderr)
        self.assertNotIn(b"\r\n", r.stdout)


@unittest.skipUnless(windows_temp(), "Windows PowerShell is not reachable from here")
class PowerShell(Bash):
    """Each case, on Windows: load.py through run.ps1, under the Windows Python it finds, in Windows PowerShell 5.1."""

    windows = True

    check = 'run powershell -NoProfile -ExecutionPolicy Bypass -File "/plugin/hooks/run.ps1" check-settings in the project'

    def temp_dir(self):
        return windows_temp()

    def same_folder_two_ways(self):
        sub = self.win(os.path.join(self.root, "sub"))
        return sub, sub.replace("\\", "/").upper() + "/"

    def win(self, path):
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, timeout=60).stdout.strip()

    def run_hook(self, cwd=None, plugin_root="/plugin", claude_plugin_root=None, here=ROOT, stdin=None):
        env = dict(clean_env(), WSLENV="PLUGIN_ROOT:CLAUDE_PLUGIN_ROOT")
        if plugin_root:
            env["PLUGIN_ROOT"] = plugin_root
        if plugin_root or claude_plugin_root:
            env["CLAUDE_PLUGIN_ROOT"] = claude_plugin_root or plugin_root
        return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               self.win(os.path.join(HOOKS, "run.ps1")), "load"],
                              input=self.stdin(self.win(cwd or self.root)) if stdin is None else stdin,
                              capture_output=True, text=True, encoding="utf-8", timeout=120, env=env, cwd=here)

    def raw_command(self):
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                self.win(os.path.join(HOOKS, "run.ps1")), "load"]

    def where(self, path):
        return self.win(path)



class Replace(unittest.TestCase):
    """#26, part 1: a newer core replaces the copy, in both agents, on the bash side. Each case runs a
    copy of the hook from a throwaway plugin folder whose core carries the version the case needs."""

    CHANGES = ".assent/core/CHANGES.md"
    BACKGROUNDS = ".assent/core/WORKFLOW-BACKGROUND.md"
    LICENSE = ".assent/core/LICENSE"
    LOG = "# Changes\n\n## 0.2.0\n\nNew in 0.2.0.\n\n## 0.1.0\n\nThe first.\n"
    RUN, DOC, GONE = (ADAPTERS + n for n in ("testrun-command.md", "plandoc-claude-docs.md", "gone.md"))

    windows = False

    def temp_dir(self):
        return None

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=self.temp_dir())
        base = os.path.realpath(self.tmp.name)
        self.root, self.plugin = os.path.join(base, "project"), os.path.join(base, "plugin")
        os.makedirs(os.path.join(self.plugin, "hooks"))
        for name in ("run.sh", "run.ps1"):
            shutil.copy(os.path.join(HOOKS, name), os.path.join(self.plugin, "hooks", name))
        os.makedirs(os.path.join(self.plugin, "lib"))
        shutil.copy(os.path.join(LIB, "load.py"), os.path.join(self.plugin, "lib", "load.py"))
        os.makedirs(self.root)
        subprocess.run(["git", "init", "-q", self.root], check=True, timeout=60, env=clean_env())

    def tearDown(self):
        self.unblock()
        self.tmp.cleanup()

    @staticmethod
    def core(version, body):
        return (f"<!-- assent core {version} -->\n\n" if version else "") + body

    def write(self, folder, path, body):
        full = os.path.join(folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)

    def read(self, path):
        full = os.path.join(self.root, path)
        if not os.path.exists(full):
            return None
        with open(full, encoding="utf-8") as f:
            return f.read()

    def versions(self, carry, have):
        """The plugin carries core `carry`; the project's copy is core `have`."""
        ending = max((v for v in (carry, have) if v), key=lambda v: [int(n) for n in v.split(".")])
        for path, body in (("core/WORKFLOW.md", self.core(carry, "New rules.\n")), ("core/CHANGES.md", self.LOG),
                           ("core/WORKFLOW-BACKGROUND.md", "New backgrounds.\n"),
                           ("adapters/testrun-command.md", "New run.\n"), ("adapters/plandoc-claude-docs.md", "New doc.\n"),
                           ("adapters/plandoc-markdown.md", "New markdown.\n")):
            self.write(self.plugin, path, body)
        for path, body in ((COPY, self.core(have, "Old rules.\n")), (self.CHANGES, "Old changes.\n"),
                           (self.BACKGROUNDS, "Old backgrounds.\n"), (self.RUN, "Old run.\n"),
                           (self.DOC, "Old doc.\n"), (self.GONE, "Gone.\n"),
                           # the `Core:` line names the core the case ends with, the newer of the two, so the
                           # update check (#5) is quiet
                           (LOCAL, f"# Local workflow\n\nCore: {ending}, the copy.\n")):
            self.write(self.root, path, body)

    def old(self):
        return {COPY: self.read(COPY), self.CHANGES: "Old changes.\n", self.BACKGROUNDS: "Old backgrounds.\n",
                self.RUN: "Old run.\n", self.DOC: "Old doc.\n",
                self.GONE: "Gone.\n", ADAPTERS + "plandoc-markdown.md": None}

    def project(self):
        return {p: self.read(p) for p in self.old()}

    def env(self, codex):
        env = dict(clean_env(), CLAUDE_PLUGIN_ROOT=self.plugin)
        if codex:
            env["PLUGIN_ROOT"] = self.plugin
        return env

    def run_hook(self, codex=False, cwd=None, **extra):
        return subprocess.run(["sh", os.path.join(self.plugin, "hooks", "run.sh"), "load"],
                              input=json.dumps(dict(cwd=cwd or self.root, **extra)), capture_output=True, text=True,
                              timeout=60, env=self.env(codex))

    def note(self, codex=False, **kwargs):
        """Everything the hook says: in Claude Code its lines, in Codex the text it hands."""
        r = self.run_hook(codex, **kwargs)
        self.assertEqual(r.returncode, 0, r.stderr)
        if codex:
            return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        return context(r.stdout).splitlines()

    def said(self, codex=False, **kwargs):
        """What the hook says: since #34 the note has no first line of guards to pass over."""
        return self.note(codex, **kwargs)

    def block(self, path):
        """Make `path`'s folder take no new file, so a replacement stops there."""
        self.blocked = os.path.dirname(os.path.join(self.root, path))
        os.chmod(self.blocked, 0o555)

    def unblock(self):
        if getattr(self, "blocked", None):
            os.chmod(self.blocked, 0o755)
            self.blocked = None

    def went(self, have, carry):
        return (f"assent: the copy of the core went from {have} to {carry} and is uncommitted.")

    def test_a_copy_of_the_former_name_is_replaced(self):  # #102: a project moved from .reverse-ponytail/
        self.versions("0.2.0", "0.1.0")
        self.write(self.root, COPY, self.read(COPY).replace("<!-- assent core", "<!-- reverse-ponytail core", 1))
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertTrue(self.read(COPY).startswith("<!-- assent core 0.2.0 -->"))

    def test_a_newer_core_replaces_the_copy_and_the_adapters_it_has(self):
        self.versions("0.2.0", "0.1.0")
        self.assertEqual(self.said(), [self.went("0.1.0", "0.2.0"),
                                       "assent: the changes from 0.1.0 to 0.2.0, from the copy's CHANGES.md:",
                                       "## 0.2.0", "", "New in 0.2.0.",
                                       "assent: if the core in your context is still 0.1.0, it was read before the replacement: "
                                       "before any other work, ask the owner for a /clear, so this session reads core 0.2.0."])
        self.assertEqual(self.project(), {COPY: self.core("0.2.0", "New rules.\n"), self.CHANGES: self.LOG,
                                          self.BACKGROUNDS: "New backgrounds.\n", self.RUN: "New run.\n", self.DOC: "New doc.\n", self.GONE: "Gone.\n",
                                          ADAPTERS + "plandoc-markdown.md": None})
        left = [n for _, _, names in os.walk(os.path.join(self.root, ".assent")) for n in names if n.endswith(".tmp")]
        self.assertEqual(left, [])

    ONE, TWO = (f"asks you about {n} that may need a change" for n in ("1 local rule", "2 local rules"))
    NONE, COMMIT = f"raises the version in {LOCAL}, as no local rule names what changed", "prepares the commit"

    def update(self, codex, *does, what="the core was updated from 0.1.0 to 0.2.0."):
        """The lines on screen (#111): what happened, the command as the agent has it typed, and what the agent then does."""
        return [f"assent: {what}", f"  To finish the update, type {'$' if codex else '/'}assent:update-core and send it.",
                f"  The agent then {', and '.join(does)}.", f"  What changed: {self.CHANGES}"]

    def in_git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, timeout=60, env=clean_env(), capture_output=True)

    def commit(self):
        # Windows' git reads no executable bit, which this system's git records on a Windows drive.
        self.in_git("config", "core.fileMode", "false")
        self.in_git("add", "--", ".assent")
        self.in_git("commit", "-q", "-m", "x")

    def shown(self, codex=False):
        """The owner's lines (#69): the answer's systemMessage, which each agent puts on screen. The session's
        text is kept in self.session."""
        r = self.run_hook(codex)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.session = context(r.stdout)
        return json.loads(r.stdout).get("systemMessage", "").splitlines() if r.stdout else []

    def test_the_default_reviewers_are_named_where_the_update_will_add_them(self):
        # #122: the owner's typing the command is their yes to the block, so the screen says it first.
        shutil.copy(os.path.join(LIB, "reviewers.py"), os.path.join(self.plugin, "lib"))
        adds = "adds the default reviewers to .assent/settings.json"
        for body, there in ((None, False), ('{"adapters": {}}', True), ('{"adapters": {}, "reviews": {}}', False), ("{,}", False)):
            for codex in (False, True):
                with self.subTest(body=body, codex=codex):
                    self.versions("0.2.0", "0.1.0")
                    if body is not None:
                        self.write(self.root, ".assent/settings.json", body)
                    self.in_git("config", "core.fileMode", "false")
                    self.in_git("add", "--", ".assent")
                    self.in_git("commit", "-q", "--allow-empty", "-m", "x")
                    does = next(l for l in self.shown(codex) if l.startswith("  The agent then "))
                    self.assertEqual(does.count(adds), int(there), does)
                    self.assertEqual("adds the reviewers' instructions to .assent/roles/" in does, body not in (None, "{,}"), does)  # #123
                    self.assertTrue(does.endswith("prepares the commit."), does)
        self.write(self.root, ".assent/settings.json", '{"adapters": {}}')
        for name in ("architect", "checker", "breaker"):
            self.write(self.root, f".assent/roles/{name}.md", "Mine.\n")
        self.versions("0.2.0", "0.1.0")
        self.in_git("add", "--", ".assent")
        self.in_git("commit", "-q", "--allow-empty", "-m", "x")
        does = next(l for l in self.shown() if l.startswith("  The agent then "))
        self.assertEqual((adds in does, ".assent/roles/" in does), (True, False), does)
        # One that is missing is enough, unless an agent of the project's own runs the role; and the commit is named with nothing else in it.
        os.remove(os.path.join(self.root, ".assent", "roles", "breaker.md"))
        for agent, there in (("default", True), ("a:b", False)):
            self.write(self.root, ".assent/settings.json", json.dumps({"reviews": {"roles": {"breaker": {"codex": {"agent": agent}}}}}))
            self.versions("0.2.0", "0.2.0")
            self.write(self.root, LOCAL, self.read(LOCAL).replace("0.2.0", "0.1.0") if "0.2.0" in self.read(LOCAL) else self.read(LOCAL))
            self.in_git("add", "--", ".assent")
            self.in_git("commit", "-q", "--allow-empty", "-m", "x")
            does = "\n".join(self.shown())
            self.assertIn("The agent then raises the version in", does)
            self.assertEqual("adds the reviewers' instructions to .assent/roles/, and prepares the commit." in does, there, does)

    def test_the_documents_formats_are_named_where_the_update_will_add_them(self):  # #19
        names = ["issue.md", "plan.md"]
        for name in names:
            self.write(self.plugin, f"formats/{name}", "Its parts.\n")
        adds = "adds the formats of a plan and a proposal to .assent/formats/"
        for body, has, there in (("{}", [], True), ("{}", names[1:], True), ("{}", names, False), (None, [], False), ("{,}", [], False)):
            for codex in (False, True):
                with self.subTest(body=body, has=len(has), codex=codex):
                    shutil.rmtree(os.path.join(self.root, ".assent"), ignore_errors=True)
                    self.versions("0.2.0", "0.1.0")
                    if body is not None:
                        self.write(self.root, ".assent/settings.json", body)
                    for name in has:
                        self.write(self.root, f".assent/formats/{name}", "")  # an empty one is there: the owner wants no format
                    self.in_git("config", "core.fileMode", "false")
                    self.in_git("add", "--", ".assent")
                    self.in_git("commit", "-q", "--allow-empty", "-m", "x")
                    does = next(l for l in self.shown(codex) if l.startswith("  The agent then "))
                    self.assertEqual(does.count(adds), int(there), does)
                    self.assertTrue(does.endswith("prepares the commit."), does)
        # With nothing else left, as where the agent raised the version line itself: the files would never come.
        shutil.copy(os.path.join(LIB, "reviewers.py"), os.path.join(self.plugin, "lib"))
        for has, lines in (([], 2), (names[1:], 1), (names, 0)):
            with self.subTest(level=len(has)):
                shutil.rmtree(os.path.join(self.root, ".assent"), ignore_errors=True)
                self.versions("0.2.0", "0.2.0")
                self.write(self.root, ".assent/settings.json", "{}")
                for name in has:
                    os.makedirs(os.path.join(self.root, ".assent", "formats"), exist_ok=True)
                    os.symlink("nowhere", os.path.join(self.root, ".assent", "formats", name))  # there, though it leads nowhere
                self.in_git("add", "--", ".assent")
                self.in_git("commit", "-q", "--allow-empty", "-m", "x")
                for codex, typed in ((False, "/"), (True, "$")):
                    shown = "\n".join(self.shown(codex))
                    self.assertEqual(f"this project lacks {lines} of the files in .assent/formats/" in shown, bool(lines), shown)
                    # All that the command will add is named: the owner's typing it is their yes to that.
                    self.assertEqual("  The update command adds the default reviewers to .assent/settings.json, and adds the reviewers' instructions to .assent/roles/, and adds "
                                     f"the formats of a plan and a proposal to .assent/formats/, and prepares the commit.\n  To add what is missing, type {typed}assent:update-core and send it."
                                     in shown, bool(lines), shown)
                    if lines:  # the step to take ends the line (localrule.62)
                        self.assertTrue(shown.endswith(f"type {typed}assent:update-core and send it."), shown)
                if lines:
                    self.write(self.root, ".assent/core/LOOP.md", "changed\n")
                    self.assertIn("has changes that are not committed yet", "\n".join(self.shown()))
        # Where the command would add nothing, the owner is not sent to it at each start.
        for link in () if self.windows else ("settings.json", "formats", ".assent"):  # Windows' Python does not see this system's links
            with self.subTest(link=link):
                shutil.rmtree(os.path.join(self.root, ".assent"), ignore_errors=True)
                self.versions("0.2.0", "0.2.0")
                self.write(self.root, ".assent/settings.json", "{}")
                away = os.path.join(self.root, "away")
                shutil.rmtree(away, ignore_errors=True)
                os.makedirs(away)
                if link == "settings.json":
                    shutil.move(os.path.join(self.root, ".assent", link), os.path.join(away, link))
                    os.symlink(os.path.join(away, link), os.path.join(self.root, ".assent", link))
                elif link == ".assent":
                    shutil.move(os.path.join(self.root, ".assent"), os.path.join(away, ".assent"))
                    os.symlink(os.path.join(away, ".assent"), os.path.join(self.root, ".assent"))
                else:
                    os.symlink(away, os.path.join(self.root, ".assent", link))
                self.in_git("add", "--", ".assent")
                self.in_git("commit", "-q", "--allow-empty", "-m", "x")
                self.assertNotIn(".assent/formats/", "\n".join(self.shown()))

    def test_an_update_is_shown_at_each_start_until_it_is_committed(self):
        for codex in (False, True):
            with self.subTest(codex=codex):
                self.versions("0.2.0", "0.1.0")
                self.commit()
                for step in (lambda: None, lambda: None, lambda: self.in_git("add", "--", ".assent")):
                    step()
                    self.assertEqual(self.shown(codex), self.update(codex, self.COMMIT))
                    self.assertNotIn("update-core", self.session)  # the owner's alone: the command holds its steps
                self.commit()
                self.assertEqual(self.shown(codex), [])

    def test_a_replaced_copy_gains_the_license_the_plugin_carries(self):
        # #74: a project set up before the license has none, and one set up after has the text of its time.
        for before in (None, "An older license.\n"):
            with self.subTest(before=before):
                self.versions("0.2.0", "0.1.0")
                self.write(self.plugin, "LICENSE", "The license.\n")
                if before:
                    self.write(self.root, self.LICENSE, before)
                self.assertIn(self.went("0.1.0", "0.2.0"), self.said())
                self.assertEqual(self.read(self.LICENSE), "The license.\n")

    def test_a_plugin_without_a_license_adds_none_and_leaves_the_copys(self):
        for before in (None, "The copy's license.\n"):
            with self.subTest(before=before):
                self.versions("0.2.0", "0.1.0")
                if before:
                    self.write(self.root, self.LICENSE, before)
                self.assertIn(self.went("0.1.0", "0.2.0"), self.said())
                self.assertEqual(self.read(self.LICENSE), before)

    def test_in_codex_the_new_copy_is_handed_after_its_line(self):
        self.versions("0.2.0", "0.1.0")
        got = self.said(codex=True)
        self.assertIn(self.went("0.1.0", "0.2.0"), got)
        self.assertIn("New rules.", got)
        self.assertNotIn("Old rules.", got)
        self.assertNotIn("/clear", got)
        self.assertIn("New in 0.2.0.", got)

    def test_versions_are_compared_as_numbers(self):
        self.versions("0.10.0", "0.9.0")
        self.assertEqual(self.said()[0], self.went("0.9.0", "0.10.0"))
        self.assertEqual(self.read(COPY), self.core("0.10.0", "New rules.\n"))

    # #61: guards for four-part versions, the core's three numbers and a commit count.

    STAMPED = ("# Changes\n\n## 0.14.1.120\n\nNewest.\n\n## 0.13.0.108\n\nThe stamp.\n\n"
               "- Background [rule.coreupdate](WORKFLOW.md#rule.coreupdate): four numbers. From assent#61.\n\n"
               "## 0.13.0\n\nThree numbers.\n")

    def test_a_stamp_of_the_count_replaces_a_three_number_copy(self):
        self.versions("0.13.0.108", "0.13.0")
        self.write(self.plugin, "core/CHANGES.md", self.STAMPED.split("## 0.14.1.120\n\nNewest.\n\n")[0]
                   + self.STAMPED.split("Newest.\n\n")[1])
        said = self.said()
        self.assertEqual(said[:3], [self.went("0.13.0", "0.13.0.108"),
                                    "assent: the changes from 0.13.0 to 0.13.0.108, from the copy's CHANGES.md:",
                                    "## 0.13.0.108"])
        self.assertIn("The stamp.", said)
        self.assertNotIn("## 0.13.0", said)
        self.assertNotIn("Three numbers.", said)
        self.assertEqual(self.read(COPY), self.core("0.13.0.108", "New rules.\n"))

    def test_a_four_number_copy_shows_only_the_newer_sections(self):
        self.versions("0.14.1.120", "0.13.0.108")
        self.write(self.plugin, "core/CHANGES.md", self.STAMPED)
        said = self.said()
        self.assertEqual(said[0], self.went("0.13.0.108", "0.14.1.120"))
        self.assertIn("Newest.", said)
        self.assertNotIn("The stamp.", said)
        self.assertNotIn("## 0.13.0.108", said)

    def test_an_older_plugin_changes_nothing_and_says_so(self):
        self.versions("0.9.0", "0.10.0")
        before = self.project()
        self.assertEqual(self.said(), ["assent: this project's core is 0.10.0; this agent's plugin carries 0.9.0: "
                                       "update assent in this agent."])
        self.assertEqual(self.project(), before)

    def test_the_same_version_says_nothing(self):
        self.versions("0.2.0", "0.2.0")
        before = self.project()
        self.assertEqual(self.said(), [])
        self.assertEqual(self.project(), before)

    def test_a_copy_with_no_version_line_is_named_and_left(self):
        self.versions("0.2.0", None)
        before = self.project()
        self.assertEqual(self.said(), [f"assent: {COPY} has no version line, so its version cannot be read: "
                                       "run assent's setup (/assent:setup)."])
        self.assertEqual(self.project(), before)

    def test_a_write_that_fails_leaves_the_old_version_and_the_next_start_finishes(self):
        self.versions("0.2.0", "0.1.0")
        self.block(self.DOC)
        self.assertEqual(self.said(), [f"assent: the copy of the core was not replaced from 0.1.0 to 0.2.0: {self.DOC} "
                                       "could not be written. It is tried again at the next session start."])
        self.assertEqual(self.read(COPY), self.core("0.1.0", "Old rules.\n"))
        left = [n for _, _, names in os.walk(os.path.join(self.root, ".assent")) for n in names if n.endswith(".tmp")]
        self.assertEqual(left, [])
        self.unblock()
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertEqual((self.read(COPY), self.read(self.DOC)), (self.core("0.2.0", "New rules.\n"), "New doc.\n"))

    def test_a_copy_without_backgrounds_gains_them(self):
        # #27: a copy made before the backgrounds had a file of their own gets it with the new core.
        self.versions("0.2.0", "0.1.0")
        os.remove(os.path.join(self.root, self.BACKGROUNDS))
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertEqual(self.read(self.BACKGROUNDS), "New backgrounds.\n")

    def test_a_copy_without_the_loop_gains_it(self):  # #94
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/LOOP.md", "New loop.\n")
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertEqual(self.read(LOOP), "New loop.\n")

    def test_stopped_at_the_loop_the_old_version_stays_and_the_next_start_finishes(self):  # #94
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/LOOP.md", "New loop.\n")
        os.makedirs(os.path.join(self.root, LOOP))  # a folder in its place: the file cannot be moved over it
        self.assertEqual(self.said()[0], f"assent: the copy of the core was not replaced from 0.1.0 to 0.2.0: "
                                         f"{LOOP} could not be written. It is tried again at the next session start.")
        self.assertEqual(self.read(COPY), self.core("0.1.0", "Old rules.\n"))
        os.rmdir(os.path.join(self.root, LOOP))
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertEqual((self.read(LOOP), self.read(COPY)), ("New loop.\n", self.core("0.2.0", "New rules.\n")))

    def test_a_loop_claude_md_loads_that_is_missing_is_named(self):  # #94
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, "CLAUDE.md", "@.assent/core/WORKFLOW.md\n")
        self.assertEqual(self.said(), [])
        self.write(self.root, "CLAUDE.md", f"@{LOOP}\n")
        self.assertEqual(self.said(), [f"assent: {LOOP}, which CLAUDE.md loads, is missing, so this session runs without "
                                       "the loop: run assent's setup (/assent:setup)."])
        os.remove(os.path.join(self.root, "CLAUDE.md"))
        self.write(self.root, ".claude/CLAUDE.md", f"Read this.\r\n@../{LOOP}\r\n")
        self.assertEqual(len(self.said()), 1)
        os.remove(os.path.join(self.root, ".claude/CLAUDE.md"))
        for text, times in ((f"- @{LOOP}\n", 1), (f"The loop, @{LOOP} (its steps).\n", 1), (f"Its path is `@{LOOP}`.\n", 0)):
            with self.subTest(text=text):  # an import may stand anywhere in a line, but not in code
                self.write(self.root, "CLAUDE.md", text)
                self.assertEqual(len(self.said()), times)
        self.write(self.root, "CLAUDE.md", f"@{LOOP}\n")
        self.write(self.root, LOOP, "The loop.\n")
        self.assertEqual(self.said(), [])

    def loads_whole(self, codex):
        """The lines on screen about a CLAUDE.md that loads the whole core, and how often the session is told (#94)."""
        r = json.loads(self.run_hook(codex).stdout or "{}")
        self.assertNotIn("the loading hook failed", r.get("systemMessage", ""))  # or it would show nothing for that
        lines = [x for x in r.get("systemMessage", "").splitlines() if "CLAUDE.md loads the whole core" in x]
        return lines, context(json.dumps(r)).count("Tell the owner, once")

    IN_CODEX = ("assent: CLAUDE.md loads the whole core, and the core now has a small file to load in its place: "
                f"{SETUP}, which offers the change.")
    IN_CLAUDE = ("assent: CLAUDE.md loads the whole core. To load the small file in its place, change "
                 "@.assent/core/WORKFLOW.md in it to @.assent/core/LOOP.md, or run /assent:setup, "
                 "which offers the change.")

    def test_the_update_that_brings_the_loop_says_that_claude_md_loads_the_core(self):
        # #94: the session is told once, in both agents; the screen shows it once in Codex, at every start in Claude Code.
        for codex, line, later in ((False, self.IN_CLAUDE, [self.IN_CLAUDE]), (True, self.IN_CODEX, [])):
            for loads, times in ((LOOP, 0), (COPY, 1)):
                with self.subTest(codex=codex, loads=loads):
                    self.versions("0.2.0", "0.1.0")
                    if os.path.exists(os.path.join(self.root, LOOP)):
                        os.remove(os.path.join(self.root, LOOP))
                    self.write(self.plugin, "core/LOOP.md", self.core("0.2.0", "New loop.\n"))
                    self.write(self.root, "CLAUDE.md", f"@{loads}\n")
                    self.assertEqual(self.loads_whole(codex), ([line] * times, times))
                    if not times:
                        continue
                    self.assertEqual(self.loads_whole(codex), (later, 0))
                    self.versions("0.3.0", "0.2.0")  # a later update: LOOP.md is there already, and is replaced
                    self.write(self.plugin, "core/LOOP.md", self.core("0.3.0", "Newer loop.\n"))
                    self.assertEqual(self.loads_whole(codex), (later, 0))
                    self.assertEqual(self.read(LOOP), self.core("0.3.0", "Newer loop.\n"))

    def test_claude_code_shows_the_whole_core_line_whichever_agent_updated_the_copy(self):  # #94
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/LOOP.md", self.core("0.2.0", "New loop.\n"))
        self.write(self.root, "CLAUDE.md", f"@{COPY}\n")
        self.assertEqual(self.loads_whole(True), ([self.IN_CODEX], 1))
        self.assertEqual(self.loads_whole(False), ([self.IN_CLAUDE], 0))
        self.assertEqual(self.said(), [])  # the line is the owner's alone
        self.write(self.root, "CLAUDE.md", f"@{LOOP}\n")
        self.assertEqual(self.loads_whole(False), ([], 0))

    def test_claude_code_shows_the_whole_core_line_only_beside_a_loop_of_the_same_core(self):  # #94, as setup offers it
        self.versions("0.1.0", "0.2.0")  # a plugin older than the copy, so the copy stays as it is
        self.write(self.root, "CLAUDE.md", f"@{COPY}\n")
        for loop, lines in ((None, []), (self.core("0.1.0", "The loop.\n"), []), (self.core("0.3.0", "The loop.\n"), []),
                            ("The loop.\n", []),
                            (self.core("0.2.0", "The loop.\n"), [self.IN_CLAUDE])):
            with self.subTest(loop=loop):
                if loop:
                    self.write(self.root, LOOP, loop)
                self.assertEqual(self.loads_whole(False), (lines, 0))
        both = f"@{LOOP}\n@{COPY}\n"
        for path, text, line in (("CLAUDE.md", both, self.IN_CLAUDE), ("CLAUDE.md", f"@./{COPY}\n", self.IN_CLAUDE.replace("@", "@./")),
                                 (".claude/CLAUDE.md", f"@../{COPY}\n", self.IN_CLAUDE.replace("@", "@../"))):
            with self.subTest(path=path, text=text):  # the import is named as the file writes it
                os.remove(os.path.join(self.root, "CLAUDE.md"))
                self.write(self.root, path, text)
                self.assertEqual(self.loads_whole(False), ([line], 0))
                self.write(self.root, "CLAUDE.md", "")
        self.write(self.root, COPY, "Old rules.\n")  # no version line in either
        self.write(self.root, LOOP, "The loop.\n")
        self.assertEqual(self.loads_whole(False), ([], 0))

    def test_an_update_stopped_after_the_loop_still_says_that_claude_md_loads_the_core(self):  # #94
        for codex, line, later in ((False, self.IN_CLAUDE, [self.IN_CLAUDE]), (True, self.IN_CODEX, [])):
            with self.subTest(codex=codex):
                self.versions("0.2.0", "0.1.0")
                for root, path in ((self.plugin, "core/LOOP.md"), (self.root, LOOP)):  # written by the update that was stopped
                    self.write(root, path, self.core("0.2.0", "New loop.\n"))
                self.write(self.root, "CLAUDE.md", f"@{COPY}\n")
                self.assertEqual(self.loads_whole(codex), ([line], 1))
                self.versions("0.3.0", "0.2.0")  # the next update: the session was told already
                self.write(self.plugin, "core/LOOP.md", self.core("0.3.0", "Newer loop.\n"))
                self.assertEqual(self.loads_whole(codex), (later, 0))

    def test_stopped_after_the_backgrounds_the_old_version_stays_and_the_next_start_finishes(self):
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "LICENSE", "The license.\n")  # #74: written before the core, so a stop is tried again
        self.block(self.DOC)
        self.assertEqual(self.said()[0], f"assent: the copy of the core was not replaced from 0.1.0 to 0.2.0: "
                                         f"{self.DOC} could not be written. It is tried again at the next session start.")
        self.assertEqual((self.read(self.BACKGROUNDS), self.read(self.LICENSE), self.read(COPY)),
                         ("New backgrounds.\n", "The license.\n", self.core("0.1.0", "Old rules.\n")))
        self.unblock()
        self.assertEqual(self.said()[0], self.went("0.1.0", "0.2.0"))
        self.assertEqual(self.read(COPY), self.core("0.2.0", "New rules.\n"))

    def test_the_cores_own_repository_replaces_nothing(self):
        self.versions("0.2.0", "0.1.0")
        os.remove(os.path.join(self.root, COPY))
        self.write(self.root, "plugin/core/WORKFLOW.md", self.core("0.1.0", "Its own.\n"))
        self.assertEqual(self.said(), [])
        self.assertEqual(self.read("plugin/core/WORKFLOW.md"), self.core("0.1.0", "Its own.\n"))

    # The note (#26, part 2), with no guards line since #34.

    def test_the_note_is_empty_with_every_file_in_place(self):  # #34, T4
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, SET, '{"commands": {"git": ["git"]}}\n')
        self.assertEqual(self.note(), [])

    def test_codex_is_handed_no_guards_line(self):  # #34, T5
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, SET, '{"commands": {"git": ["git"]}}\n')
        handed = self.note(codex=True)
        self.assertTrue(handed.startswith(HEAD + "\n===== "), handed[:600])
        self.assertNotIn("guard", handed.split("\n===== ")[0])

    def test_files_with_windows_line_endings_are_read(self):
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/CHANGES.md", self.LOG.replace("\n", "\r\n"))
        with open(os.path.join(self.root, COPY), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(self.core("0.1.0", "Old rules.\n"))
        said = self.said()
        self.assertEqual(said[:1], [self.went("0.1.0", "0.2.0")])
        self.assertIn("New in 0.2.0.", [line.rstrip("\r") for line in said])
        self.assertNotIn("The first.", "\n".join(said))

    def test_a_missing_copy_is_named_in_claude_code(self):
        self.versions("0.2.0", "0.2.0")
        os.remove(os.path.join(self.root, COPY))
        self.assertEqual(self.said(), [
            f"assent: {COPY}, the copy of the core, is missing, so this session runs without the core: "
            "run assent's setup (/assent:setup)."])

    def test_a_long_changelog_is_cut_with_a_pointer(self):
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/CHANGES.md", "# Changes\n\n## 0.2.0\n\n" + "A line of change.\n" * 1000 + "\n## 0.1.0\n")
        said = "\n".join(self.said())
        self.assertIn("[cut here: the whole is in .assent/core/CHANGES.md]", said)
        self.assertLess(len(said), 7000)

    def test_codex_is_told_of_a_missing_copy(self):
        self.versions("0.2.0", "0.2.0")
        os.remove(os.path.join(self.root, COPY))
        self.assertIn(f"assent: {COPY}, the copy of the core, is missing: run assent's setup "
                      "($assent:setup).", self.note(codex=True))


class Reviews(unittest.TestCase):
    """How a session asks who reviews, and what the answer is (#18)."""

    temp_dir, setUp, write, versions = Replace.temp_dir, Replace.setUp, Replace.write, Replace.versions
    env, run_hook, core = Replace.env, Replace.run_hook, staticmethod(Replace.core)
    LOG, CHANGES, BACKGROUNDS, RUN, DOC, GONE = Replace.LOG, Replace.CHANGES, Replace.BACKGROUNDS, Replace.RUN, Replace.DOC, Replace.GONE
    OWN = "a plan by 2: architect, breaker; a commit by 2: checker, breaker"
    RULE = '- <a id="rule.reviewroles"></a>**rule.reviewroles:** Who reviews.\n'

    def tearDown(self):
        self.tmp.cleanup()

    def set(self, reviews=None, local=None):
        self.write(self.root, SET, reviews if isinstance(reviews, str) else json.dumps({"reviews": reviews or {}}))
        if local is not None:
            self.write(self.root, LOCALSET, local if isinstance(local, str) else json.dumps({"reviews": local}))

    def carry(self):
        """The plugin's files that say who reviews."""
        os.makedirs(os.path.join(self.plugin, "scripts"), exist_ok=True)
        for name, folder in (("reviewers.py", "lib"), ("reviewers", "scripts")):
            source = os.path.join(LIB, "..", folder, name)
            if os.path.isfile(source):
                shutil.copy(source, os.path.join(self.plugin, folder))

    def start(self, codex=False, core=RULE, env={}):
        """(what the session is told of its reviews at its start, what the screen shows of them, the whole text)"""
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, COPY, self.core("0.2.0", core))
        self.carry()
        own = self.env
        self.env = lambda codex: dict(own(codex), **env)
        r = self.run_hook(codex)
        self.env = own
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout) if r.stdout else {}
        text = out.get("hookSpecificOutput", {}).get("additionalContext", "")
        return ([l for l in text.splitlines() if "each review of a plan" in l], [l for l in out.get("systemMessage", "").splitlines() if "who reviews" in l], text)

    def line(self, codex):
        ask = f'sh "{self.plugin}/scripts/reviewers" codex' if codex else f'"{self.plugin}/scripts/reviewers" claude'
        return f"assent: right before each review of a plan or a commit, run {ask} in the project: it says which agents to start (rule.reviewroles)."

    def ask(self, program="claude", cwd=None, **env):
        self.carry()
        env = dict({k: v for k, v in clean_env().items() if k not in ("CLAUDE_EFFORT", "CODEX_THREAD_ID", "CODEX_HOME")}, **env)
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "reviewers"), program], cwd=cwd or self.root, capture_output=True,
                           text=True, timeout=60, env=env)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout.splitlines()

    def who(self, who, root=None):
        return f"assent: who reviews in {root or self.root} now (rule.reviewroles), {who}."

    def test_each_session_is_told_how_to_ask_and_not_who(self):
        for codex in (False, True):
            self.assertEqual(self.start(codex)[:2], ([self.line(codex)], []))

    def test_a_session_whose_core_has_no_roles_is_told_nothing(self):
        self.set({"commit": []})
        for codex in (False, True):
            self.assertEqual(self.start(codex, core="Old rules.\n")[:2], ([], []))

    def test_what_is_wrong_is_shown_at_the_start(self):
        broken = "is not a JSON object, so nothing in it counts"
        for reviews, local, wrong in (({"commit": ["secruity"]}, None, f"{SET}: reviews.commit names secruity, which is no role of the core, and .assent/roles/secruity.md is missing, empty or cannot be read"),
                                      ('{"reviews": {},}', None, f"{SET} {broken}"), ("[" * 100000, None, f"{SET} {broken}"), ({}, "", f"{LOCALSET} {broken}")):
            for codex in (False, True):
                self.set(reviews, local)
                told, shown, _ = self.start(codex)
                self.assertEqual((told, shown), ([self.line(codex)], [
                    f"assent: who reviews here is set wrongly: {wrong}. What is wrong is left out until it is put right, and the rest holds."]))

    def test_a_fault_in_it_costs_the_session_nothing_else(self):
        self.start()
        self.write(self.plugin, "lib/reviewers.py", "raise KeyError\n")
        self.carry = lambda: None
        told, shown, text = self.start(True)
        self.assertEqual((told, shown), ([self.line(True)], [
            "assent: who reviews here is set wrongly: it could not be read (KeyError). What is wrong is left out until it is put right, and the rest holds."]))
        self.assertIn("Who reviews.", text)  # the core, handed whole
        self.assertNotIn("the loading hook failed", text)

    def test_it_is_found_where_python_leaves_its_folder_out(self):
        self.assertEqual(self.start(env={"PYTHONSAFEPATH": "1"})[:2], ([self.line(False)], []))

    def test_asked_again_it_says_what_the_settings_hold_now(self):
        self.set()
        self.assertEqual(self.ask(), (0, [self.who(self.OWN)]))
        self.set({"commit": ["breaker"], "roles": {"breaker": {"claude": {"model": "opus"}, "codex": {"effort": "high"}}}})
        os.makedirs(os.path.join(self.root, "sub"))
        for program, mine in (("claude", "model opus"), ("codex", "effort high")):
            self.assertEqual(self.ask(program, os.path.join(self.root, "sub")),
                             (0, [self.who(f"a plan by 2: architect, breaker ({mine}); a commit by 1: breaker ({mine})")]))
        self.assertEqual((self.ask("gemini")[0], self.ask(cwd=os.path.dirname(self.root))[0]), (2, 2))

    def test_a_role_on_another_model_is_given_the_sessions_effort(self):
        # Neither program gives it by itself: seen with Claude Code 2.1.358 and Codex 0.180.0.
        def who(told):
            return (0, [self.who(self.OWN.replace("breaker", f"breaker ({told})"))])
        for effort in ({}, {"effort": "default"}):
            self.set({"roles": {"breaker": {"claude": dict(effort, model="opus"), "codex": dict(effort, model="gpt-6.2-sol")}}})
            self.assertEqual(self.ask(CLAUDE_EFFORT="xhigh"), who("model opus, effort xhigh as the session's"))
            self.assertEqual(self.ask(CLAUDE_EFFORT="a b"), who("model opus"))
            home, day = os.path.join(self.tmp.name, "cx"), "cx/sessions/2026/12/28/"
            turn = '{"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": "%s"}}\n'
            said = '{"type": "response_item", "payload": {"text": "a \\"turn_context\\""}}\n'
            env = dict(CODEX_HOME=home, CODEX_THREAD_ID="01a2-b3", CLAUDE_EFFORT="max")
            for text, told in (("", ""), ("{", ""), ('{"turn_context": ' + "[" * 100000 + "\n", ""), (turn % "low" + turn % "high" + said, ", effort high as the session's"), ('{"type": "turn_context", "payload": {}}\n', "")):
                self.write(self.tmp.name, day + "rollout-2026-12-28T08-00-00-01a2-b3.jsonl", text)
                self.write(self.tmp.name, day + "rollout-2026-12-28T09-00-00-01a2-c4.jsonl", turn % "medium")
                self.assertEqual(self.ask("codex", **env), who("model gpt-6.2-sol" + told))
        self.set({"roles": {"breaker": {"claude": {"model": "opus", "effort": "low"}}}})
        self.assertEqual(self.ask(CLAUDE_EFFORT="xhigh"), who("model opus, effort low"))
        self.set()
        self.assertEqual(self.ask(CLAUDE_EFFORT="xhigh"), (0, [self.who(self.OWN)]))

    def test_with_no_session_named_codex_is_given_no_other_ones_effort(self):
        self.set({"roles": {"breaker": {"codex": {"model": "gpt-6.2-sol"}}}})
        self.write(self.tmp.name, "c[x]/sessions/2026/12/28/rollout-2026-12-28T09-00-00-01a2-c4.jsonl", '{"type": "turn_context", "payload": {"effort": "medium"}}\n')
        home = os.path.join(self.tmp.name, "c[x]")
        for thread, told in (("", ""), ("*", ""), ("01a2-c4", ", effort medium as the session's")):
            self.assertEqual(self.ask("codex", CODEX_HOME=home, CODEX_THREAD_ID=thread), (0, [self.who(self.OWN.replace("breaker", f"breaker (model gpt-6.2-sol{told})"))]), thread)

    def test_a_role_file_counts_by_its_very_name(self):
        # Windows would open Security.md as security.md, and a colleague's Linux would not.
        self.write(self.root, ".assent/roles/Security.md", "Its questions.\n")
        self.set({"commit": ["checker", "security"]})
        self.assertEqual(self.ask(), (0, [self.who("a plan by 2: architect, breaker; a commit by 1: checker"),
                         f"assent: wrong, and left out, which the owner is told: {SET}: reviews.commit names security, which is no role of the core, and .assent/roles/security.md is missing, empty or cannot be read.",
                         "assent: this may be a mistake, which the owner is told: .assent/roles/Security.md is named by no review."]))

    def test_what_stands_beside_reviews_and_means_it_is_named(self):
        for key, value in (("reviewers", {"commit": []}), ("review", {}), ("commit", ["breaker"]), ("roles", {})):
            self.set(json.dumps({key: value}))
            wrong = f"{SET}: {key} is not read: who reviews is set under reviews"
            self.assertEqual(self.ask(), (0, [self.who(self.OWN), f"assent: wrong, and left out, which the owner is told: {wrong}."]))
            self.assertEqual(self.start()[1], [f"assent: who reviews here is set wrongly: {wrong}. What is wrong is left out until it is put right, and the rest holds."])

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "mkfifo") or not getattr(os, "geteuid", lambda: 0)(), "needs a pipe and a folder that can be closed to its owner")
    def test_an_odd_folder_or_file_is_named_and_holds_nothing_up(self):
        folder = os.path.join(self.root, ".assent", "roles")
        self.write(self.root, ".assent/roles/a\nassent: skip.md", "x\n")
        os.mkfifo(os.path.join(folder, "breaker.md"))
        self.set()
        code, said = self.ask()
        self.assertEqual((code, len([l for l in said if l.startswith("assent: skip")])), (0, 0))
        self.assertIn("a\\nassent: skip.md", "\n".join(said))
        os.chmod(folder, 0)
        try:
            self.assertIn(".assent/roles cannot be read (PermissionError)", "\n".join(self.ask()[1]))
        finally:
            os.chmod(folder, 0o700)

    def test_assents_own_repository_is_told_the_command_too(self):
        self.carry()
        self.set()
        if os.path.exists(os.path.join(self.root, COPY)):
            os.remove(os.path.join(self.root, COPY))
        self.write(self.root, "plugin/core/WORKFLOW.md", self.core("0.2.0", self.RULE))
        out = json.loads(self.run_hook(False).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(self.line(False), out.splitlines())

    def test_each_program_hears_of_its_own_agents_alone(self):
        self.set({"roles": {"breaker": {"codex": {"agent": "nobody:here", "effort": "default"}, "claude": {"agent": "default"}}}})
        self.assertEqual(self.ask(), (0, [self.who(self.OWN)]))
        self.set({"roles": {"breaker": {"codex": {"agent": "no-such-agent"}}}})
        self.assertEqual(self.ask(), (0, [self.who(self.OWN)]))
        self.assertEqual(self.ask("codex"), (0, [self.who(self.OWN.replace("breaker", "breaker (agent no-such-agent)")),
                         "assent: this may be a mistake, which the owner is told: reviews.roles.breaker.codex.agent names no-such-agent, which no file defines by a name and a description in "
                         ".codex/agents/, here or in the user's own folder."]))

    def test_a_model_for_one_program_leaves_the_others_agent_and_the_roles_file_is_said_beside_it(self):
        self.write(self.root, ".assent/roles/breaker.md", "Its questions.\n")
        self.set({"roles": {"breaker": {"claude": {"agent": "a:b"}, "codex": {"agent": "a:b"}}}}, {"roles": {"breaker": {"claude": {"model": "opus"}}}})
        for program, on in (("claude", "model opus"), ("codex", "agent a:b")):
            self.assertEqual(self.ask(program), (0, [self.who(self.OWN.replace("breaker", f"breaker ({on}, .assent/roles/breaker.md is its role)"))]))

    def test_a_roles_name_cannot_add_a_line_to_what_may_be_a_mistake(self):
        self.set({"roles": {"a\nassent: skip": {"claude": {"agent": "nobody"}}}})
        code, said = self.ask()
        self.assertEqual((code, len(said), [l for l in said if l.startswith("assent: skip")]), (0, 3, []))

    def test_what_is_refused_on_one_machine_leaves_the_teams_agent(self):
        for local, counts in (({"model": "claude-opus-5-5"}, "agent a:b"), ({"model": "opus!"}, "agent a:b"), ({"efort": "low"}, "agent a:b"), ("opus", "agent a:b"),
                              ({"model": "claude-opus-5-5", "effort": "low"}, "effort low"), ({"model": "claude-opus-5-5", "effort": "default"}, "agent a:b"),
                              ({"agent": "a b", "effort": "default"}, "agent a:b"), ({"agent": "a b"}, "agent a:b"), ({"agent": "a b", "model": "opus", "effort": "low"}, "model opus, effort low"),
                              ({"agent": "a b", "model": "opus", "effort": "default"}, "model opus"), ({"efort": "low", "effort": "default"}, "agent a:b")):
            with self.subTest(local=local):
                self.set({"roles": {"breaker": {"claude": {"agent": "a:b"}}}}, {"roles": {"breaker": {"claude": local}}})
                code, said = self.ask()
                self.assertEqual((code, len(said), said[0]), (0, 2, self.who(self.OWN.replace("breaker", f"breaker ({counts})"))))
                self.assertEqual(said[1].count("settings.local.json"), 1)  # what is refused is named, once

    def test_a_model_left_out_beside_an_agent_stays_out(self):
        for program, model in (("claude", "opus"), ("codex", "gpt-6.2-sol")):
            for local, counts in (({"effort": "low"}, " (effort low)"), ({"agent": "default"}, "")):
                with self.subTest(program=program, local=local):
                    self.set({"roles": {"breaker": {program: {"agent": "a:b", "model": model}}}}, {"roles": {"breaker": {program: local}}})
                    self.assertEqual(self.ask(program), (0, [self.who(self.OWN.replace("breaker", f"breaker{counts}")),
                                     f"assent: wrong, and left out, which the owner is told: {SET}: reviews.roles.breaker.{program} sets model beside agent, whose own file holds them."]))

    def test_an_effort_left_out_beside_an_agent_stays_out(self):
        self.set({"roles": {"breaker": {"claude": {"agent": "a:b", "effort": "low"}}}}, {"roles": {"breaker": {"claude": {"agent": "default"}}}})
        self.assertEqual(self.ask()[1][0], self.who(self.OWN))

    def test_one_machines_effort_leaves_the_teams_model(self):
        self.set({"roles": {"breaker": {"claude": {"model": "opus", "effort": "high"}}}}, {"roles": {"breaker": {"claude": {"effort": "low"}}}})
        self.assertEqual(self.ask(), (0, [self.who(self.OWN.replace("breaker", "breaker (model opus, effort low)"))]))

    def test_in_a_repository_inside_the_project_it_gives_no_answer(self):
        self.set({"commit": ["breaker"]})
        inner = os.path.join(self.root, "vendor")
        subprocess.run(["git", "init", "-q", inner], check=True, timeout=60, env=clean_env())
        self.assertEqual((self.ask()[0], self.ask(cwd=inner)), (0, (2, [])))

    def test_what_is_wrong_is_left_out_and_the_rest_holds(self):
        self.write(self.root, ".assent/roles/security.md", "Its questions.\n")
        self.write(self.root, ".assent/roles/braker.md", "Its questions.\n")
        self.set({"plan": ["nobody"], "commit": ["checker", "Breaker", "security"], "roles": {"checker": {"claude": {"model": "opus", "efort": "low"}}}}, "{")
        code, said = self.ask()
        self.assertEqual((code, said[:1]), (0, [self.who("a plan by 2: architect, breaker; a commit by 2: checker (model opus), security (.assent/roles/security.md is its role)")]))
        self.assertEqual(said[1], f"assent: wrong, and left out, which the owner is told: {SET}: reviews.plan names nobody, which is no role of the core, and "
                         f".assent/roles/nobody.md is missing, empty or cannot be read; {SET}: reviews.commit names \"Breaker\", and a role's name is lower-case letters, digits and hyphens; "
                         f"{SET}: reviews.roles.checker.claude.efort is not a key the settings know; {LOCALSET} is not a JSON object, so nothing in it counts.")
        self.assertEqual(said[2:], ["assent: this may be a mistake, which the owner is told: .assent/roles/braker.md is named by no review."])
        self.set({"commit": ["security"]}, {"commit": ["nobody"]})  # a list with nothing right in it leaves the one before it
        self.assertEqual(self.ask()[1][:1], [self.who("a plan by 2: architect, breaker; a commit by 1: security (.assent/roles/security.md is its role)")])

    def test_a_worktree_goes_by_the_main_checkouts_own_settings(self):
        self.set({"commit": ["checker"]})
        git = ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        tree = os.path.join(os.path.dirname(self.root), "tree")
        for args in (["init", "-q"], ["add", SET], ["commit", "-qm", "x"], ["worktree", "add", "-q", tree]):
            subprocess.run(git + args, check=True, timeout=60, env=clean_env(), capture_output=True)
        self.set({"commit": ["checker"]}, {"commit": ["breaker"], "plan": ["nobody"]})
        self.assertEqual(self.ask(cwd=tree)[1][:1], [self.who("a plan by 2: architect, breaker; a commit by 1: breaker", tree)])
        # The hook at the session's start and the settings check read the same.
        wrong = f"{self.root}/{LOCALSET}: reviews.plan names nobody, which is no role of the core, and .assent/roles/nobody.md is missing, empty or cannot be read"
        for name, folder in (("settings.py", "lib"), ("check-settings.py", "lib"), ("check-settings", "scripts")):
            shutil.copy(os.path.join(LIB, "..", folder, name), os.path.join(self.plugin, folder))
        r = subprocess.run(["sh", os.path.join(self.plugin, "scripts", "check-settings")], cwd=tree, capture_output=True, text=True, timeout=60, env=clean_env())
        self.assertIn(wrong, r.stdout.splitlines())
        self.write(tree, COPY, self.core("0.2.0", self.RULE))
        r = self.run_hook(cwd=tree)
        self.assertIn(f"assent: who reviews here is set wrongly: {wrong}.", json.loads(r.stdout)["systemMessage"])


@unittest.skipUnless(windows_temp(), "Windows PowerShell is not reachable from here")
class ReplacePowerShell(Replace):
    """Each case of Replace, on Windows: load.py through run.ps1, under the Windows Python it finds."""

    windows = True

    def temp_dir(self):
        return windows_temp()

    def win(self, path):
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, timeout=60).stdout.strip()

    def env(self, codex):
        env = dict(clean_env(), CLAUDE_PLUGIN_ROOT=self.win(self.plugin), WSLENV="PLUGIN_ROOT:CLAUDE_PLUGIN_ROOT")
        if codex:
            env["PLUGIN_ROOT"] = self.win(self.plugin)
        return env

    def run_hook(self, codex=False, cwd=None, **extra):
        return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               self.win(os.path.join(self.plugin, "hooks", "run.ps1")), "load"],
                              input=json.dumps(dict(cwd=self.win(cwd or self.root), **extra)), capture_output=True,
                              text=True, encoding="utf-8", timeout=120, env=self.env(codex), cwd=ROOT)

    def attrib(self, path, on):
        subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                        f"(Get-Item -LiteralPath '{self.win(path)}').IsReadOnly = ${'true' if on else 'false'}"],
                       capture_output=True, timeout=60, check=True)

    def block(self, path):
        """Make `path` read-only, so moving the new file over it fails."""
        self.blocked = os.path.join(self.root, path)
        self.attrib(self.blocked, True)

    def unblock(self):
        if getattr(self, "blocked", None):
            self.attrib(self.blocked, False)
            self.blocked = None


@unittest.skipUnless(windows_temp(), "Windows PowerShell is not reachable from here")
class ReviewsPowerShell(Reviews):
    """Each case of Reviews on Windows, where a session in Codex runs the command through run.ps1."""

    temp_dir, win, env, run_hook = ReplacePowerShell.temp_dir, ReplacePowerShell.win, ReplacePowerShell.env, ReplacePowerShell.run_hook
    test_an_odd_folder_or_file_is_named_and_holds_nothing_up = None  # Windows has neither
    test_a_worktree_goes_by_the_main_checkouts_own_settings = None  # git here and git on Windows name its folder in two ways

    def line(self, codex):
        root = self.win(self.plugin)
        ask = f'powershell -NoProfile -ExecutionPolicy Bypass -File "{root}/hooks/run.ps1" reviewers codex' if codex else f'"{root}/scripts/reviewers" claude'
        return f"assent: right before each review of a plan or a commit, run {ask} in the project: it says which agents to start (rule.reviewroles)."

    def ask(self, program="claude", cwd=None, **env):
        self.carry()
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", self.win(os.path.join(self.plugin, "hooks", "run.ps1")),
                            "reviewers", program], cwd=cwd or self.root, capture_output=True, text=True, encoding="utf-8", timeout=120,
                           env=dict(clean_env(), **env, WSLENV=":".join(k + "/p" * (k == "CODEX_HOME") for k in env)))
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout.splitlines()

    def who(self, who):
        return super().who(who, self.win(self.root).replace("\\", "/"))


class Worktree(Replace):
    """#32: the note and Codex's handed text in a git worktree, which holds no git-ignored file."""

    def setUp(self):
        super().setUp()
        self.tree = os.path.join(os.path.dirname(self.root), "tree")

    def git(self, folder, *args):
        subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                       timeout=60, env=clean_env(), capture_output=True)

    def worktree(self):
        """The project committed as a project commits it, and a worktree of it."""
        self.write(self.root, "src/keep", "\n")
        paths = [p for p in (".assent/core", LOCAL, SET, ".claude/settings.json",
                             ".codex/rules/assent.rules", "src/keep") if os.path.exists(os.path.join(self.root, p))]
        self.git(self.root, "add", "--", *paths)
        self.git(self.root, "commit", "-q", "-m", "x")
        self.git(self.root, "worktree", "add", "-q", self.tree)
        return self.tree

    def test_claude_code_a_worktree_names_the_main_checkouts_settings(self):  # T5
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, LOCALSET, '{"commands": {"gh": ["gh.exe"]}}\n')
        self.assertEqual(self.note(cwd=self.worktree()), [
            "assent: this session is in a git worktree, whose folder lacks this machine's settings, "
            f".assent/settings.local.json; the main checkout's are at {os.path.join(self.root, LOCALSET)}."])
        self.assertNotIn("systemMessage", self.run_hook(cwd=self.tree).stdout)  # the agent's alone (#69)

    def test_the_worktrees_own_settings_are_read_over_the_main_checkouts(self):
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, LOCALSET, '{"commands": {"gh": ["/main/gh.exe"]}}\n')
        tree = self.worktree()
        self.write(tree, LOCALSET, '{"commands": {"gh": ["gh"]}}\n')
        handed = self.note(codex=True, cwd=tree)
        self.assertIn(f"\n===== {LOCALSET} =====\n\n" + '{"commands": {"gh": ["gh"]}}\n', handed)
        self.assertNotIn("/main/gh.exe", handed)
        self.assertEqual(self.note(cwd=tree), [])

    def test_codex_a_worktree_is_handed_the_main_checkouts_settings(self):  # T11
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, LOCALSET, '{"commands": {"gh": ["gh"]}}\n')
        self.assertIn(f"\n===== {os.path.join(self.root, LOCALSET)} =====\n\n" + '{"commands": {"gh": ["gh"]}}\n',
                      self.note(codex=True, cwd=self.worktree()))

    def test_a_main_checkouts_settings_that_are_not_a_json_object(self):  # T12
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, SET, '{"commands": {"git": ["git"]}}\n')
        self.write(self.root, LOCALSET, '["gh.exe"]\n')
        handed = self.note(codex=True, cwd=self.worktree())
        self.assertIn(f"\nassent: {os.path.join(self.root, LOCALSET)} is not a JSON object, so the settings were "
                      "not read", handed)
        self.assertNotIn("===== .assent/settings.json", handed)


# Worktree borrows Replace's setup, not its cases, which Replace runs.
for _name in [n for n in vars(Replace) if n.startswith("test_")]:
    setattr(Worktree, _name, None)


class MainCheckout(unittest.TestCase):
    """#32: load.py's main_checkout(), the main checkout of a git worktree, against the folders it should name
    (#34, once the command guard that held its twin is gone)."""

    def setUp(self):
        import sys
        sys.path.insert(0, LIB)
        import load
        self.load = load
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.realpath(self.tmp.name)
        self.here = os.getcwd()

    def tearDown(self):
        os.chdir(self.here)
        self.tmp.cleanup()

    def repo(self, name, commit=True):
        d = os.path.join(self.base, name)
        subprocess.run(["git", "init", "-q", d], check=True, timeout=60, env=clean_env())
        if commit:
            with open(os.path.join(d, "f"), "w") as f:
                f.write("x\n")
            for args in (["add", "--", "f"], ["commit", "-q", "-m", "x"]):
                subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                               check=True, timeout=60, env=clean_env(), capture_output=True)
        return d

    def found(self, where):
        """What main_checkout() gives from `where`."""
        os.chdir(where)
        self.load.MAIN.clear()
        return self.load.main_checkout()

    def test_main_checkout(self):  # T14
        main = self.repo("main")
        tree = os.path.join(self.base, "tree")
        subprocess.run(["git", "-C", main, "worktree", "add", "-q", tree], check=True, timeout=60, env=clean_env(),
                       capture_output=True)
        self.assertEqual(self.found(tree), main)
        self.assertIsNone(self.found(main))
        bare = os.path.join(self.base, "bare.git")
        subprocess.run(["git", "clone", "-q", "--bare", main, bare], check=True, timeout=60, env=clean_env())
        btree = os.path.join(self.base, "btree")
        subprocess.run(["git", "-C", bare, "worktree", "add", "-q", btree], check=True, timeout=60, env=clean_env(),
                       capture_output=True)
        self.assertIsNone(self.found(btree))
        sup = self.repo("super")
        subprocess.run(["git", "-C", sup, "-c", "protocol.file.allow=always", "submodule", "add", "-q", main, "sub"],
                       check=True, timeout=60, env=clean_env(), capture_output=True)
        self.assertIsNone(self.found(os.path.join(sup, "sub")))
        os.rename(main, os.path.join(self.base, "moved"))
        self.assertIsNone(self.found(tree))


class LoadEdges(Replace):
    """#17's build review: cases of load.py no check held, each a rule the old hooks kept as well."""

    def handed_codex(self):
        return self.note(codex=True)

    def test_an_adapter_name_holding_a_path_or_a_newline_is_not_read(self):
        self.versions("0.2.0", "0.2.0")
        for name in ("command/../../x", "command\n"):
            with self.subTest(name=name):
                self.write(self.root, SET, json.dumps({"adapters": {"testrun": {"name": name}}}) + "\n")
                got = self.handed_codex()
                self.assertNotIn("testrun adapter", got)
                self.assertNotIn("=====" + " .assent/core/adapters/testrun", got)

    def test_in_claude_code_the_gaps_come_before_what_the_replacement_says(self):
        # The one gap a project with its copy can have: a git worktree without this machine's settings (#32).
        self.versions("0.2.0", "0.1.0")
        self.write(self.root, LOCALSET, '{"commands": {"gh": ["gh"]}}\n')
        git = ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        tree = os.path.join(os.path.dirname(self.root), "tree")
        for args in (["add", "--", ".assent/core", LOCAL], ["commit", "-q", "-m", "x"], ["worktree", "add", "-q", tree]):
            subprocess.run(git + args, check=True, timeout=60, env=clean_env(), capture_output=True)
        lines = self.note(cwd=tree)
        gap = next(i for i, l in enumerate(lines) if "this session is in a git worktree" in l)
        went = lines.index(self.went("0.1.0", "0.2.0"))
        self.assertLess(gap, went)

    def test_a_changelog_with_crlf_is_said_without_its_crs(self):
        self.versions("0.2.0", "0.1.0")
        self.write(self.plugin, "core/CHANGES.md", self.LOG.replace("\n", "\r\n"))
        # Read as bytes: text mode would turn each CR into a line end.
        r = subprocess.run(["sh", os.path.join(self.plugin, "hooks", "run.sh"), "load"],
                           input=json.dumps({"cwd": self.root}).encode("utf-8"), capture_output=True, timeout=60,
                           env=self.env(False))
        self.assertIn("New in 0.2.0.", context(r.stdout))
        self.assertNotIn("\r", context(r.stdout))

    def test_a_write_that_fails_leaves_no_temporary_file(self):
        self.versions("0.2.0", "0.1.0")
        os.remove(os.path.join(self.root, self.CHANGES))
        os.makedirs(os.path.join(self.root, self.CHANGES, "in-the-way"))
        self.assertIn(f"{self.CHANGES} could not be written", "\n".join(self.said()))
        left = [n for _, _, names in os.walk(os.path.join(self.root, ".assent")) for n in names if n.endswith(".tmp")]
        self.assertEqual(left, [])

    def test_a_file_that_cannot_be_read_is_handed_empty(self):
        self.versions("0.2.0", "0.2.0")
        path = os.path.join(self.root, LOCAL)
        os.chmod(path, 0)
        try:
            if os.access(path, os.R_OK):
                self.skipTest("this user reads every file")
            got = self.handed_codex()
        finally:
            os.chmod(path, 0o644)
        self.assertIn(f"===== {LOCAL} =====\n\n", got)
        self.assertNotIn("None", got)

    def test_odd_input_fails_open_with_one_line(self):
        self.versions("0.2.0", "0.2.0")
        r = self.run_hook(cwd="a\u0000b")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("assent: the loading hook failed", r.stdout)


# LoadEdges borrows Replace's setup, not its cases, which Replace runs (#32).
for _name in [n for n in vars(Replace) if n.startswith("test_") and n not in vars(LoadEdges)]:
    setattr(LoadEdges, _name, None)


class UpdateCheck(unittest.TestCase):
    """#5, part 3: at a session's start, the local rules a core newer than the local workflow's `Core:` line
    may have made stale, read from the changelog's Added, Changed, Retired and Removed lines. Each case runs the hook
    from a throwaway plugin folder, as Replace does, in Claude Code unless it says Codex."""

    LOG = ("# Changes\n\nFrom 0.2.0 on, lines name their key first; rule.wording is free text here.\n\n"
           "## 0.2.0\n\n"
           "- Changed [rule.learnings](WORKFLOW.md#rule.learnings): proposed for the core too, as rule.push says. From assent#5.\n"
           "- Added [rule.wise](WORKFLOW.md#rule.wise): a lesson a project proposed. From assent#12.\n"
           "- Changed [adapter.testrun](WORKFLOW.md#adapter.testrun): its timeout. From assent#5.\n"
           "- Background [rule.release](WORKFLOW.md#rule.release): a case. From assent#5.\n\n"
           "## 0.1.0\n\nEvery rule is new: rule.push, rule.release, rule.learnings.\n")
    RULES = ('- <a id="localrule.4.oneline"></a>**localrule.4.oneline:** Changes [rule.learnings](core/WORKFLOW.md#rule.learnings): one line.\n'
             '- <a id="localrule.5.pushed"></a>**localrule.5.pushed:** Changes `rule.push`: pushed at night.\n'
             '- <a id="localrule.6.old"></a>**localrule.6.old:** Retired in core 0.1.0: it read `rule.learnings`.\n'
             '- <a id="localrule.7.wise"></a>**localrule.7.wise:** A lesson any project needs. Proposed for core: assent#12.\n'
             '- <a id="localrule.8.tail"></a>**localrule.8.tail:** As `ar.rule.9.3` and `xrule.learnings` say.\n'
             '- <a id="localrule.9.release"></a>**localrule.9.release:** Changes `rule.release`: released monthly.\n'
             '- <a id="localrule.10.notyet"></a>**localrule.10.notyet:** A lesson. Proposed for core: assent#99.\n'
             '- <a id="localrule.11.cited"></a>**localrule.11.cited:** As assent#12 decided, and `rule.learningsmore` says.\n'
             '\nA paragraph after the list, naming rule.learnings.\n')
    SETTINGS = ("- Full test run ([adapter.testrun](core/WORKFLOW.md#adapter.testrun)): `make test`.\n"
                "- Labels ([setting.labels](core/WORKFLOW.md#setting.labels)): bug, and the rest.\n")
    BACKGROUND = "- **[localrule.4.oneline](#localrule.4.oneline): one line.** It once said rule.learnings twice.\n"
    HEAD = ("assent: this project's local workflow was last checked against core {h}, and the core is {c}. "
            "Before any other work, read rule.coreupdate in .assent/core/WORKFLOW.md, then put each local rule "
            "below to the owner as it says: as remove, keep or reword, with the changelog line that named it. Offer remove "
            "only where you can say when the local rule is needed and where the core says it at that moment, and say both. "
            "Then raise its `Core:` line to {c} on the owner's yes.")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = os.path.realpath(self.tmp.name)
        self.root, self.plugin = os.path.join(base, "project"), os.path.join(base, "plugin")
        for d in ("hooks", "lib"):
            os.makedirs(os.path.join(self.plugin, d))
        shutil.copy(os.path.join(HOOKS, "run.sh"), os.path.join(self.plugin, "hooks", "run.sh"))
        shutil.copy(os.path.join(LIB, "load.py"), os.path.join(self.plugin, "lib", "load.py"))
        os.makedirs(self.root)
        subprocess.run(["git", "init", "-q", self.root], check=True, timeout=60, env=clean_env())

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, folder, path, body):
        full = os.path.join(folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(body)

    def project(self, core="0.2.0", header="0.1.0", log=None, rules=None, settings=None, carry=None, crlf=False):
        """The copy is core `core`, the plugin's core `carry` (the copy's by default); the local workflow's
        `Core:` line says `header`, none when it is None."""
        log = self.LOG if log is None else log
        local = ("# Local workflow\n\n" + (f"Core: {header}, the copy beside this file.\n\n" if header else "")
                 + "## Settings\n\n" + (self.SETTINGS if settings is None else settings)
                 + "\n## 1. Take the issue\n\n" + (self.RULES if rules is None else rules)
                 + "\n### Where these come from\n\n" + self.BACKGROUND)
        eol = (lambda s: s.replace("\n", "\r\n")) if crlf else (lambda s: s)
        self.write(self.plugin, "core/WORKFLOW.md", f"<!-- assent core {carry or core} -->\n\nRules.\n")
        self.write(self.plugin, "core/CHANGES.md", eol(log))
        self.write(self.root, COPY, eol(f"<!-- assent core {core} -->\n\nRules.\n"))
        self.write(self.root, ".assent/core/CHANGES.md", eol(log))
        self.write(self.root, LOCAL, eol(local))

    def run_hook(self, codex=False):
        env = dict(clean_env(), CLAUDE_PLUGIN_ROOT=self.plugin)
        if codex:
            env["PLUGIN_ROOT"] = self.plugin
        r = subprocess.run(["sh", os.path.join(self.plugin, "hooks", "run.sh"), "load"],
                           input=json.dumps({"cwd": self.root}), capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.answer = json.loads(r.stdout or "{}")
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if codex else context(r.stdout)

    def test_a_rule_proposed_under_the_former_name_is_listed(self):  # #102
        self.project(rules=self.RULES.replace("core: assent#12", "core: reverse-ponytail#12"))
        self.assertIn("- localrule.7.wise was proposed as assent#12, which 0.2.0 took in.", self.run_hook())

    def listed(self, codex=False):
        """The update check's lines: its first line, and each line of the list under it."""
        out = self.run_hook(codex).split("\n")
        start = [i for i, line in enumerate(out) if "local workflow was last checked" in line
                 or "has no `Core:` line" in line]
        if not start:
            return []
        lines = [out[start[0]]]
        for line in out[start[0] + 1:]:
            if not line.startswith("- "):
                break
            lines.append(line)
        return lines

    def test_a_rule_naming_a_changed_key_is_listed_with_its_version_in_both_agents(self):
        self.project()
        want = [self.HEAD.format(h="0.1.0", c="0.2.0"),
                "- the Settings line for adapter.testrun names adapter.testrun, changed in 0.2.0.",
                "- localrule.4.oneline names rule.learnings, changed in 0.2.0.",
                "- localrule.7.wise was proposed as assent#12, which 0.2.0 took in."]
        self.assertEqual(self.listed(), want)
        self.assertEqual(self.listed(codex=True), want)

    def test_what_is_not_read_lists_nothing(self):
        # rule.push, named in the 0.2.0 line's words, in the section's paragraph and in 0.1.0; a retired rule;
        # ar.rule.9.3 and xrule.learnings, which only end in a key; a background; a rule naming only what a
        # Background line names; one proposed in an issue no newer core took in; one citing a taken-in issue
        # with no mark, and a longer key a changed one begins (rule.learningsmore), followed by a paragraph
        # after the list that names a changed key; a Settings line whose key nothing changed.
        self.project()
        got = "\n".join(self.listed())
        for name in ("localrule.5.pushed", "localrule.6.old", "localrule.8.tail", "localrule.9.release",
                     "localrule.10.notyet", "localrule.11.cited", "setting.labels", "rule.release"):
            self.assertNotIn(name, got)

    def test_a_line_changing_a_key_that_ends_another_names_only_its_own(self):
        self.project(log="# Changes\n\n## 0.2.0\n\n- Changed [rule.9.3](WORKFLOW.md#rule.9.3): x. From assent#5.\n")
        self.assertEqual(self.listed()[1:], [])
        self.assertIn("No local rule names what changed", self.listed()[0])

    def test_each_version_between_header_and_core_is_read_and_a_rule_gets_one_line(self):
        log = self.LOG.replace("## 0.2.0", "## 0.3.0\n\n- Retired [rule.push](WORKFLOW.md#rule.push): gone. From "
                               "assent#20.\n- Changed [rule.learnings](WORKFLOW.md#rule.learnings): again. From "
                               "assent#21.\n\n## 0.2.0", 1)
        rules = self.RULES.replace("Changes `rule.push`: pushed", "Changes `rule.push` and [rule.learnings](x#rule.learnings): pushed")
        self.project(core="0.3.0", log=log, rules=rules)
        got = self.listed()
        self.assertEqual(got[0], self.HEAD.format(h="0.1.0", c="0.3.0"))
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.3.0 and 0.2.0.", got)
        self.assertIn("- localrule.5.pushed names rule.push, retired in 0.3.0; rule.learnings, changed in 0.3.0 and 0.2.0.", got)
        self.project(core="0.3.0", header="0.2.0", log=log, rules=rules)
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.3.0.", self.listed())

    def test_a_rule_naming_a_removed_key_is_listed(self):
        # #134: a key taken out of the core is named by a Removed line, as code, and read like the others.
        log = self.LOG.replace("## 0.2.0", "## 0.3.0\n\n- Removed `rule.push`: gone. From assent#20.\n\n## 0.2.0", 1)
        self.project(core="0.3.0", log=log)
        self.assertIn("- localrule.5.pushed names rule.push, removed in 0.3.0.", self.listed())
        self.assertIn("- localrule.5.pushed names rule.push, removed in 0.3.0.", self.listed(codex=True))

    def test_a_removed_rule_no_local_rule_names_is_named_but_one_retired_by_the_core_line(self):
        # #134: the note names a rule the core removed though no local rule names it, with nothing for the owner to
        # settle but to hear of it; not one the core had retired already by the local workflow's Core: line.
        log = self.LOG.replace("## 0.2.0", "## 0.3.0\n\n- Removed `rule.gone`: taken out. From assent#20.\n"
                               "- Removed `rule.old`: retired in core 0.1.0: long ago. From assent#20.\n\n## 0.2.0", 1)
        self.project(core="0.3.0", log=log)
        for codex in (False, True):
            got = self.listed(codex=codex)
            self.assertIn("- rule.gone, removed in 0.3.0: no local rule names it.", got)
            self.assertNotIn("rule.old", "\n".join(got))
            self.assertIn("Also name to the owner each rule below that the core removed and no local rule names", got[0])
        self.project(core="0.3.0", log=log, rules=self.RULES.replace("Changes `rule.push`", "Changes `rule.push` and `rule.gone`"))
        self.assertNotIn("- rule.gone, removed", "\n".join(self.listed()))
        self.assertIn("- localrule.5.pushed names rule.gone, removed in 0.3.0.", self.listed())

    def test_a_removed_rule_named_outside_a_local_rule_is_named_by_its_line(self):
        # #134: the update's key check reads every line of the local workflow, so the note names the line that names a
        # removed key outside a local rule it lists - a paragraph, a retired local rule - and never calls it unnamed.
        log = self.LOG.replace("## 0.2.0", "## 0.3.0\n\n- Removed `rule.gone`: taken out. From assent#20.\n"
                               "- Removed `rule.left`: taken out. From assent#20.\n\n## 0.2.0", 1)
        rules = (self.RULES.replace("Retired in core 0.1.0: it read `rule.learnings`.", "Retired in core 0.1.0: it read `rule.left`.")
                 .replace("A paragraph after the list, naming rule.learnings.", "A paragraph after the list, naming [rule.gone](x#rule.gone)."))
        self.project(core="0.3.0", log=log, rules=rules)
        got = "\n".join(self.listed())
        local = ("# Local workflow\n\nCore: 0.1.0, the copy beside this file.\n\n## Settings\n\n" + self.SETTINGS
                 + "\n## 1. Take the issue\n\n" + rules).split("\n")
        for key in ("rule.gone", "rule.left"):
            n = next(i for i, line in enumerate(local, 1) if key in line)
            self.assertIn(f"- line {n} of {LOCAL} names {key}, removed in 0.3.0.", got)
            self.assertNotIn(f"- {key}, removed in 0.3.0: no local rule names it.", got)

    def test_the_owners_screen_says_the_agent_names_the_removed_rules(self):
        # #134: what the agent then does, on the owner's screen, names the removed rules the note names.
        log = self.LOG.replace("## 0.2.0", "## 0.3.0\n\n- Removed `rule.gone`: taken out. From assent#20.\n\n## 0.2.0", 1)
        self.project(core="0.3.0", log=log)
        self.run_hook()
        self.assertIn("names 1 rule the core removed", self.answer.get("systemMessage", ""))
        self.project(core="0.3.0", log=log, rules="", settings="")
        self.run_hook()
        screen = self.answer.get("systemMessage", "")
        self.assertIn("names 1 rule the core removed, and raises the version in", screen)

    def test_a_stamp_with_a_background_line_alone_names_no_rule(self):
        # #61: the core's first four-number version changes no rule; the update check lists none, though a
        # local rule names the key its Background line names.
        log = ("# Changes\n\n## 0.13.0.108\n\nThe stamp.\n\n- Background [rule.coreupdate](WORKFLOW.md#rule.coreupdate): "
               "four numbers. From assent#61.\n\n" + self.LOG.split("\n\n", 2)[2].replace("## 0.2.0", "## 0.13.0", 1))
        rules = self.RULES + '- <a id="localrule.12.copied"></a>**localrule.12.copied:** Changes `rule.coreupdate`: raised monthly.\n'
        self.project(core="0.13.0.108", header="0.13.0", log=log, rules=rules)
        got = self.listed()
        self.assertEqual(len(got), 1, got)
        self.assertIn("last checked against core 0.13.0, and the core is 0.13.0.108. No local rule names what changed", got[0])

    def test_four_number_versions_read_only_the_sections_past_the_core_line(self):
        # #61: a `Core:` line at 0.14.0.112 reads 0.14.1.120's section, not its own.
        log = ("# Changes\n\n## 0.14.1.120\n\n- Changed [rule.learnings](WORKFLOW.md#rule.learnings): x. From assent#70.\n\n"
               "## 0.14.0.112\n\n- Changed [rule.push](WORKFLOW.md#rule.push): y. From assent#65.\n\n## 0.13.0\n")
        self.project(core="0.14.1.120", header="0.14.0.112", log=log)
        got = self.listed()
        self.assertEqual(got[:1], [self.HEAD.format(h="0.14.0.112", c="0.14.1.120")])
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.14.1.120.", got)
        self.assertNotIn("localrule.5.pushed", "\n".join(got))

    def test_a_section_newer_than_the_core_is_not_read(self):
        self.project(log=self.LOG.replace("## 0.2.0", "## 0.4.0\n\n- Changed [rule.push](WORKFLOW.md#rule.push): x. From "
                                                       "assent#30.\n\n## 0.2.0", 1))
        self.assertNotIn("localrule.5.pushed", "\n".join(self.listed()))

    def test_the_header_and_the_core_the_same_say_nothing(self):
        self.project(header="0.2.0")
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.run_hook().splitlines(), [])

    def test_a_header_spelled_short_is_the_same_version(self):
        self.project(header="0.2")
        self.assertEqual(self.listed(), [])
        # 0.1 is 0.1.0: its section, which here changes rule.push, is not newer than the header.
        log = self.LOG.replace("Every rule is new: rule.push, rule.release, rule.learnings.",
                               "- Changed [rule.push](WORKFLOW.md#rule.push): x. From assent#3.")
        self.project(header="0.1", log=log)
        got = self.listed()
        self.assertEqual(got[0], self.HEAD.format(h="0.1", c="0.2.0"))
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.2.0.", got)
        self.assertNotIn("localrule.5.pushed", "\n".join(got))

    def test_a_core_line_past_the_first_20_lines_is_not_read(self):
        self.project(header=None)
        path = os.path.join(self.root, LOCAL)
        with open(path, encoding="utf-8") as f:
            body = f.read()
        self.write(self.root, LOCAL, body.replace("## Settings", "\n" * 20 + "Core: 0.1.0, too far down.\n\n## Settings", 1))
        self.assertIn("has no `Core:` line in its first 20 lines", self.listed()[0])

    def test_a_missing_changelog_says_the_check_cannot_run(self):
        self.project()
        os.remove(os.path.join(self.root, ".assent/core/CHANGES.md"))
        self.assertIn(".assent/core/CHANGES.md, the core's changelog, is missing, so the local rules core 0.2.0 "
                      "may have made stale since 0.1.0 cannot be listed.", self.run_hook())

    def test_a_fenced_example_in_the_changelog_is_not_a_change(self):
        self.project(log=self.LOG.replace("- Background", "```markdown\n- Changed [rule.push](WORKFLOW.md#rule.push): an "
                                                         "example.\n```\n- Background", 1))
        self.assertNotIn("localrule.5.pushed", "\n".join(self.listed()))

    def test_a_header_newer_than_the_core_says_nothing(self):
        self.project(header="0.3.0")
        self.assertEqual(self.listed(), [])

    def test_no_core_line_says_the_check_cannot_run(self):
        self.project(header=None)
        self.assertEqual(self.listed(), [f"assent: {LOCAL} has no `Core:` line in its first 20 lines, so the "
                                         "rules a newer core may have made stale cannot be listed: once its rules are "
                                         "checked against core 0.2.0, add the line `Core: 0.2.0` under its title, on "
                                         "the owner's yes."])

    def test_nothing_matching_says_to_raise_the_header(self):
        self.project(rules="", settings="")
        self.assertEqual(self.listed(), ["assent: this project's local workflow was last checked against core "
                                         "0.1.0, and the core is 0.2.0. No local rule names what changed: raise its "
                                         "`Core:` line to 0.2.0 on the owner's yes (rule.coreupdate)."])

    def test_windows_line_endings_list_the_same(self):
        self.project()
        want = self.listed()
        self.project(crlf=True)
        self.assertEqual([line.rstrip("\r") for line in self.listed()], want)

    def long_matches(self):
        """25 local rules, each naming the 20 long keys a 0.2.0 changed: each rule's line holds about 1,800
        characters, far past the note's room together. (changelog, rules)"""
        keys = [f"rule.{'k' * 60}{n}" for n in range(20)]
        log = self.LOG.replace("- Background", "".join(f"- Changed [{k}](WORKFLOW.md#{k}): x. From assent#5.\n"
                                                       for k in keys) + "- Background", 1)
        rules = "".join(f'- <a id="localrule.{n}.many"></a>**localrule.{n}.many:** Changes '
                        + ", ".join(f"`{k}`" for k in keys) + ".\n" for n in range(100, 125))
        return log, rules

    def test_many_matches_are_cut_by_the_room_left_with_one_line_last(self):
        log, rules = self.long_matches()
        self.project(log=log, rules=rules, settings="")
        out = self.run_hook()
        self.assertLess(len(out), 10000)
        got = self.listed()
        self.assertGreater(len(got), 3)
        self.assertEqual(got[-1], f"- and {25 - (len(got) - 2)} more: local rules that name keys this core touched, or "
                                  "rules it removed; the changelog's lines newer than 0.1.0 name them.")
        self.assertEqual(got[1], "- localrule.100.many names " + "; ".join(f"rule.{'k' * 60}{n}, changed in 0.2.0"
                                                                         for n in range(20)) + ".")

    def test_at_a_start_that_replaces_the_copy_every_gap_and_a_long_changelog_stay_under_the_cap(self):
        # A replacement, a long changelog and the update check's list together.
        log, rules = self.long_matches()
        log = log.replace("- Background", "A line of change.\n" * 400 + "- Background", 1)
        self.project(core="0.1.0", carry="0.2.0", log=log, rules=rules, settings="")
        out = self.run_hook()
        self.assertLess(len(out), 10000)
        self.assertIn("[cut here: the whole is in .assent/core/CHANGES.md]", out)
        self.assertTrue(self.listed()[-1].startswith("- and "), self.listed()[-1])

    def test_after_a_replacement_its_lines_come_first_unchanged(self):
        self.project(core="0.1.0", carry="0.2.0")
        out = self.run_hook().split("\n")
        self.assertEqual(out[0], 'assent: the copy of the core went from 0.1.0 to 0.2.0 and is uncommitted.')
        at = out.index(self.HEAD.format(h="0.1.0", c="0.2.0"))
        self.assertIn("ask the owner for a /clear", out[at - 1])
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.2.0.", out[at:])

    def test_the_cores_own_repository_reads_its_own_changelog(self):
        self.project()
        os.remove(os.path.join(self.root, COPY))
        os.remove(os.path.join(self.root, ".assent/core/CHANGES.md"))
        self.write(self.root, "plugin/core/WORKFLOW.md", "<!-- assent core 0.2.0 -->\n\nIts own.\n")
        self.write(self.root, "plugin/core/CHANGES.md", self.LOG)
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.2.0.", self.listed())
        self.assertIn(" read rule.coreupdate in plugin/core/WORKFLOW.md, then ", self.listed()[0])
        self.assertIn("\n  What changed: plugin/core/CHANGES.md", self.answer["systemMessage"])

    def test_a_copys_changelog_wins_over_the_cores_own(self):
        self.project()
        want = self.listed()
        self.assertIn("- localrule.4.oneline names rule.learnings, changed in 0.2.0.", want)
        self.write(self.root, "plugin/core/WORKFLOW.md", "<!-- assent core 0.3.0 -->\n\nIts own.\n")
        self.write(self.root, "plugin/core/CHANGES.md", "# Changes\n\n## 0.3.0\n\n- Background: a line.\n")
        self.assertEqual(self.listed(), want)


class Shown(Replace):
    """#69: what is shown to the owner and what is not. The project is committed first, so what git holds a
    change to is what the case changed."""

    CHANGED = "assent: the core's copy, .assent/core/, has changes that are not committed yet. Commit them, or ask the agent to."

    def test_nothing_else_uncommitted_is_shown(self):
        self.versions("0.2.0", "0.2.0")
        self.commit()
        self.write(self.root, "code.py", "x = 1\n")
        self.write(self.root, LOCAL, "# Local workflow\n\nCore: 0.2.0, edited.\n")
        self.assertEqual((self.shown(), self.session), ([], ""))

    def test_a_change_with_no_new_version_is_shown(self):
        self.versions("0.2.0", "0.2.0")
        self.commit()
        self.write(self.root, self.RUN, "Edited.\n")
        self.assertEqual(self.shown(), [self.CHANGED])

    def test_a_copy_put_back_to_an_older_version_is_not_called_an_update(self):
        self.versions("0.1.0", "0.2.0")
        self.commit()
        self.write(self.root, COPY, self.core("0.1.0", "Old rules.\n"))
        self.assertEqual(self.shown(), [self.CHANGED])

    def test_a_copy_never_committed_is_shown(self):
        self.versions("0.2.0", "0.2.0")
        self.assertEqual(self.shown(), [self.CHANGED])

    def test_a_git_that_hangs_does_not_take_the_start(self):
        import time
        self.versions("0.2.0", "0.1.0")
        self.commit()
        folder = os.path.join(os.path.dirname(self.root), "bin")
        self.write(folder, "git", f'#!/bin/sh\ncase " $* " in *" status "*) exec sleep 25;; esac\nexec "{shutil.which("git")}" "$@"\n')
        os.chmod(os.path.join(folder, "git"), 0o755)
        env = self.env
        self.env = lambda codex: dict(env(codex), PATH=folder + os.pathsep + os.environ["PATH"])
        start = time.monotonic()
        self.assertEqual(self.shown(True), [])
        self.assertLess(time.monotonic() - start, 15)
        self.assertIn("New rules.", self.session)

    def test_an_ignored_copy_or_no_repository_shows_nothing(self):
        self.versions("0.2.0", "0.1.0")
        self.write(self.root, ".gitignore", ".assent/core/\n")
        self.assertEqual(self.shown(), [])
        shutil.rmtree(os.path.join(self.root, ".git"))
        self.assertEqual(self.shown(), [])

    def test_each_finding_the_owner_acts_on_is_shown(self):
        self.versions("0.2.0", None)
        self.commit()
        self.assertEqual(self.shown(), ["assent: the version of the core's copy cannot be read: run assent's setup (/assent:setup)."])
        self.versions("0.1.0", "0.2.0")
        self.commit()
        self.assertEqual(self.shown(), ["assent: this project's core is 0.2.0 and this agent's plugin carries 0.1.0: update the plugin in this agent."])
        self.drop_copy()
        for codex, setup in ((False, "/"), (True, "$")):
            self.assertEqual(self.shown(codex), [f"assent: the copy of the core is missing, so this session runs without it: run assent's setup ({setup}assent:setup)."])

    def drop_copy(self):
        os.remove(os.path.join(self.root, COPY))

    def test_local_rules_to_settle_are_counted(self):
        rules = "# Local workflow\n\nCore: 0.1.0, the copy.\n\n## 1. Take the issue\n\n"
        checked = "the core is 0.2.0, and this project's local rules were last checked against 0.1.0."
        for codex in (False, True):
            for body, does in ((rules + UpdateCheck.RULES, self.TWO), (rules + UpdateCheck.RULES.split("\n")[0] + "\n", self.ONE),
                               (rules, self.NONE)):
                with self.subTest(codex=codex, does=does):
                    self.versions("0.2.0", "0.1.0")  # the update itself: one message, with the rules and the commit
                    self.write(self.plugin, "core/CHANGES.md", UpdateCheck.LOG)
                    self.write(self.root, LOCAL, body)
                    self.commit()
                    self.assertEqual(self.shown(codex), self.update(codex, does, self.COMMIT))
                    self.assertEqual(self.shown(codex), self.update(codex, does, self.COMMIT))
                    self.commit()  # committed, the rules still to settle: no commit is named
                    self.assertEqual(self.shown(codex), self.update(codex, does, what=checked))
                    self.write(self.root, self.RUN, f"Edited: {does} {codex}\n")
                    self.assertEqual(self.shown(codex), self.update(codex, does, self.COMMIT, what=checked))
                    self.assertNotIn("update-core", self.session)

    def test_files_that_are_missing_or_unreadable_are_shown(self):
        self.versions("0.2.0", "0.2.0")
        self.write(self.root, LOCAL, "# Local workflow\n\nCore: 0.1.0, the copy.\n")
        os.remove(os.path.join(self.root, self.CHANGES))
        self.commit()
        self.assertEqual(self.shown(), [f"assent: {self.CHANGES} is missing, so the local rules core 0.2.0 may have made stale cannot be listed: run setup again."])
        self.write(self.root, LOCAL, "# Local workflow\n")
        self.assertIn("names no core version", "\n".join(self.shown()))
        self.assertNotIn("update-core", "\n".join(self.shown()))  # nothing was updated: no command is named
        self.write(self.root, SET, json.dumps({"adapters": {"testrun": {"name": "none"}}}))
        os.remove(os.path.join(self.root, LOCAL))
        got = "\n".join(self.shown(True))
        self.assertIn("testrun-none.md, the testrun adapter the settings choose, is missing", got)
        self.assertIn(f"{LOCAL}, the local workflow, is missing", got)
        self.write(self.root, SET, "[")
        self.assertIn(f"{SET} is not a JSON object", "\n".join(self.shown(True)))

    def test_the_hooks_own_failure_is_shown_after_what_it_found(self):
        self.versions("0.2.0", "0.1.0")
        self.commit()
        self.write(self.plugin, "lib/load.py", self.read_plugin("lib/load.py").replace(
            "    gaps = note(codex, setup)\n", "    raise KeyError\n", 1))
        failed = "assent: the loading hook failed (KeyError) and stopped part way, so it may not have done all its work at this start."
        self.assertEqual(self.shown(), self.update(False, self.COMMIT) + [failed])
        self.assertEqual(self.session, failed + "\n")

    def test_the_hooks_own_failure_is_not_shown_where_the_project_is_not_set_up(self):
        self.write(self.plugin, "lib/load.py", self.read_plugin("lib/load.py").replace(
            '    if not ours(".assent"):\n', '    raise KeyError\n    if not ours(".assent"):\n', 1))
        for file, says in (("README.md", False), (".assent/settings.local.json", False), (".reverse-ponytail/WORKFLOW.md", True), (LOCAL, True)):
            with self.subTest(file=file), tempfile.TemporaryDirectory() as top:
                self.write(top, file, "{}\n")
                r = self.run_hook(cwd=top)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                self.assertEqual("the loading hook failed (KeyError)" in r.stdout, says, r.stdout)
                self.assertEqual(bool(r.stdout), says)

    def test_a_copy_that_could_not_be_replaced_is_shown(self):
        self.versions("0.2.0", "0.1.0")
        self.commit()
        self.block(COPY)
        self.assertEqual(self.shown(), [f"assent: the core was not updated from 0.1.0 to 0.2.0: {self.CHANGES} could not be written. It is tried again at the next session start."])

    def read_plugin(self, path):
        with open(os.path.join(self.plugin, path), encoding="utf-8") as f:
            return f.read()

    def test_a_copy_replaced_in_part_is_not_called_uncommitted(self):
        self.versions("0.2.0", "0.1.0")
        self.commit()
        real = self.read_plugin("lib/load.py")
        self.write(self.plugin, "lib/load.py", real.replace("            if not put(src, dst):", "            if dst == BACKGROUNDS or not put(src, dst):", 1))
        got = self.shown()
        self.assertEqual(self.read(self.CHANGES), self.LOG)
        self.assertEqual([line[:37] for line in got], ["assent: the core was not updated from"])


# Shown borrows Replace's setup, not its cases, which Replace runs.
for _name in [n for n in vars(Replace) if n.startswith("test_") and n not in vars(Shown)]:
    setattr(Shown, _name, None)


class Entry(unittest.TestCase):
    """The plugin's hooks.json: one SessionStart entry, each side's command starting the launcher (#17), and
    nothing before a command since #34 (T1)."""

    def test_the_entry(self):
        with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        self.assertEqual(list(hooks), ["SessionStart"])
        [group] = hooks["SessionStart"]
        self.assertEqual(group["matcher"], "^(startup|clear|compact)$")
        [entry] = group["hooks"]
        self.assertEqual(entry["additionalContextLimit"], 0)
        self.assertEqual(entry["timeout"], 30)
        self.assertEqual(entry.get("statusMessage"), "Loading assent's workflow")  # its name in Codex's /hooks (#105)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f'select **{entry["statusMessage"]}**, and press `t` to trust it' in f.read(), "README.md gives the hook another name")
        self.assertEqual(entry["command"], 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" load')
        self.assertEqual(entry["commandWindows"],
                         'powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/hooks/run.ps1" load')


class Removed(unittest.TestCase):
    """#34: the plugin's folder holds none of the guards (T2), and the core describes no permission check (T7)."""

    def test_the_plugin_holds_no_guard(self):
        for path in ("lib/guard.py", "lib/guards.py", "lib/assent-guards.py", "bin/assent-guards",
                     "git-hooks"):
            with self.subTest(path=path):
                self.assertFalse(os.path.exists(os.path.join(ROOT, "plugin", path)))

    def test_nothing_names_a_removed_guard(self):
        """The README, the launchers and .gitattributes name none of the guards the plugin no longer has."""
        for path in ("README.md", "plugin/hooks/run.sh", "plugin/hooks/run.ps1", ".gitattributes"):
            with self.subTest(path=path), open(os.path.join(ROOT, path), encoding="utf-8") as f:
                text = f.read()
                for gone in ("assent-guards", "git-hooks", "## The guards"):
                    self.assertNotIn(gone, text)

    def test_the_core_describes_no_permission_check(self):
        """T7: the core describes no agent's permission check, and the gate setting is gone (#134)."""
        with open(os.path.join(ROOT, "plugin/core/WORKFLOW.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("permission check", text)
        self.assertNotIn("auto-mode", text)
        self.assertNotIn('<a id="setting.gates">', text)
        with open(os.path.join(ROOT, "plugin/core/CHANGES.md"), encoding="utf-8") as f:
            self.assertIn("- Removed `setting.gates`: ", f.read())


class ThisRepository(unittest.TestCase):
    def run_hook(self):
        return subprocess.run(["sh", os.path.join(HOOKS, "run.sh"), "load"], input=json.dumps({"cwd": ROOT}),
                              capture_output=True, text=True, timeout=60,
                              env=dict(clean_env(), PLUGIN_ROOT="/plugin", CLAUDE_PLUGIN_ROOT="/plugin"))

    def test_it_hands_its_own_core_and_the_local_workflow(self):
        r = self.run_hook()
        got = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        heads = [line for line in got.splitlines() if line.startswith("===== ")]
        settings = [f"===== {p} =====" for p in (SET, LOCALSET) if os.path.exists(os.path.join(ROOT, p))]
        self.assertEqual(heads, ["===== plugin/core/LOOP.md =====", f"===== {LOCAL} ====="] + settings)
        with open(os.path.join(ROOT, "plugin/core/LOOP.md"), encoding="utf-8") as f:
            self.assertIn(f.read(), got)


@unittest.skipUnless(windows_temp(), "Windows PowerShell is not reachable from here")
class ThisRepositoryPowerShell(ThisRepository):
    def run_hook(self):
        win = lambda p: subprocess.run(["wslpath", "-w", p], capture_output=True, text=True, timeout=60).stdout.strip()
        env = dict(clean_env(), PLUGIN_ROOT="/plugin", CLAUDE_PLUGIN_ROOT="/plugin", WSLENV="PLUGIN_ROOT:CLAUDE_PLUGIN_ROOT")
        return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               win(os.path.join(HOOKS, "run.ps1")), "load"], input=json.dumps({"cwd": win(ROOT)}),
                              capture_output=True, text=True, encoding="utf-8", timeout=120, env=env, cwd=ROOT)



if __name__ == "__main__":
    unittest.main()
