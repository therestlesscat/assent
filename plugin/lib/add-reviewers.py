"""Adds the default reviewers to a project that lacks them (#122, #123): `reviews` in .assent/settings.json, and in
.assent/roles/ each built-in role's instructions.

    <plugin>/scripts/add-reviewers               in Claude Code
    sh <plugin>/scripts/add-reviewers            in Codex
    powershell -NoProfile -ExecutionPolicy Bypass -File <plugin>/hooks/run.ps1 add-reviewers
                                              in Codex on Windows

Run in the project. It only adds: a `reviews` or a file that is there stays as it is, whatever it holds, and so does the
rest of the settings file, but for white space before its last brace. A write that fails leaves what was there. Where the
settings file cannot be added to, nothing is. It says what it did. An agent told to do this by hand once wrote the default
over a project's own reviewers. Exit 0, also with nothing to add; 1 where something could not be added; 2 in no git
project, or one that is not set up.
"""

import json
import os
import shutil
import sys

sys.dont_write_bytecode = True  # the plugin's folder is no place for a cache
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
import load  # noqa: E402
import reviewers  # noqa: E402


def block():
    """The default, laid out as setup and the README show it."""
    own = '{ "model": "default", "effort": "default" }'
    lists = [f'  "{review}": {json.dumps(roles)},' for review, roles in reviewers.DEFAULT.items()]
    roles = ",\n".join(f'    "{r}": {{\n      "claude": {own},\n      "codex": {own}\n    }}' for r in reviewers.ROLES)
    return "\n".join(['"reviews": {', *lists, '  "roles": {', roles, "  }", "}"])


def write(path, data):
    """The file with that content, whole or not at all: a full disk leaves what was there."""
    beside = f"{path}.{os.getpid()}.tmp"
    try:
        with open(beside, "wb") as f:
            f.write(data)
        if os.path.lexists(path):
            shutil.copymode(path, beside)
        os.replace(beside, path)
    finally:
        if os.path.lexists(beside):
            os.remove(beside)


def settings(path):
    """(whether all is well, what was done) for the settings file."""
    value = None if os.path.islink(path) else load.json_object(path)
    if value is None:
        why = ("is missing" if not os.path.lexists(path) else "is a link, whose change git would not show" if os.path.islink(path) else
               "cannot be read" if load.read_bytes(path) is None else "is no valid JSON, which is the owner's to put right")
        return False, f"{path} {why}. Nothing was added, there or in {reviewers.FOLDER}/"
    if "reviews" in value:
        return True, f"{path} has reviews already: left as it is"
    with open(path, "rb") as f:
        whole = f.read().decode("utf-8")
    end = "\r\n" if "\r\n" in whole else "\n"
    at = whole.rindex("}")
    new = whole[:at].rstrip() + ("," if value else "") + end + end.join("  " + l for l in block().split("\n")) + end + whole[at:]
    if json.loads(new.lstrip("\ufeff")) != dict(value, reviews=json.loads("{" + block() + "}")["reviews"]):
        return False, f"{path} could not be added to safely, so it was left as it is"
    write(path, new.encode("utf-8"))
    return True, f"{path}: added reviews, the default"


def role(path, name, own):
    """The same for a role's instructions; `own`, whether the project has an agent of its own for the role."""
    with open(os.path.join(PLUGIN, "roles", name + ".md"), "rb") as f:
        words = f.read()
    if os.path.lexists(path):
        mine = load.read_bytes(path) != words
        return True, f"{path} is there already: left as it is" + (f". It is all that the {name} is told to do, and no longer added to the built-in words" if mine else "")
    if own:
        return True, f"{path}: not added, as the {name} runs on an agent of the project's own, whose file holds its instructions"
    if os.path.islink(reviewers.FOLDER):
        return False, f"{reviewers.FOLDER} is a link, whose change git would not show: {name}.md was not added"
    os.makedirs(reviewers.FOLDER, exist_ok=True)
    with open(path, "xb"):  # x: never over one, also one made this moment
        pass
    try:
        write(path, words)
    except OSError:
        os.remove(path)  # an empty one would be taken for the owner's
        raise
    return True, f"{path}: added, the built-in instructions"


def run(path, do, *more):
    try:
        return do(path, *more)
    except OSError as e:
        return False, f"{path} could not be written ({e.__class__.__name__}: {e.strerror}), so it was left as it was"


def main(argv):
    if argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    root = load.git("rev-parse", "--show-toplevel")
    if not root:
        print("add-reviewers: no git project here", file=sys.stderr)
        return 2
    os.chdir(root)
    if not load.ours(".assent"):
        print(f"add-reviewers: assent is not set up in {root}: run this in the project's own folder", file=sys.stderr)
        return 2
    well, said = run(load.COMMITTED, settings)
    print(f"add-reviewers: {said}.")
    if load.json_object(load.COMMITTED) is None or os.path.islink(load.COMMITTED):
        return 1
    own = reviewers.on_own_agents(load.settings_files())
    for name in reviewers.ROLES:
        ok, said = run(f"{reviewers.FOLDER}/{name}.md", role, name, name in own)
        well = well and ok
        print(f"add-reviewers: {said}.")
    return 0 if well else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
