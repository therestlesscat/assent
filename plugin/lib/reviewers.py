"""Who reviews a plan and a commit in a project (#18): its `reviews` settings and the files in .assent/roles/, read together.

    <plugin>/scripts/reviewers claude             in Claude Code
    sh <plugin>/scripts/reviewers codex           in Codex
    powershell -NoProfile -ExecutionPolicy Bypass -File <plugin>/hooks/run.ps1 reviewers codex
                                              in Codex on Windows

Run in the project right before each review, it says which agents to start, as the settings stand then. What is wrong in
them is named and left out, and the rest holds. The settings check and the loading hook read them through this file too.
Exit 0 with an answer, also where something is wrong, and 2 without one: in no git project, or one that is not set up.
"""

import glob
import json
import os
import re
import sys

ROLES = {"architect": ("plan",), "checker": ("commit",), "breaker": ("plan", "commit")}  # the core's, and what each reviews
DEFAULT = {"plan": ["architect", "breaker"], "commit": ["checker", "breaker"]}
FOLDER = ".assent/roles"
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
VALUE = re.compile(r"[\w.:/@\[\]-]{1,100}", re.ASCII)  # a model or an effort is said to the session: one word, and no more
SAME = "default"  # the session's own model or effort, as where none is set; no agent program takes the word itself


def short(v):
    said = json.dumps(v)
    return said if len(said) <= 80 else said[:80] + "..."


MEANT = ("reviewers", "reviewer", "review", "plan", "commit", "roles")  # what is written beside `reviews` where that is meant


class Pairs(dict):
    """A JSON object that knows which keys its text set twice, as JSON keeps the last alone."""

    def __init__(self, items):
        super().__init__(items)
        keys = [k for k, _ in items]
        self.twice = sorted({k for k in keys if keys.count(k) > 1})


def twice(path):
    """The keys the file sets twice at `reviews` or inside it."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            whole = json.load(f, object_pairs_hook=Pairs)
    except (OSError, ValueError, RecursionError):
        return []  # said by whoever reads its values
    found, inside = [k for k in whole.twice if k == "reviews"], [whole.get("reviews")]
    while inside:
        v = inside.pop()
        if isinstance(v, Pairs):
            found += v.twice
            inside += v.values()
    return found


def misplaced(files):
    """[what is wrong] where a file sets, beside `reviews`, a key that means it. The settings check names any unknown key itself."""
    return [f"{path}: {k} is not read: who reviews is set under reviews" for path, value in files if value for k in MEANT if k in value]


def role_file(name):
    """The role's file, where it is there by that very name, so that one machine finds what another does, can be read and
    holds something; else None."""
    path = f"{FOLDER}/{name}.md"
    try:
        if f"{name}.md" not in os.listdir(FOLDER) or not os.path.isfile(path):  # a pipe would hold a start up
            return None
        with open(path, "rb") as f:
            return path if f.read().strip() else None
    except OSError:
        return None


# Where each program keeps the agents a project or a user defines: the folder, and the user's own by its variable or in the
# home folder. An organization's settings can define one elsewhere, and each program has some of its own.
AGENTS = {"claude": (".claude/agents", "CLAUDE_CONFIG_DIR", ".claude"), "codex": (".codex/agents", "CODEX_HOME", ".codex")}
NAMED = r"""^["']?name["']?\s*{}\s*(["']?){}\1\s*(#.*)?$"""
DESCRIBED = r"""^["']?description["']?\s*{}"""  # without one, each program passes the file over


def head(program, text):
    """The part of an agent's file that names it: its front matter, or its TOML before the first table, long texts out."""
    if program == "claude":
        parts = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.M)
        return parts[1] if len(parts) == 3 and not parts[0] else ""  # below an empty line it is not read
    return re.split(r"^\s*\[", re.sub(r"\"{3}.*?\"{3}|'{3}.*?'{3}", '""', text, flags=re.S), maxsplit=1, flags=re.M)[0]


