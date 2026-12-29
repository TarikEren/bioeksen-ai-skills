#!/usr/bin/env python3
"""Check that every feat and fix commit changes a test, per sds-testing.

    python check_tests.py --range A..B [--main origin/main]

Every non-merge feat or fix commit in the range must add to at least one test
path something that can prove a behaviour, or carry a Test-Exempt trailer in
its final paragraph naming one of the exemptions sds-testing lists, and change
only what that exemption covers (exemptions.py). The acceptance exemption needs
the unit's tests in an earlier test commit: of the range or, given --main, of
the branch since it left main. Other types are not checked: a refactor keeps
its tests green rather than adding one, and a docs commit has nothing to test.

Deleting or moving a test adds nothing, and neither does a comment, whitespace,
or a JavaScript, TypeScript or Python test that sds-testing's scan_tests.py finds
skipped, expected to fail, or without a real assertion. Whether what was added
does prove the behaviour is the review's to say: this check cannot.

What counts as a test path is read from .bioeksen/test-paths at the current
checkout — one glob per line, # for comments — or the defaults below when the
file is absent. Reading it from the checkout means a pull request can change
its own patterns, so every commit in the range that edits the file is
printed, for review to see.

A pattern without a / is matched against a file's name; one with a / against
the file's path and every /-suffix of it, so tests/* matches tests/a.py and
service/tests/a.py alike. Matching is case-sensitive on every platform.

Run it over the range a change adds, never back past the release the rule
began after: earlier commits predate it. In a monorepo, the commits of a
history moved into it predate it too, and are listed as notices, unchecked.
"""
from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from collections import Counter
from pathlib import Path

from change_id import repo_root
from commit_msg import SUBJECT, TEST_EXEMPTIONS, TESTED_TYPES, clean, paragraphs
from exemptions import earlier_on_branch, git, refusal
from units import not_an_option, predates_monorepo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "bioeksen-sds"
                       / "skills" / "sds-testing" / "scripts"))

from scan_tests import substance  # noqa: E402 - the path above has to be set first

PATTERNS_FILE = Path(".bioeksen") / "test-paths"
# Directories that hold tests, and the file names test runners look for, per
# language. Deliberately not *.test.* or *.spec.*, which also match
# configuration such as appsettings.test.json or openapi.spec.yaml.
DEFAULT_PATTERNS: tuple[str, ...] = (
    "test/*", "tests/*", "__tests__/*", "spec/*",
    "test_*.py", "*_test.py", "*_test.go", "*_spec.rb",
    "*.test.ts", "*.test.tsx", "*.test.js", "*.test.jsx",
    "*.spec.ts", "*.spec.tsx", "*.spec.js", "*.spec.jsx",
    "*Test.java", "*Tests.java", "*IT.java", "*Test.kt", "*Tests.kt",
    "*Test.cs", "*Tests.cs",
)


def read_patterns(root: Path) -> list[str]:
    """The project's test path globs, or the defaults when it declares none."""
    path = root / PATTERNS_FILE
    if not path.is_file():
        return list(DEFAULT_PATTERNS)
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def is_test(path: str, patterns) -> bool:
    """Whether a repository path matches any of the test path globs."""
    parts = path.split("/")
    suffixes = ["/".join(parts[i:]) for i in range(len(parts))]
    for pattern in patterns:
        candidates = suffixes if "/" in pattern else [parts[-1]]
        if any(fnmatch.fnmatchcase(candidate, pattern) for candidate in candidates):
            return True
    return False


def exemption(message: str) -> str | None:
    """The exemption a message names in its final paragraph, if a known one."""
    blocks = paragraphs(clean(message))
    for line in blocks[-1] if len(blocks) > 1 else []:
        if line.startswith("Test-Exempt:"):
            value = line.partition(":")[2].strip()
            return value if value in TEST_EXEMPTIONS else None
    return None


def changes(root: Path, sha: str) -> list[tuple[str | None, str | None]]:
    """Each path a commit changes, as (before, after): None before for a file it
    adds, and after for one it deletes. A moved file has both, under two names."""
    fields = iter(git(root, "diff-tree", "--root", "--no-commit-id", "--name-status", "-r",
                      "-M", "-z", sha).split("\0"))
    found: list[tuple[str | None, str | None]] = []
    for status in fields:
        if not status:
            continue
        path = next(fields)
        if status[0] in "RC":
            found.append((path, next(fields)))
        else:
            found.append((None if status == "A" else path, None if status == "D" else path))
    return found


