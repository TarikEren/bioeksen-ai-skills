#!/usr/bin/env python3
"""Run the tests and print only what a role may see of them, per sds-testing.

    python test_results.py --view developer|tester [TIER ...] [--grep PATTERN]

Each tier of roles.json beside this file has a command that runs it, the report
that command writes (Jest's or Vitest's JSON, or JUnit XML), and the option its
runner takes a title filter with. The filter goes at the command's end, or where
the command has "{filter}", for a runner that takes no option after its files.
What the runner prints is kept back.

A developer sees each acceptance test's title and status and, for a failure, its
kind: not implemented, wrong result, error or timeout. They see the messages of
their own tests, which are those outside roles.json's acceptance paths. A test
whose file cannot be told is treated as an acceptance test. A tester sees every
message. Either way a message is shown without its stack frames, code frames and
file paths, which name the code's side. What an error itself says is kept, and
that can still name something of it.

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
# A stack frame of JavaScript, Java or C#, or a line of a code frame.
FRAME = re.compile(
    r"\s+at (?:.+ \((?:.*:\d+|<anonymous>|native(?: code)?|index \d+)\)|[\w.$<>`\[\]]+\(.*\)"
    r"|(?:async )?\S*[/\\]\S*:\d+|node:\S+|<anonymous>|.+ in .+:line \d+)\s*\{?\s*"
    r"|\s*\u276f .+|\s*\.{3} \d+ more\s*|\S*@\S+:\d+:\d+"
    r"|\s*>?\s*\d+ ?\|.*|\s+\|[\s^~]*")
# Node's own runner wraps the error a test threw in one of its own, and lists its details.
NODE_CAUSE = re.compile(r"^  cause: ((?!').*?)(?:\n\}\s*)?\Z", re.M | re.S)
NODE_INLINE = re.compile(r"\[?Error(?: \[ERR_TEST_FAILURE\])?: (.*?)\]? \{\s+code: 'ERR_TEST_FAILURE'.*", re.S)
NODE_DETAILS = re.compile(r"^(\s+at .*) \{\n(.*?)(?:\n\}\s*)?\Z", re.M | re.S)
NODE_DETAIL = re.compile(r"^  (?:generatedMessage: \w+|operator: '[^']*'|diff: '\w+'"
                         r"|code: 'ERR_ASSERTION'),?\n?", re.M)
PYTEST = re.compile(r"E(?! *\+  (?:where|and) )(?: {2,}|$)")
PATH = re.compile(r"[\w@.~$\\/:\[\]-]*[/\\:][\w@.~$\\/:\[\]-]*")
SOURCE = re.compile(r"\.(?:[cm]?[jt]sx?|py|java|kt|cs|go|rb|php)$")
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
    full: str = ""    # the title with its groups', which a filter may match


def kind(message: str) -> str:
    return next((name for name, pattern in KINDS if pattern.search(message)), "error")


def hide_path(match: re.Match) -> str:
    word = match.group(0)
    path = re.sub(r"(?::\d+)+:?$", "", word).replace("\\", "/")
    first, _, rest = path.partition("/")
    if "://" in word and not word.startswith("file:"):
        return word
    if (path.startswith((ROOT.as_posix(), "./", "../", "file:")) or SOURCE.search(path)
            or (first and rest and (ROOT / first).is_dir())):
        return "<file>"
    return word


def unwrap(message: str) -> str:
    """The error a test threw, out of what Node's own runner reports it in."""
    if "'ERR_TEST_FAILURE'" not in message:
        return message
    cause = NODE_CAUSE.search(message)
    if not cause:
        inline = NODE_INLINE.search(message)
        return inline.group(1) if inline else message
    error = cause.group(1).replace("\n  ", "\n").replace(" [ERR_ASSERTION]: ", ": ", 1)
    return NODE_DETAILS.sub(lambda found: f"{found[1]}\n{NODE_DETAIL.sub('', found[2])}", error)


def clean(message: str) -> str:
    """A failure message without its stack, its code frames and its paths."""
    lines = unwrap(COLOUR.sub("", message)).splitlines()
    if any(PYTEST.match(line) for line in lines):  # the rest is the test's source
        lines = [line[1:].strip() for line in lines if PYTEST.match(line)]
    kept, in_traceback = [], False
    for line in lines:
        if line.startswith("Traceback (most recent call last)"):
            in_traceback = True
        elif in_traceback and (not line.strip() or line[0].isspace()):
            continue
        elif not FRAME.fullmatch(line):
            in_traceback = False
            kept.append(PATH.sub(hide_path, line))
    return re.sub(r"\n\s*\n+", "\n\n", "\n".join(kept)).rstrip()


def read_jest(report: dict) -> list[Outcome]:
    found = []
    for suite in report["testResults"]:
        files = (suite.get("name", ""),)
        if suite.get("status") == "failed" and not suite["assertionResults"]:
            found.append(Outcome("", "FAIL", suite.get("message", ""), files))
        for test in suite["assertionResults"]:
            status = {"passed": "PASS", "failed": "FAIL"}.get(test["status"], "SKIP")
            found.append(Outcome(test["title"], status,
                                 "\n".join(test.get("failureMessages") or []), files,
                                 test.get("fullName") or test["title"]))
    return found


def read_junit(text: str) -> list[Outcome]:
    found = []

    def read(suite: ElementTree.Element, groups: str) -> None:
        """A suite's tests, and its suites': Node's runner puts a test in no suite."""
        for inner in suite.findall("testsuite"):
            read(inner, f"{groups} {inner.get('name', '')}")
        for case in suite.findall("testcase"):
            problem = case.find("failure")
            problem = case.find("error") if problem is None else problem
            status = ("FAIL" if problem is not None else
                      "SKIP" if case.find("skipped") is not None else "PASS")
            message = "" if problem is None else "\n".join(
                filter(None, (problem.get("message"), problem.text)))
            files = tuple(filter(None, (case.get("file"), suite.get("file"), case.get("classname"))))
            title = case.get("name", "")
            if title and (ROOT / title).is_file():  # Node names a file as a test of its own
                if status == "FAIL":
                    found.append(Outcome("", status, message, (title,)))
                continue
            found.append(Outcome(title, status, message, files,
                                 f"{groups} {title}\n{case.get('classname', '')} {title}"))

    read(ElementTree.fromstring(text), "")
    return found


def ignored(outcomes: list[Outcome], grep: str) -> bool:
    """Whether a test ran that the filter does not match, so far as this can tell."""
    try:
        pattern = re.compile(grep, re.I)
    except re.error:
        return False  # a runner's own syntax
    return any(outcome.title and outcome.status != "SKIP" and not pattern.search(outcome.full)
               for outcome in outcomes)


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
    report.parent.mkdir(parents=True, exist_ok=True)  # git keeps no empty folder, and Node makes none
    title = [tier["filter"], grep] if grep else []
    command = list(tier["command"])
    at = command.index("{filter}") if "{filter}" in command else len(command)
    command[at:at + 1] = title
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
        print("\n".join(f"    {line}" for line in clean(outcome.message).splitlines()))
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
        if args.grep and ignored(outcomes, args.grep):
            print(f"NOT FILTERED {name}: its runner ran tests the pattern does not match. Its "
                  'command in roles.json may need "{filter}" before its files')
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
