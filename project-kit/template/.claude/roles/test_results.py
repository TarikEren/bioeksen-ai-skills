#!/usr/bin/env python3
"""Run the tests and print only what a role may see of them, per sds-testing.

    python test_results.py --view developer|tester [TIER ...] [--grep PATTERN]

Each tier of roles.json beside this file has a command that runs it, the report
that command writes (Jest's or Vitest's JSON, or JUnit XML), and the option its
runner takes a title filter with. What the runner prints is kept back.

A developer sees each acceptance test's title and status and, for a failure, its
kind: not implemented, wrong result, error or timeout. They see the messages of
their own tests, which are those outside roles.json's acceptance paths. A test
whose file cannot be told is treated as an acceptance test. A tester sees every
message.

The project's script gives --view, and a second one is refused, so that a role
cannot add its own. It exits 0 when every test passed, 1 when one failed or a
file did not load, and 2 when a tier did not run or no tier found a test. A
tier without a test yet is said, and fails nothing. Each report is deleted once
read, because it holds what this output leaves out.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import NamedTuple

CONFIGURATION = Path(__file__).resolve().parent / "roles.json"
ROOT = Path(__file__).resolve().parents[2]
COLOUR = re.compile(r"\x1b\[[0-9;]*m")
# The first that matches names the kind; anything else is an error.
KINDS = (
    ("not implemented", re.compile(r"not[ -]?implemented|\bSYS-5000\b", re.I)),
    ("timeout", re.compile(r"\btimed out\b|\btime-?out\b", re.I)),
    ("wrong result", re.compile(r"\bexpect(?:ed)?\b|\bassert(?:ion)?(?:error)?\b", re.I)),
)


class Outcome(NamedTuple):
    title: str        # empty when a whole file did not load
    status: str       # PASS, FAIL or SKIP
    message: str
    files: tuple[str, ...]


def kind(message: str) -> str:
    return next((name for name, pattern in KINDS if pattern.search(message)), "error")


def read_jest(report: dict) -> list[Outcome]:
    found = []
    for suite in report["testResults"]:
        files = (suite.get("name", ""),)
        if suite.get("status") == "failed" and not suite["assertionResults"]:
            found.append(Outcome("", "FAIL", suite.get("message", ""), files))
        for test in suite["assertionResults"]:
            status = {"passed": "PASS", "failed": "FAIL"}.get(test["status"], "SKIP")
            found.append(Outcome(test["title"], status,
                                 "\n".join(test.get("failureMessages") or []), files))
    return found


def read_junit(text: str) -> list[Outcome]:
    found = []
    for suite in ElementTree.fromstring(text).iter("testsuite"):
        for case in suite.findall("testcase"):
            problem = case.find("failure")
            problem = case.find("error") if problem is None else problem
            status = ("FAIL" if problem is not None else
                      "SKIP" if case.find("skipped") is not None else "PASS")
            message = "" if problem is None else "\n".join(
                filter(None, (problem.get("message"), problem.text)))
            files = tuple(filter(None, (case.get("file"), suite.get("file"), case.get("classname"))))
            found.append(Outcome(case.get("name", ""), status, message, files))
    return found


def is_own(outcome: Outcome, acceptance: list[str]) -> bool:
    """Whether a test is the developer's: its file is known, and no acceptance path holds it."""
    for name in outcome.files:
        path = (ROOT / name).resolve()
        if path.is_file() and path.is_relative_to(ROOT):
            relative = path.relative_to(ROOT).as_posix()
            return not any(fnmatch.fnmatchcase(relative, form)
                           for pattern in acceptance for form in (pattern, f"*/{pattern}"))
    return False


def run_tier(tier: dict, grep: str | None) -> tuple[list[Outcome], int]:
    """Each test's outcome, and the runner's own status. Raises when it did not run."""
    report = ROOT / tier["report"]
    report.unlink(missing_ok=True)  # an old report is not this run's
    command = [*tier["command"], *([tier["filter"], grep] if grep else [])]
    status = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    if not report.is_file():
        raise ValueError("its runner wrote no report")
    text = report.read_text(encoding="utf-8", errors="replace")
    report.unlink()  # it holds what this output leaves out
    outcomes = read_junit(text) if text.lstrip().startswith("<") else read_jest(json.loads(text))
    return outcomes, status


def show(tier: str, outcome: Outcome, whole: bool) -> None:
    title = outcome.title or "a test file did not load"
    if outcome.status != "FAIL":
        print(f"{outcome.status} {tier} {title}")
        return
    if whole:
        print(f"FAIL {tier} {title}")
        print("\n".join(f"    {line}" for line in COLOUR.sub("", outcome.message).splitlines()))
        return
    print(f"FAIL {tier} {title}" + (f" - {kind(outcome.message)}" if outcome.title else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the tests, and print what a role may see.",
                                     allow_abbrev=False)
    parser.add_argument("--view", action="append", choices=("developer", "tester"), required=True)
    parser.add_argument("--grep", help="run only the tests whose title matches")
    parser.add_argument("tiers", nargs="*", help="the tiers to run (default: all)")
    args = parser.parse_args()
    if len(args.view) > 1:
        parser.error("--view is the project's to give, once")
    configuration = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    tiers = configuration["tiers"]
    unknown = [name for name in args.tiers if name not in tiers]
    if unknown or not tiers:
        print(f"NOT RUN - {', '.join(unknown) or 'any tier'} is not in {CONFIGURATION.name}")
        return 2
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    not_run, broken = [], []
    for name in args.tiers or tiers:
        try:
            outcomes, status = run_tier(tiers[name], args.grep)
        except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError) as error:
            reason = str(error) if type(error) is ValueError else type(error).__name__
            print(f"NOT RUN {name}: {reason}")
            not_run.append(name)
            continue
        if not outcomes:
            print(f"NO TEST {name}")
            continue
        for outcome in outcomes:
            counts[outcome.status] += 1
            show(name, outcome, args.view[0] == "tester"
                 or is_own(outcome, configuration["acceptance"]))
        if status and not any(outcome.status == "FAIL" for outcome in outcomes):
            print(f"FAIL {name}: its runner failed, though no test did")
            broken.append(name)
    print(f"{counts['PASS']} passed, {counts['FAIL']} failed, {counts['SKIP']} skipped"
          + (f", not run: {', '.join(not_run)}" if not_run else ""))
    if not any(counts.values()):
        print("NOT RUN - no tier found a test")
        return 2
    return 2 if not_run else 1 if counts["FAIL"] or broken else 0


if __name__ == "__main__":
    sys.exit(main())
