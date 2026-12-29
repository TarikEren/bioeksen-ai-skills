#!/usr/bin/env python3
"""Hold the developer, the tester and the reviewer to their roles, as a PreToolUse hook.

Claude Code runs it before every tool call, with the call as JSON on standard
input, and names the subagent making it. roles.json beside this file says which
agents are restricted, what each may not reach, and the commands it may run.
Any other agent, and the main session, is not restricted.

A restricted agent:
- reads, writes and searches no hidden path, wherever a link or a .. leads, in
  the repository, in any service of it, or in a copy of the project elsewhere;
- writes only under its own paths, so that it cannot change what restricts it:
  this folder, the settings, the package scripts, or a runner's configuration.
  In a throwaway copy prove.py made it writes the paths under proves too, which
  is where a reviewer, who writes no code and no test, breaks a rule;
- searches no folder that holds a hidden path, since the results would show it;
- runs only the commands listed, and the sds scripts it is given, with
  no shell syntax outside quotes. A command takes arguments only where its entry
  ends in *, and git only the options that show no file's content, unless the
  role sees every file, and then none that writes one. A script that would
  change a file is held to the role's own paths too;
- starts no other agent, which would not be restricted, and uses no tool this
  file does not know.

Exit code 2 refuses the call, and so does any error here: a guard that cannot
tell must not let the call through. It bounds the tools an agent is given. It
does not bound what the code an agent writes does when a test runs it: that is
the review's to see, or a separate checkout's to prevent.
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

CONFIGURATION = Path(__file__).resolve().parent / "roles.json"
FILE_TOOLS = {"Read": "file_path", "Edit": "file_path", "Write": "file_path",
              "NotebookEdit": "notebook_path"}
# They reach no file and start no agent.
HARMLESS = {"Skill", "ToolSearch", "TodoWrite", "TaskCreate", "TaskGet", "TaskList",
            "TaskUpdate", "WebSearch", "WebFetch", "AskUserQuestion", "StructuredOutput"}
# What is special to a shell outside quotes, and what still is inside double ones.
UNQUOTED = set(";&|<>`$\n\r(){}*?[]~#!\\")
IN_DOUBLE_QUOTES = set("`$")
# Git's options that print nothing of a file, and whether each takes a value.
GIT = {
    "status": {"-s": False, "--short": False, "-b": False, "--branch": False,
               "--porcelain": False},
    "add": {"-A": False, "--all": False, "-u": False, "--update": False, "--": False},
    "commit": {"-m": True, "--message": True, "-F": True, "--file": True, "-q": False,
               "--quiet": False},
    "rm": {"-f": False, "--force": False, "-q": False, "--quiet": False, "--": False},
    "log": {"-1": False, "--oneline": False, "--format": True},
}
# What a role that sees every file may also ask of git: they write only with --output.
GIT_READS = {"diff", "log", "show", "rev-parse", "merge-base"}
MESSAGE = {"-m", "--message", "-F", "--file"}
SKILL_SCRIPT = re.compile(r"/(?:skills/sds-[a-z-]+/scripts|project-kit/(?:tools|conformance))/([a-z_]+\.py)$")
# Git's own store holds every side's files, and a transcript what other agents read.
ALWAYS_HIDDEN = (".git", ".git/**")
NEVER_WRITTEN = {".git", ".claude", ".bioeksen", ".bioeksen-sds"}
COPY = "sds-prove-"  # how the name of a copy prove.py makes starts
TRANSCRIPTS = "/.claude/projects/"
SKIPPED_DIRS = {".git", "node_modules", ".next", "dist", "build", ".venv", "__pycache__"}


class Refused(Exception):
    """Why a call is refused, in words its agent can act on."""


def homes(path: Path) -> list[Path]:
    """Each folder above a path that the hidden paths are written from: a
    repository's root, a service's directory, or a copy of either."""
    return [folder for folder in (path, *path.parents)
            if (folder / ".git").exists() or (folder / ".bioeksen" / "software-id").is_file()]


def matches(relative: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(relative, pattern.casefold())
               or relative == pattern.casefold().removesuffix("/**") for pattern in patterns)


def is_hidden(path: Path, role: dict) -> bool:
    if TRANSCRIPTS in path.as_posix():
        return True
    for home in homes(path):
        relative = path.relative_to(home).as_posix().casefold()
        if matches(relative, role.get("visible", [])):
            continue
        if matches(relative, (*role["hidden"], *ALWAYS_HIDDEN)):
            return True
    return False


def resolve(name: str, cwd: Path) -> Path:
    return Path(os.path.realpath(cwd / os.path.expanduser(name)))


def hidden_below(folder: Path, role: dict) -> Path | None:
    """A hidden file under a folder, if there is one."""
    if is_hidden(folder, role):
        return folder
    for parent, names, files in os.walk(folder):
        names[:] = [name for name in names if name not in SKIPPED_DIRS]
        for name in files:
            # A worktree's .git is a file that names its store, and holds nothing.
            if name not in SKIPPED_DIRS and is_hidden(Path(parent, name), role):
                return Path(parent, name)
    return None


def check_search(tool: str, given: dict, cwd: Path, role: dict) -> None:
    start = given.get("path") or "."
    if tool == "Glob":
        fixed = re.split(r"[*?\[{]", given.get("pattern", ""), maxsplit=1)[0]
        start = os.path.join(start, fixed.rpartition("/")[0] or ("/" if fixed[:1] == "/" else "."))
    folder = resolve(start, cwd)
    if hidden_below(folder, role):
        raise Refused("this search covers files your role does not see: search a folder of your "
                      "own side, given as its path")


def has_shell_syntax(command: str) -> bool:
    """Whether a shell would do more with a command than run it with its words."""
    quote, escaped, before = "", False, " "
    for character in command:
        if escaped:
            if character == "\n":
                return True  # the shell joins the lines, and the words here would not
            escaped = False
        elif quote == '"' and character == "\\":
            escaped = True
        elif quote:
            if character == quote:
                quote = ""
            elif quote == '"' and character in IN_DOUBLE_QUOTES:
                return True
        elif character in "'\"":
            quote = character
        elif character in UNQUOTED and not (character == "~" and (before.isalnum() or before in "~^")):
            return True  # a ~ inside a word, as in HEAD~1, is only itself
        before = character
    return False


def check_git(words: list[str], cwd: Path, role: dict) -> list[str]:
    """The files a git command names, once each of its options is known to be safe."""
    if words[1] in GIT_READS and role["sees_all"]:
        # git takes a shortened option, and --ou is one of --output.
        if any(word.startswith("--ou") and word != "--ours" for word in words):
            raise Refused("git writes no file here: leave --output out")
        return []
    if words[1] not in GIT:
        raise Refused(f"git {words[1]} may show files your role does not see")
    options, files, given = GIT.get(words[1], {}), [], set()
    rest = iter(words[2:])
    for word in rest:
        name, joined, value = word.partition("=") if word.startswith("--") else (word, "", "")
        if not word.startswith("-"):
            if words[1] == "commit":
                raise Refused("git commit takes no file here: stage it with git add")
            files.append(word)
            continue
        if name not in options or (joined and not options[name]):
            raise Refused(f"git {words[1]} takes only {', '.join(options)} here: another option "
                          "may show files your role does not see")
        if name == "--format" and not joined:
            raise Refused("write --format=FORMAT")
        given.add(name)
        if options[name]:
            value = value if joined else next(rest, "")
            files += [value] if name in ("-F", "--file") else []
    if words[1] == "commit" and not given & MESSAGE:
        raise Refused("give the commit's message with -m or -F")
    if words[1] == "log" and (files or "-1" not in given):
        raise Refused("git log shows your role the last commit's message alone: git log -1")
    if words[1] == "rm":
        for name in files or [""]:
            # git deletes a link itself, so the link is judged, and not what it leads to.
            path = resolve(os.path.dirname(name) or ".", cwd) / os.path.basename(name)
            # A pattern, or a folder, could name files that are not the role's own.
            if not path.is_file() or name.startswith(":"):
                raise Refused("git rm takes the path of each file here, and no folder or pattern")
            if is_hidden(path, role):
                raise Refused("the command names a file your role does not see")
            check_write(path, role)
    return files


def is_sds_script(words: list[str], cwd: Path, role: dict) -> bool:
    """Whether a command runs a script of the sds skills or the kit that the role is
    given, from the installed plugin or the project's own checkout of them."""
    if len(words) < 2 or words[0] not in ("python", "python3"):
        return False
    script = resolve(words[1], cwd)
    found = SKILL_SCRIPT.search(script.as_posix())
    if not found or found.group(1) not in role.get("scripts", []):
        return False
    settings = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    trusted = [resolve("plugins", Path(settings)),
               *(home / ".bioeksen-sds" for home in homes(resolve(".", cwd)))]
    return any(script.is_relative_to(folder) for folder in trusted)


