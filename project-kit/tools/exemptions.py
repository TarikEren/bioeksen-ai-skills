"""Whether a commit is what its Test-Exempt trailer says, per sds-testing's Exemptions.

A trailer is a claim. Without a check, a feature labelled docs would reach main
untested, so each exemption is held to what its commit changes:

- docs: only prose, or comments in a file whose language is known;
- config: configuration files, or a string or a number in code;
- generated: at least one file marked as generated, and no hand-written code;
- acceptance: a project that works tests first, and a test commit on the
  unit's branch before this one that adds something able to prove a behaviour.

Whether the value or the tests are right is the review's to say.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Callable

PROSE = {".md", ".rst", ".adoc"}
CONFIGURATION = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties",
                 ".env", ".txt", ".lock"}
# What a generator reads, beside the configuration above.
SOURCES = {".prisma", ".proto", ".graphql", ".graphqls"}
GENERATED = re.compile(r"@generated|code generated|auto-?generated|do not edit", re.I)
HEADER = 1000  # characters in which a generated file says that it is one
NUMBER = re.compile(r"(?<![\w.])\d[\d_.]*")
TEST_ORDER = ".bioeksen/test-order"

Pair = tuple[str | None, str | None]


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout


def content(root: Path, revision: str, path: str | None) -> str:
    return git(root, "cat-file", "blob", f"{revision}:{path}") if path else ""


def is_prose(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in PROSE


def is_configuration(path: str) -> bool:
    name = PurePosixPath(path).name
    return PurePosixPath(path).suffix.lower() in CONFIGURATION or name.startswith(".env")


def same_code(before: str, after: str, path: str, values: bool) -> bool:
    """Whether two versions of a file differ only in comments and layout or, with
    values, also in what its strings and numbers hold. False for an unknown language."""
    from scan_tests import blank, syntax_of

    syntax = syntax_of(path)
    if not syntax or (values and path.lower().endswith(".sql")):
        return False

    def code(text: str) -> list[str]:
        bare, code = blank(text, syntax)
        if not values:
            return [line.strip() for line in bare.splitlines() if line.strip()]
        return re.sub(r"\s+", "", NUMBER.sub("0", code)).splitlines()

    return code(before) == code(after)


def not_covered(root: Path, sha: str, changed: list[Pair], covers: Callable[[str], bool],
                values: bool) -> tuple[list[str], list[str]]:
    """The changed files an exemption does not cover, and those of code it covers
    because only comments or values changed."""
    outside, inside = [], []
    for before, after in changed:
        path = after or before or ""
        if all(covers(name) for name in (before, after) if name):
            continue
        same = before and after and same_code(content(root, f"{sha}^", before),
                                              content(root, sha, after), after, values)
        (inside if same else outside).append(path)
    return outside, inside


def is_generated(root: Path, sha: str, path: str) -> bool:
    if git(root, "check-attr", "linguist-generated", "--", path).rstrip().endswith((": set",
                                                                                   ": true")):
        return True
    return bool(GENERATED.search(content(root, sha, path)[:HEADER]))


def test_orders(root: Path, sha: str, changed: list[Pair]) -> set[str]:
    """The test order in force for each changed file, as of the commit: the nearest
    one above it. An empty string where none is recorded."""
    tree = set(git(root, "ls-tree", "-r", "--name-only", sha).splitlines())
    orders = set()
    for path in {name for pair in changed for name in pair if name}:
        places = [f"{folder}/{TEST_ORDER}".removeprefix("./")
                  for folder in PurePosixPath(path).parents]
        nearest = next((place for place in places if place in tree), None)
        orders.add(content(root, sha, nearest).strip() if nearest else "")
    return orders


def earlier_on_branch(root: Path, sha: str, start: str | None, main: str | None) -> list[str]:
    """The commits before sha that its range adds, or that its branch adds to main."""
    parents = git(root, "rev-list", "--parents", "-n", "1", sha).split()[1:]
    if not parents:
        return []
    found: list[str] = []
    for base in (start, main):
        if base or not start:
            limit = [f"^{base}"] if base else []
            found += git(root, "rev-list", "--no-merges", parents[0], *limit).split()
    return list(dict.fromkeys(found))


def refusal(root: Path, sha: str, value: str, changed: list[Pair],
            has_acceptance_tests: Callable[[], bool]) -> tuple[str | None, list[str]]:
    """Why a commit is not what its exemption covers, or None; and what the review
    should look at when it is."""
    if value == "docs":
        outside, _ = not_covered(root, sha, changed, is_prose, values=False)
        return (f"it covers prose and comments, and the commit changes {listed(outside)}"
                if outside else None), []
    if value == "config":
        outside, inside = not_covered(
            root, sha, changed, lambda path: is_prose(path) or is_configuration(path), values=True)
        return (f"it covers a configuration value, and the commit changes {listed(outside)}"
                if outside else None), [f"changes a value in {path}" for path in inside]
    if value == "generated":
        # A deleted file is judged by what it was.
        files = {after or before or "": sha if after else f"{sha}^" for before, after in changed}
        generated = {path for path, revision in files.items()
                     if is_generated(root, revision, path)}
        by_hand = [path for path in files if path not in generated
                   and not is_prose(path) and not is_configuration(path)
                   and PurePosixPath(path).suffix.lower() not in SOURCES]
        if by_hand:
            return f"nothing marks {listed(by_hand)} as generated", []
        return (None if generated else "the commit changes no file marked as generated"), []
    orders = test_orders(root, sha, changed)
    if orders - {"tests-first"}:
        return f"it applies only where {TEST_ORDER} records tests-first", []
    if not has_acceptance_tests():
        return ("no test commit before it on its branch adds a test that can prove a "
                "behaviour"), []
    return None, []


def listed(paths: list[str]) -> str:
    return ", ".join(paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")
