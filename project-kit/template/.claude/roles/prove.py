#!/usr/bin/env python3
"""Give a developer a throwaway copy of the project to break a rule in, per
**A test that cannot fail proves nothing** in sds-testing.

    python prove.py new                        # prints the copy's path
    python prove.py run COPY [TIER ...] [--grep PATTERN]
    python prove.py remove COPY

The copy is outside the repository and holds the working tree as it is, without
what git ignores and without the files the developer's role does not see. The
dependencies are linked from the working tree, not installed again. run prints
the results as a developer sees them. Break the rule in the copy's own code,
see the test go red, and remove the copy.

It exits 0 when it did what was asked, run as test_results.py does, and 2 when
it could not.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = "sds-prove-"
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True  # nothing is added to the project's own folder

from role_guard import is_hidden, with_reports  # noqa: E402 - the path above is set first


def make() -> Path:
    configuration = json.loads((HERE / "roles.json").read_text(encoding="utf-8"))
    role = with_reports(configuration["roles"]["developer"], configuration)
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
    return copy


def made_here(given: str) -> Path | None:
    """The copy a path names, or None when this did not make it."""
    path = Path(os.path.realpath(given))
    home = Path(os.path.realpath(tempfile.gettempdir()))
    return path if path.parent == home and path.name.startswith(PREFIX) and path.is_dir() else None


def main() -> int:
    parser = argparse.ArgumentParser(description="A throwaway copy to break a rule in.",
                                     allow_abbrev=False)
    parser.add_argument("action", choices=("new", "run", "remove"))
    parser.add_argument("copy", nargs="?", help="the path new printed")
    parser.add_argument("tiers", nargs="*")
    parser.add_argument("--grep")
    args = parser.parse_args()
    if args.action == "new":
        try:
            print(make())
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"NOT RUN - the copy could not be made: {error}")
            return 2
        return 0
    copy = made_here(args.copy or "")
    if copy is None:
        print("NOT RUN - give the path of a copy that `new` made")
        return 2
    if args.action == "remove":
        shutil.rmtree(copy)
        return 0
    return subprocess.run(
        [sys.executable, str(copy / ".claude/roles/test_results.py"), "--view", "developer",
         *args.tiers, *(["--grep", args.grep] if args.grep else [])], cwd=copy).returncode


if __name__ == "__main__":
    sys.exit(main())