def check_close(words: list[str], cwd: Path, role: dict) -> None:
    """Refuse closing a review in a record that is not the role's own. It is the one
    command of the scripts a role may be given that changes a file, so it is read in
    one form only: argparse would take others, shortened or given twice."""
    given = " ".join(words)
    form = re.fullmatch(r"close (?:--record[ =](\S+) \w+|\w+ --record[ =](\S+))", given)
    if not form:
        raise Refused("close a review with: close --record RECORD REVIEW, the path without spaces")
    check_write(resolve(form.group(1) or form.group(2), cwd) / "README.md", role)


def check_command(command: str, cwd: Path, role: dict) -> None:
    allowed = ", ".join(entry.removesuffix(" *") for entry in role["commands"])
    if has_shell_syntax(command):
        raise Refused("your role runs one plain command at a time, with no shell syntax outside "
                      "quotes. Write a commit message in quotes, over several lines if need be, "
                      f"and not as $(...). Your commands: {allowed}")
    try:
        words = shlex.split(command)
    except ValueError as error:
        raise Refused(f"the command could not be read: {error}") from error
    if is_sds_script(words, cwd, role):
        for word in words[2:]:
            if hidden_below(resolve(word.rpartition("=")[2], cwd), role):
                raise Refused("the script would read files your role does not see: name your own")
        if "close" in words[2:] and resolve(words[1], cwd).name == "review_record.py":
            check_close(words[2:], cwd, role)
        files = words[2:]
    else:
        for entry in role["commands"]:
            prefix = shlex.split(entry.removesuffix(" *"))
            if words == prefix or (entry.endswith(" *") and words[:len(prefix)] == prefix):
                break
        else:
            raise Refused(f"your role runs only: {allowed}")
        files = check_git(words, cwd, role) if words[0] == "git" else words
    for word in files:
        for part in {word, word.partition("=")[2]} - {""}:
            if is_hidden(resolve(part, cwd), role):
                raise Refused("the command names a file your role does not see")


