#!/usr/bin/env python3
"""Give a developer or a reviewer a throwaway copy of the project to break a rule
in, per **A test that cannot fail proves nothing** in sds-testing.

    python prove.py --role ROLE new [--at VERSION]     # prints the copy's path
    python prove.py --role ROLE run COPY [TIER ...] [--grep PATTERN] [--failures]
    python prove.py --role ROLE start COPY PROGRAM [ARGUMENT ...]
    python prove.py --role ROLE remove COPY

The copy is outside the repository and holds the working tree as it is, without
what git ignores and without the files the role does not see. The dependencies
and the kit's own checkout, .bioeksen-sds, are linked from the working tree, not
installed again. run prints the results as
the role sees them: a reviewer sees every message. Break the rule in the copy's
own code, see the test go red, and remove the copy.

--at takes the files of a commit or a tag instead, so that a reviewer can try the
way back to the previous release. A developer cannot: that version may keep the
acceptance tests where today's paths do not look. The tests run with today's tiers
and today's dependencies.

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
    COPY as PREFIX, Refused, is_hidden, with_reports)


KIT = ".bioeksen-sds"


def configuration() -> dict:
    return json.loads((HERE / "roles.json").read_text(encoding="utf-8"))


def git(*args: str, **environment: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", check=True, env={**os.environ, **environment}).stdout


def link(folders: set[Path], copy: Path) -> None:
    """Link what is installed, and the kit, from the working tree into a copy."""
    for name in (Path(KIT), *(folder / "node_modules" for folder in folders)):
        if (ROOT / name).is_dir() and not (copy / name).exists():
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            (copy / name).symlink_to(ROOT / name, target_is_directory=True)


def make_older(copy: Path, commit: str, role: dict) -> set[Path]:
    """Fill a copy with a commit's files, and return the folders it has."""
    with tempfile.TemporaryDirectory() as scratch:
        index = str(Path(scratch) / "index")  # the project's own index stays as it is
        git("read-tree", commit, GIT_INDEX_FILE=index)
        git("checkout-index", "--all", f"--prefix={copy}/", GIT_INDEX_FILE=index)
    files = [path for path in copy.rglob("*") if path.is_symlink() or path.is_file()]
    # Judged in both places: a service the project no longer has is only in the copy.
    seen = {path for path in files
            if not is_hidden(path, role) and not is_hidden(ROOT / path.relative_to(copy), role)}
    for path in set(files) - seen:
        path.unlink()
    for path in [path for path in seen if path.is_symlink()]:
        if not path.exists() or not Path(os.path.realpath(path)).is_relative_to(copy):
            path.unlink()  # it led to a hidden file, or out of the copy
    # The role is held to today's limits, whatever that version's were.
    shutil.rmtree(copy / ".claude/roles", ignore_errors=True)
    shutil.copytree(HERE, copy / ".claude/roles", ignore=shutil.ignore_patterns("__pycache__"))
    return {Path("."), *(folder for path in seen for folder in path.relative_to(copy).parents)}


def make(name: str, at: str | None) -> Path:
    if at is not None and name != "reviewer":
        raise Refused("only a reviewer copies an earlier version")
    settings = configuration()
    role = with_reports(settings["roles"][name], settings)
    commit = at is not None and git("rev-parse", "--verify", "--quiet", "--end-of-options",
                        f"{at}^{{commit}}").strip()
    copy = Path(os.path.realpath(tempfile.mkdtemp(prefix=PREFIX)))
    try:
        folders = make_older(copy, commit, role) if commit else make_current(copy, role)
        link(folders, copy)
    except BaseException:
        shutil.rmtree(copy)
        raise
    return copy


def make_current(copy: Path, role: dict) -> set[Path]:
    """Fill a copy with the working tree's files, and return the folders it has."""
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    folders = {Path(".")}
    for name in filter(None, listed.split("\0")):
        source = ROOT / name
        # A link could lead to a hidden file, so where it leads is judged too.
        if (not source.is_file() or is_hidden(source, role)
                or is_hidden(Path(os.path.realpath(source)), role)):
            continue
        target = copy / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        folders.update(Path(name).parents)
    return folders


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
    programs = configuration().get("programs", {})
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
    parser.add_argument("--at", metavar="VERSION", help="new: a commit or a tag to copy")
    args = parser.parse_args(given)
    if len(args.role) > 1:
        parser.error("--role is the project's to give, once")
    if args.grep and args.grep.startswith("-"):
        parser.error("--grep takes a title, and no option of the runner")
    if args.action == "new":
        try:
            print(make(args.role[0], args.at))
        except (OSError, KeyError, Refused, subprocess.CalledProcessError) as error:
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
