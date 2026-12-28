#!/usr/bin/env python3
"""Give a developer or a reviewer a throwaway copy of the project to break a rule
in, per **A test that cannot fail proves nothing** in sds-testing.

    python prove.py --role ROLE new            # prints the copy's path
    python prove.py --role ROLE run COPY [TIER ...] [--grep PATTERN] [--failures]
    python prove.py --role ROLE start COPY PROGRAM [ARGUMENT ...]
    python prove.py --role ROLE remove COPY

The copy is outside the repository and holds the working tree as it is, without
what git ignores and without the files the role does not see. The dependencies
and the kit's own checkout, .bioeksen-sds, are linked from the working tree, not
installed again. run prints the results as
the role sees them: a reviewer sees every message. Break the rule in the copy's
own code, see the test go red, and remove the copy.

start runs a program that roles.json lists under programs, in the copy's root,
with the arguments after its name, and prints what it prints. An argument names no
file of the project itself, only of the copy or of a scratch folder. That bounds
the arguments, and not what the program's own code opens.

The project's script gives --role, and a second one is refused, so that a role
cannot take another's view.

It exits 0 when it did what was asked, run as test_results.py does, start as the
program does, and 2 when it could not.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True  # nothing is added to the project's own folder

from role_guard import (  # noqa: E402 - the path above is set first
    COPY as PREFIX, is_hidden, with_reports)


KIT = ".bioeksen-sds"


def make(name: str) -> Path:
    configuration = json.loads((HERE / "roles.json").read_text(encoding="utf-8"))
    role = with_reports(configuration["roles"][name], configuration)
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    copy = Path(os.path.realpath(tempfile.mkdtemp(prefix=PREFIX)))
    folders = {Path(".")}
    for name in filter(None, listed.stdout.split("\0")):
        source = ROOT / name
        # A link could lead to a hidden file, so where it leads is judged too.
        if (not source.is_file() or is_hidden(source, role)
                or is_hidden(Path(os.path.realpath(source)), role)):
            continue
        target = copy / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        folders.update(Path(name).parents)
    for folder in folders:
        modules = ROOT / folder / "node_modules"
        if modules.is_dir():
            (copy / folder / "node_modules").symlink_to(modules, target_is_directory=True)
    if (ROOT / KIT).is_dir() and not (copy / KIT).exists():
        (copy / KIT).symlink_to(ROOT / KIT, target_is_directory=True)
    return copy


def made_here(given: str) -> Path | None:
    """The copy a path names, or None when this did not make it."""
    path = Path(os.path.realpath(given))
    home = Path(os.path.realpath(tempfile.gettempdir()))
    return path if path.parent == home and path.name.startswith(PREFIX) and path.is_dir() else None


def names_the_project(argument: str, copy: Path) -> bool:
    """Whether an argument leads into the project, or another copy of it, from any
    place a path in it can start: an option may stand before it, as in -vi/a/b."""
    starts = {0, argument.find("=") + 1, *(m.start() for m in re.finditer(r"/|\.\.", argument))}
    copies = f"{copy.parent.as_posix()}/{PREFIX}"
    for start_at in starts:
        path = Path(os.path.realpath(copy / argument[start_at:]))
        if path.is_relative_to(copy):
            continue
        if path.is_relative_to(ROOT) or path.as_posix().startswith(copies):
            return True
    return False


def start(copy: Path, given: list[str]) -> int:
    programs = json.loads((HERE / "roles.json").read_text(encoding="utf-8")).get("programs", {})
    if not given or given[0] not in programs:
        print(f"NOT RUN - name a program of roles.json: {', '.join(programs) or 'it lists none'}")
        return 2
    if any(names_the_project(argument, copy) for argument in given[1:]):
        print("NOT RUN - the program takes no file of the project here: name one of the copy")
        return 2
    return subprocess.run([*programs[given[0]], *given[1:]], cwd=copy).returncode


def main() -> int:
    given = sys.argv[1:]
    passed_on = []
    if given[2:3] == ["start"]:  # what follows the copy is the program's, options included
        given, passed_on = given[:4], given[4:]
    parser = argparse.ArgumentParser(description="A throwaway copy to break a rule in.",
                                     allow_abbrev=False)
    parser.add_argument("--role", action="append", choices=("developer", "reviewer"), required=True)
    parser.add_argument("action", choices=("new", "run", "start", "remove"))
    parser.add_argument("copy", nargs="?", help="the path new printed")
    parser.add_argument("tiers", nargs="*")
    parser.add_argument("--grep")
    parser.add_argument("--failures", action="store_true")
    args = parser.parse_args(given)
    if len(args.role) > 1:
        parser.error("--role is the project's to give, once")
    if args.grep and args.grep.startswith("-"):
        parser.error("--grep takes a title, and no option of the runner")
    if args.action == "new":
        try:
            print(make(args.role[0]))
        except (OSError, KeyError, subprocess.CalledProcessError) as error:
            print(f"NOT RUN - the copy could not be made: {error}")
            return 2
        return 0
    copy = made_here(args.copy or "")
    if copy is None:
        print("NOT RUN - give the path of a copy that `new` made")
        return 2
    if args.action == "start":
        return start(copy, passed_on)
    if args.action == "remove":
        shutil.rmtree(copy)
        return 0
    view = "tester" if args.role[0] == "reviewer" else "developer"
    return subprocess.run(
        [sys.executable, str(copy / ".claude/roles/test_results.py"), "--view", view,
         *args.tiers, *(["--grep", args.grep] if args.grep else []),
         *(["--failures"] if args.failures else [])], cwd=copy).returncode


if __name__ == "__main__":
    sys.exit(main())