def adds_proof(root: Path, sha: str, before: str | None, after: str) -> bool:
    """Whether a commit adds to a test file a line that can prove something."""
    def content(revision: str, path: str) -> bytes:
        return subprocess.run(["git", "cat-file", "blob", f"{revision}:{path}"], cwd=root,
                              capture_output=True, check=True).stdout

    new = content(sha, after)
    old = content(f"{sha}^", before) if before else b""
    if b"\0" in new:
        return new != old  # a binary fixture
    lines = [Counter(substance(path or after, text.decode("utf-8", "replace")))
             for path, text in ((after, new), (before, old))]
    return bool(lines[0] - lines[1])


def proves(root: Path, sha: str, changed, patterns) -> bool:
    """Whether a commit adds to a test path something that can prove a behaviour."""
    return any(after and is_test(after, patterns) and adds_proof(root, sha, before, after)
               for before, after in changed)


def is_test_commit(root: Path, sha: str, patterns) -> bool:
    parsed = SUBJECT.match(git(root, "log", "-1", "--format=%s", sha).strip())
    return bool(parsed and parsed["type"] == "test"
                and proves(root, sha, changes(root, sha), patterns))


def findings(root: Path, revisions: str,
             main: str | None = None) -> tuple[list[str], list[str], int]:
    """(failures, notices, commits checked) for the non-merge commits in range."""
    patterns = read_patterns(root)
    start = revisions.partition("..")[0] if ".." in revisions else None
    log = git(root, "log", "--no-merges", "--format=%H%x00%B%x1e", revisions)
    failures: list[str] = []
    notices: list[str] = []
    checked = 0
    for record in filter(str.strip, log.split("\x1e")):
        sha, _, body = record.strip("\n").partition("\x00")
        checked += 1
        changed = changes(root, sha)
        subject = body.splitlines()[0] if body else ""
        if predates_monorepo(root, sha):
            notices.append(f"{sha[:10]} predates the monorepo and is not checked: {subject}")
            continue
        if any(PATTERNS_FILE.as_posix() in pair for pair in changed):
            notices.append(f"{sha[:10]} changes {PATTERNS_FILE.as_posix()}: {subject}")
        parsed = SUBJECT.match(subject)
        if not parsed or parsed["type"] not in TESTED_TYPES:
            continue
        claimed = exemption(body)
        if claimed:
            why, look = refusal(root, sha, claimed, changed, lambda: any(
                is_test_commit(root, earlier, patterns)
                for earlier in earlier_on_branch(root, sha, start, main)))
            notices += [f"{sha[:10]} is Test-Exempt: {claimed} and {thing}: {subject}"
                        for thing in look]
            if why:
                failures.append(f"{sha[:10]} {subject}: Test-Exempt: {claimed} does not hold: "
                                f"{why} (see sds-testing)")
            continue
        tests = [pair for pair in changed
                 if any(path and is_test(path, patterns) for path in pair)]
        if proves(root, sha, changed, patterns):
            continue
        problem = ("its test changes add nothing that can prove a behaviour" if tests
                   else "changes no test")
        failures.append(f"{sha[:10]} {subject}: {problem}, and it names no "
                        "Test-Exempt (see sds-testing)")
    return failures, notices, checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that feat and fix commits "
                                                 "change a test.")
    parser.add_argument("--range", required=True, type=not_an_option, metavar="A..B",
                        help="the revision range to check")
    parser.add_argument("--main", type=not_an_option, metavar="REF",
                        help="the main branch, so that a unit's acceptance tests are found on "
                             "its branch before the range too")
    parser.add_argument("--root", type=Path,
                        help="repository root (default: the enclosing git repository)")
    args = parser.parse_args(argv)
    failures, notices, checked = findings(args.root or repo_root(Path.cwd()), args.range, args.main)
    for notice in notices:
        print(f"note: {notice}")
    for failure in failures:
        print(failure)
    print(f"{checked - len(failures)} of {checked} commits in {args.range} pass the test check")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
