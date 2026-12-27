#!/usr/bin/env python3
"""Keep the developer and the tester on their own side, as a PreToolUse hook.

Claude Code runs it before every tool call, with the call as JSON on standard
input, and names the subagent making it. roles.json beside this file says which
agents are restricted, what each may not reach, and the commands it may run.
Any other agent, and the main session, is not restricted.

A restricted agent:
- reads, writes and searches no hidden path, wherever a link or a .. leads, in
  the repository, in any service of it, or in a copy of the project elsewhere;
- searches no folder that holds a hidden path, since the results would show it;
- runs only the commands listed, whole words, with no shell syntax beside them;
- starts no other agent, which would not be restricted, and uses no tool this
  file does not know.

Exit code 2 refuses the call, and so does any error here: a guard that cannot
tell must not let the call through. It bounds the tools an agent is given. It
does not bound what the code an agent writes does when a test runs it: that is
the review's to see, or a separate checkout's to prevent.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import sys
from pathlib import Path

CONFIGURATION = Path(__file__).resolve().parent / "roles.json"
FILE_TOOLS = {"Read": "file_path", "Edit": "file_path", "Write": "file_path",
              "NotebookEdit": "notebook_path"}
# They reach no file and start no agent.
HARMLESS = {"Skill", "ToolSearch", "TodoWrite", "TaskCreate", "TaskGet", "TaskList",
            "TaskUpdate", "WebSearch", "WebFetch", "AskUserQuestion", "StructuredOutput"}
SHELL_SYNTAX = re.compile(r"[;&|<>`$\n\r(){}]")
# Git's own store holds every side's files, and a transcript what other agents read.
ALWAYS_HIDDEN = (".git", ".git/**")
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
    for parent, names, files in os.walk(folder):
        names[:] = [name for name in names if name not in SKIPPED_DIRS]
        for name in files:
            if is_hidden(Path(parent, name), role):
                return Path(parent, name)
    return None


def check_search(tool: str, given: dict, cwd: Path, role: dict) -> None:
    start = given.get("path") or "."
    if tool == "Glob":
        fixed = re.split(r"[*?\[{]", given.get("pattern", ""), maxsplit=1)[0]
        start = os.path.join(start, fixed.rpartition("/")[0] or ("/" if fixed[:1] == "/" else "."))
    folder = resolve(start, cwd)
    if is_hidden(folder, role) or (folder.is_dir() and hidden_below(folder, role)):
        raise Refused("this search covers files your role does not see: search a folder of your "
                      "own side, given as its path")


def check_command(command: str, cwd: Path, role: dict) -> None:
    allowed = ", ".join(role["commands"])
    if SHELL_SYNTAX.search(command):
        raise Refused(f"your role runs one plain command at a time, with no shell syntax: {allowed}")
    try:
        words = shlex.split(command)
    except ValueError as error:
        raise Refused(f"the command could not be read: {error}") from error
    if not any(words[:len(prefix)] == prefix for prefix in map(shlex.split, role["commands"])):
        raise Refused(f"your role runs only: {allowed}")
    for word in words:
        for part in {word, word.partition("=")[2]} - {""}:
            if is_hidden(resolve(part, cwd), role):
                raise Refused("the command names a file your role does not see")


def role_of(agent: str, roles: dict) -> dict | None:
    name = agent.rsplit(":", 1)[-1]  # a plugin's agent is plugin:name
    return next((role for role in roles.values()
                 if any(fnmatch.fnmatchcase(name, pattern) for pattern in role["agents"])), None)


def check(event: dict) -> None:
    agent = event.get("agent_type")
    if not agent:
        return
    role = role_of(agent, json.loads(CONFIGURATION.read_text(encoding="utf-8"))["roles"])
    if role is None:
        return
    tool, given = event["tool_name"], event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or os.getcwd())
    if tool in FILE_TOOLS:
        if is_hidden(resolve(given[FILE_TOOLS[tool]], cwd), role):
            raise Refused("your role does not see this file: work from the specification, the "
                          "stage plan and the test results")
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