def check_write(path: Path, role: dict) -> None:
    """Refuse a write outside the role's own paths. A scratch file, in the
    system's temporary folder and in no project, is anyone's."""
    above, scratch = homes(path), Path(os.path.realpath(tempfile.gettempdir()))
    if not NEVER_WRITTEN & set(path.parts[len(above[-1].parts):] if above else path.parts):
        if any(matches(path.relative_to(home).as_posix().casefold(), role.get("writes", []))
               for home in above):
            return
        if path.is_relative_to(scratch):
            copy, _, inner = path.relative_to(scratch).as_posix().casefold().partition("/")
            if not above or (copy.startswith(COPY) and matches(inner, role.get("proves", []))):
                return
    raise Refused(f"your role writes only {', '.join(role.get('writes', []))}: report what else "
                  "needs changing")


def role_of(agent: str, roles: dict) -> dict | None:
    """The role an agent has, with its own name where a path it writes has {agent}."""
    name = agent.rsplit(":", 1)[-1]  # a plugin's agent is plugin:name
    role = next((role for role in roles.values()
                 if any(fnmatch.fnmatchcase(name, pattern) for pattern in role["agents"])), None)
    return role and {**role, "writes": [path.replace("{agent}", glob.escape(name))
                                        for path in role.get("writes", [])]}


def with_reports(role: dict, configuration: dict) -> dict:
    """The role, with each tier's report hidden: it holds what the results leave out."""
    reports = [tier["report"] for tier in configuration.get("tiers", {}).values()]
    return {**role, "hidden": [*role["hidden"], *reports], "sees_all": not role["hidden"]}


def check(event: dict) -> None:
    agent = event.get("agent_type")
    if not agent:
        return
    configuration = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    role = role_of(agent, configuration["roles"])
    if role is None:
        return
    role = with_reports(role, configuration)
    tool, given = event["tool_name"], event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or os.getcwd())
    if tool in FILE_TOOLS:
        path = resolve(given[FILE_TOOLS[tool]], cwd)
        if is_hidden(path, role):
            raise Refused("your role does not see this file: work from the specification, the "
                          "stage plan and the test results")
        if tool != "Read":
            check_write(path, role)
    elif tool in ("Grep", "Glob"):
        check_search(tool, given, cwd, role)
    elif tool == "Bash":
        check_command(given["command"], cwd, role)
    elif tool not in HARMLESS and tool not in role.get("tools", []):
        raise Refused(f"your role does not use {tool}")


def main() -> int:
    try:
        check(json.load(sys.stdin))
    except Refused as reason:
        print(f"Refused: {reason}.", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - any failure refuses, never allows
        print(f"Refused: the role guard could not tell ({type(error).__name__}: {error}). "
              "Report it; do not work around it.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