def defined(agent, program):
    """Whether a file here or in the user's own folder defines the agent. A plugin's, `<plugin>:<name>`, is taken as given."""
    folder, variable, home = AGENTS[program]
    own = os.environ.get(variable) or os.path.join(os.path.expanduser("~"), home)
    line, said = (re.compile(r.format(":" if program == "claude" else "=", re.escape(agent)), re.M) for r in (NAMED, DESCRIBED))
    for top in (folder, os.path.join(own, "agents")):
        for at, _, names in os.walk(top):  # which follows no link to a folder, and so ends
            for path in (os.path.join(at, n) for n in names if n.endswith(".md" if program == "claude" else ".toml")):
                if not os.path.isfile(path):  # a pipe would hold a start up
                    continue
                try:
                    with open(path, encoding="utf-8-sig", errors="replace") as f:
                        top_of = head(program, f.read())
                    if line.search(top_of) and said.search(top_of):
                        return True
                except OSError:
                    pass
    return ":" in agent


def read(files, asked=None):
    """({"plan": [role], "commit": [role], "roles": {role: {program: {"model", "effort", "agent"}}}}, [what is wrong], [what
    may be a mistake]) of the project in this folder. `files` are its settings, each a path and its JSON object, or None where
    it holds none; a list in a later one takes the place of an earlier one's. What may be a mistake in what a program
    starts is said to the one that `asked`, or for both."""
    wrong, found, listed, tuned = [], dict(DEFAULT, roles={}), set(ROLES), []

    def items(where, v, known=None):
        if not isinstance(v, dict):
            wrong.append(f"{where} is {short(v)}, not an object")
            return
        for k, x in v.items():
            if known and k not in known:
                wrong.append(f"{where}.{short(k)[1:-1]} is not a key the settings know")
            else:
                yield k, f"{where}.{short(k)[1:-1]}", x

    def names(review, where, v):
        if not isinstance(v, list):
            wrong.append(f"{where} is {short(v)}, not a list of roles")
            return
        mine = []
        for n in v:
            if not isinstance(n, str) or not NAME.fullmatch(n):
                wrong.append(f"{where} names {short(n)}, and a role's name is lower-case letters, digits and hyphens")
                continue
            listed.add(n)
            if n in mine:
                wrong.append(f"{where} names {n} twice")
            elif n in ROLES and review not in ROLES[n]:
                wrong.append(f"{where} names {n}, which reviews a {ROLES[n][0]}, not a {review}")
            elif n not in ROLES and not role_file(n):
                wrong.append(f"{where} names {n}, which is no role of the core, and {FOLDER}/{n}.md is missing, empty or cannot be read")
            else:
                mine.append(n)
        if mine or not v:  # an empty list is a review the project does not run; one with nothing right in it is a mistake
            found[review] = mine

    for path, value in files:
        if value is None:
            wrong.append(f"{path} is not a JSON object, so nothing in it counts")
            continue
        wrong += [f"{path} sets {short(k)[1:-1]} twice, and only the last one counts" for k in twice(path)]
        for key, where, v in items(f"{path}: reviews", value.get("reviews", {}), ("plan", "commit", "roles")):
            if key != "roles":
                names(key, where, v)
                continue
            for role, at, programs in items(where, v):
                tuned.append((role, at))
                for program, there, started in items(at, programs, ("claude", "codex")):
                    mine = {}
                    for k, here, x in items(there, started, ("model", "effort", "agent")):
                        if isinstance(x, str) and program == "claude" and k == "model" and re.search(r"\d", x):
                            wrong.append(f"{here} is {short(x)}, and Claude Code starts an agent on a short name alone, such as opus: a version goes in an agent file")
                        elif isinstance(x, str) and VALUE.fullmatch(x):
                            mine[k] = x
                        else:
                            wrong.append(f"{here} is {short(x)}, not the name of one")
                    beside = [k for k in ("model", "effort") if mine.get(k, SAME) != SAME] if mine.get("agent", SAME) != SAME else []
                    wrong += [f"{there} sets {' and '.join(beside)} beside agent, whose own file holds them"] if beside else []
                    if mine:
                        now = found["roles"].setdefault(role, {}).setdefault(program, {})
                        if "agent" not in mine and (len(mine) == len(started) or set(mine.values()) != {SAME}):
                            now.pop("agent", None)  # an earlier file's: a model or an effort that counts takes its place, and
                            # `default` does where nothing beside it is refused
                        now.update({k: v for k, v in mine.items() if k not in beside})
    try:
        there = [f[:-3] for f in sorted(os.listdir(FOLDER)) if f.endswith(".md") and f[0] != "." and f != "README.md"]
    except FileNotFoundError:
        there = []
    except OSError as e:
        there = []
        wrong.append(f"{FOLDER} cannot be read ({e.__class__.__name__})")
    wrong += [f"{FOLDER}/{n}.md is empty or cannot be read" for n in there if n in ROLES and not role_file(n)]
    # A role left out of this machine's list is no mistake: a name is one where nothing else in the project knows it.
    wrong += [f"{at} is set, and is no role of the core, in no list, and has no file" for n, at in tuned if n not in listed and n not in there]
    notes = [f"{FOLDER}/{short(n)[1:-1]}.md is named by no review" for n in there if n not in listed]
    for n, programs in found["roles"].items():
        for program, mine in programs.items():
            agent = mine.get("agent", SAME)
            if asked in (None, program) and agent != SAME and not defined(agent, program):
                notes.append(f"reviews.roles.{short(n)[1:-1]}.{program}.agent names {agent}, which no file defines by a name and a description in {AGENTS[program][0]}/, here or in the user's own folder")
    return found, wrong, notes


