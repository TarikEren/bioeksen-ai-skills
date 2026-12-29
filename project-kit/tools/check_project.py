#!/usr/bin/env python3
"""Scan the tests a change touches, and check each service's specification.

    python check_project.py --range A..B [--specs DIR]

It runs in CI the two checks that would otherwise rest on whoever ran the
stage remembering them:

- sds-testing's scan, over each test file the range adds or changes: a skipped,
  focused or assertion-free test fails. An old file fails only once touched.
- sds-planning's check of the specification, and of what the tests cite. Every
  criterion cited must exist, and every criterion of the stages before the
  stage plan's own must have a test. The current stage is not held to that, since
  its tests are still being written: its exit check is check_specs.py --results.

A service with no specification yet, or only the skeleton, is reported as not
checked and does not fail. A project that keeps its specification elsewhere
gives the place as --specs, from the service's directory. It exits 0 when
nothing failed and 1 otherwise.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from change_id import repo_root
from check_tests import is_test, read_patterns
from units import not_an_option

SKILLS = Path(__file__).resolve().parents[2] / "plugins" / "bioeksen-sds" / "skills"
sys.path[:0] = [str(SKILLS / skill / "scripts")
                for skill in ("sds-testing", "sds-planning", "sds-project")]

from check_specs import Specification  # noqa: E402 - the paths above have to be set first
from scan_tests import EXPECTED_TO_FAIL, READABLE, read_tests  # noqa: E402
from set_up_docs import DOCUMENTS  # noqa: E402

SOFTWARE_ID = ".bioeksen/software-id"
STAGE = re.compile(r"^# Stage ([\w.]+)", re.M)
SKELETON = "{Product}"


def listed(root: Path, *args: str) -> list[str]:
    output = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                            encoding="utf-8", check=True).stdout
    return [path for path in output.split("\0") if path]


def scan(root: Path, revisions: str, patterns: list[str]) -> list[str]:
    """Each test that proves nothing, in the test files the range adds or changes."""
    found = []
    # From the merge base, so that what main gained since is not taken for the change's.
    start, _, end = revisions.partition("..")
    for name in listed(root, "diff", "--name-only", "-z", "--diff-filter=d", f"{start}...{end}"):
        path = root / name
        if not is_test(name, patterns) or path.suffix.lower() not in READABLE or not path.is_file():
            continue
        for test in read_tests(path.read_text(encoding="utf-8", errors="replace"), name):
            if test.why and test.why != EXPECTED_TO_FAIL:
                found.append(f'{name}:{test.line}: "{test.title}" {test.why}')
            if test.focused:
                found.append(f'{name}:{test.line}: "{test.title}" is focused with .only')
    return found


def services(tracked: list[str]) -> list[str]:
    """Each service's directory: every release unit's in a monorepo, else the root."""
    units = [path.removesuffix(f"/{SOFTWARE_ID}") for path in tracked
             if path.endswith(f"/{SOFTWARE_ID}")]
    return units or ["."]


def check_specification(root: Path, service: str, tests: list[Path],
                        place: str | None) -> tuple[list[str], str]:
    """The defects of one service's specification and citations, and a line saying
    what was checked."""
    home = root / service
    specs = home / place if place else (home / DOCUMENTS["specification"].files[0]).parent
    where = specs.relative_to(root)
    readme = specs / "README.md"
    if not readme.is_file() or SKELETON in readme.read_text(encoding="utf-8", errors="replace"):
        return [], f"NOT CHECKED - {where} holds no specification yet"
    spec = Specification(specs)
    reason = spec.load()
    if reason:
        return [reason], f"{where} could not be read"
    spec.check()
    plan = home / DOCUMENTS["stage-plan"].files[0]
    stage = STAGE.search(plan.read_text(encoding="utf-8", errors="replace")
                         ) if plan.is_file() else None
    through = spec.stages.index(stage[1]) - 1 if stage and stage[1] in spec.stages else -1
    spec.check_citations(tests, through)
    summary = f"{where}: {len(spec.items)} items checked"
    if through >= 0:
        summary += f", every criterion due by {spec.stages[through]} included"
    if spec.unjudged:
        summary += (f"; {len(spec.unjudged)} criteria are cited only in tests this cannot read, "
                    "and are for check_specs.py --results to judge")
    return [f"{where}/{finding}" if not finding.startswith(str(root)) else
            finding.removeprefix(f"{root}/") for finding in spec.findings], summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan the tests a change touches, and check "
                                                 "each service's specification.")
    parser.add_argument("--range", required=True, type=not_an_option, metavar="A..B",
                        help="the range whose test files to scan")
    parser.add_argument("--specs", help="where a service keeps its specification, when its "
                                        "conventions name another place")
    parser.add_argument("--root", type=Path,
                        help="repository root (default: the enclosing git repository)")
    args = parser.parse_args(argv)
    root = (args.root or repo_root(Path.cwd())).resolve()
    patterns = read_patterns(root)
    tracked = listed(root, "ls-files", "-z")
    failures = scan(root, args.range, patterns)
    for service in services(tracked):
        prefix = "" if service == "." else f"{service}/"
        tests = [root / name for name in tracked
                 if name.startswith(prefix) and is_test(name, patterns) and (root / name).is_file()]
        found, summary = check_specification(root, service, tests, args.specs)
        failures += found
        print(summary)
    for failure in failures:
        print(failure)
    print(f"{'FAIL' if failures else 'OK'} - {len(failures)} problems in the tests of "
          f"{args.range} and the specifications")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