def on_own_agents(files):
    """The roles that run on an agent of the project's own, in either program: its file holds the role's instructions."""
    return {n for n, programs in read(files)[0]["roles"].items() if any(p.get("agent", SAME) != SAME for p in programs.values())}


def lacking(files):
    """The core's roles whose instructions the project should hold and does not (#123)."""
    own = on_own_agents(files)
    return [n for n in ROLES if n not in own and not os.path.lexists(f"{FOLDER}/{n}.md")]


def session_effort(program):
    """The effort the session runs at, or None. An agent on another model than the session's does not get it by itself, in
    either program. Claude Code gives it to each command; Codex writes it in the session's record at each turn."""
    said = os.environ.get("CLAUDE_EFFORT")
    if program == "codex":
        said, thread = None, os.environ.get("CODEX_THREAD_ID", "")
        home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
        records = glob.glob(os.path.join(glob.escape(home), "sessions", "*", "*", "*", f"*{thread}.jsonl")) if NAME.fullmatch(thread) else []
        try:
            for path in records[:1]:
                with open(path, encoding="utf-8", errors="replace") as f:
                    turns = [json.loads(line) for line in f if '"turn_context"' in line]
                said = [t["payload"].get("effort") for t in turns if t.get("type") == "turn_context"][-1]
        except (OSError, ValueError, LookupError, AttributeError, TypeError, RecursionError):  # another version's record: as where there is none
            pass
    return said if isinstance(said, str) and VALUE.fullmatch(said) else None


def told(found, program, effort=None):
    """One line: each review's agents, with what `program`, claude or codex, starts each with. `effort` is the session's,
    said for a role on a model of its own, which would not get it otherwise."""
    def one(n):
        mine, file = {k: v for k, v in found["roles"].get(n, {}).get(program, {}).items() if v != SAME}, role_file(n)
        if "model" in mine and effort:
            mine.setdefault("effort", f"{effort} as the session's")
        with_ = [f"{k} {mine[k]}" for k in (("agent",) if "agent" in mine else ("model", "effort")) if k in mine]
        if file:
            with_.append(f"{file} is its role")
        return n + (f" ({', '.join(with_)})" if with_ else "")

    def by(roles):
        return f"{len(roles)}: {', '.join(map(one, roles))}" if roles else "nobody, as its list is empty: that review is not run here, and the owner is told so"
    return "; ".join(f"a {review} by {by(found[review])}" for review in DEFAULT)


def main(argv):
    if len(argv) != 1 or argv[0] not in ("claude", "codex"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import load  # the hook, so that both read the same files
    root = load.git("rev-parse", "--show-toplevel")
    if not root:
        print("reviewers: no git project here", file=sys.stderr)
        return 2
    os.chdir(root)
    if not load.ours(".assent"):  # a repository inside the project, such as a submodule: the core's own would be a wrong answer
        print(f"reviewers: assent is not set up in {root}: run this in the project's own folder", file=sys.stderr)
        return 2
    files = load.settings_files()
    found, wrong, notes = read(files, argv[0])
    wrong += misplaced(files)
    print(f"assent: who reviews in {root} now (rule.reviewroles), {told(found, argv[0], session_effort(argv[0]))}.")
    if wrong:
        print(f"assent: wrong, and left out, which the owner is told: {'; '.join(wrong)}.")
    if notes:
        print(f"assent: this may be a mistake, which the owner is told: {'; '.join(notes)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
