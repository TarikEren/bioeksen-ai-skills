#!/usr/bin/env python3
"""Run the tests and print only what a role may see of them, per sds-testing.

    python test_results.py --view developer|tester [TIER ...] [--grep PATTERN]
                                                       [--failures] [--keep]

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

A filter that names a criterion shows that criterion's tests alone: a runner
matches WID-1.AC1 in WID-1.AC10 too. When no test ran for it, the tier has no
result. --failures leaves out the tests that passed or
were skipped, whose count is still printed. --keep writes each tier's titles and
statuses, without a message, to .sds-results/TIER.xml, which check_specs.py takes
as --results, and removes what an earlier run left there. It needs every test of a
tier, so no --grep, and writes nothing for a tier whose runner failed though no
test did.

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
from typing import Callable, NamedTuple

CONFIGURATION = Path(__file__).resolve().parent / "roles.json"
ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / ".sds-results"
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


# A criterion's id in a filter, whose dot may be escaped.
CRITERION = re.compile(r"\b([A-Z][A-Z0-9]*)-(\d+)(?:\\?\.AC(\d+))?")
WHOLE = r"(?!\d)"  # what follows an id that is not the start of a longer one


class Outcome(NamedTuple):
    title: str        # empty when a whole file did not load
    status: str       # PASS, FAIL or SKIP
    message: str
    files: tuple[str, ...]
    full: str = ""    # the title with its groups', which a filter may match
    group: str = ""   # the class or the module a JUnit report names, for check_specs.py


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


def is_file(name: str) -> bool:
    """Whether a name in a report is a file of the project. A title is often too long
    to be one, which the system answers with an error."""
    try:
        return (ROOT / name).is_file()
    except (OSError, ValueError):
        return False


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
            if title and is_file(title):  # Node names a file as a test of its own
                if status == "FAIL":
                    found.append(Outcome("", status, message, (title,)))
                continue
            found.append(Outcome(title, status, message, files,
                                 f"{groups} {title}\n{case.get('classname', '')} {title}",
                                 case.get("classname", "")))

    read(ElementTree.fromstring(text), "")
    return found


def keyword_filter(grep: str, whole: bool) -> Callable[[str], bool] | None:
    """pytest's -k: words a name holds, joined by and, or, not and brackets."""
    words = re.findall(r"[()]|[^\s()]+", grep)
    patterns = {}
    for word in words:
        if word not in ("and", "or", "not", "(", ")"):
            ids = [match.end() for match in CRITERION.finditer(word)]
            ending = WHOLE if whole and ids and ids[-1] == len(word) else ""
            patterns[word] = re.compile(re.escape(word) + ending, re.I)

    def matches(title: str) -> bool:
        # Only the words above and True or False are ever evaluated.
        return bool(eval(" ".join(str(bool(patterns[word].search(title))) if word in patterns
                                  else word for word in words), {"__builtins__": {}}))

    try:
        matches("")
    except (SyntaxError, TypeError):
        return None
    return matches


def title_filter(grep: str, tier: dict, whole: bool) -> Callable[[str], bool] | None:
    """Whether a filter matches a title, as its runner reads it, or None when this
    cannot tell. With whole, an id does not match a longer one it starts."""
    if tier["filter"] == "-k":
        return keyword_filter(grep, whole)
    try:
        pattern = re.compile(whole_ids(grep) if whole else grep, re.I)
    except re.error:
        return None  # a runner's own syntax
    return lambda title: bool(pattern.search(title))


def filtered(outcomes: list[Outcome], grep: str, tier: dict) -> tuple[list[Outcome], bool]:
    """The outcomes a filter asked for, and whether the runner ignored it. Without the
    tests that a runner took for another criterion, whose number the asked one starts."""
    loose, exact = title_filter(grep, tier, False), title_filter(grep, tier, True)
    if not loose or not exact:
        return outcomes, False
    asked = [outcome for outcome in outcomes if not outcome.title or exact(outcome.full)
             or (outcome.status != "SKIP" and not loose(outcome.full))]
    return asked, any(outcome.title and outcome.status != "SKIP" and not loose(outcome.full)
                      for outcome in outcomes)


def is_own(outcome: Outcome, acceptance: list[str]) -> bool:
    """Whether a test is the developer's: its file is known, and no acceptance path holds it."""
    for name in outcome.files:
        path = ROOT / name
        if is_file(name) and (path := path.resolve()).is_relative_to(ROOT):
            relative = path.relative_to(ROOT).as_posix()
            return not any(fnmatch.fnmatchcase(relative, form)
                           for pattern in acceptance for form in (pattern, f"*/{pattern}"))
    return False


def whole_ids(grep: str) -> str:
    """The filter, whose ids that end there do not match a longer one."""
    return CRITERION.sub(lambda match: match[0] + (
        WHOLE if match.end() == len(grep) or grep[match.end()] in "|):_$ " else ""), grep)


def keep(tier: str, outcomes: list[Outcome]) -> None:
    """Write a tier's titles and statuses as JUnit XML. No message is written, so the
    file holds nothing a role may not see."""
    KEPT.mkdir(exist_ok=True)
    (KEPT / ".gitignore").write_text("*\n", encoding="utf-8")
    suite = ElementTree.Element("testsuite", name=tier)
    for outcome in outcomes:
        case = ElementTree.SubElement(suite, "testcase",
                                      name=outcome.title or "a test file did not load",
                                      classname=outcome.group)
        if outcome.status != "PASS":
            ElementTree.SubElement(case, "failure" if outcome.status == "FAIL" else "skipped")
    ElementTree.ElementTree(suite).write(KEPT / f"{tier}.xml", encoding="utf-8")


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
    parser.add_argument("--failures", action="store_true",
                        help="leave out the tests that passed or were skipped")
    parser.add_argument("--keep", action="store_true",
                        help="write each tier's titles and statuses to .sds-results")
    parser.add_argument("tiers", nargs="*", help="the tiers to run (default: all)")
    args = parser.parse_args()
    if len(args.view) > 1:
        parser.error("--view is the project's to give, once")
    if args.keep and args.grep:
        parser.error("--keep needs every test of a tier, so it takes no --grep")
    if args.grep and args.grep.startswith("-"):
        parser.error("--grep takes a title, and no option of the runner")
    configuration = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    tiers = configuration["tiers"]
    unknown = [name for name in args.tiers if name not in tiers]
    if unknown or not tiers:
        print(f"NOT RUN - {', '.join(unknown) or 'any tier'} is not in {CONFIGURATION.name}")
        return 2
    for old in KEPT.glob("*.xml") if args.keep else ():
        old.unlink()  # an earlier run's is not this one's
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
        failed = any(outcome.status == "FAIL" for outcome in outcomes)
        found_none = not outcomes
        if status and outcomes and not failed:  # with no test at all, a runner may fail for that
            broken.append(name)
        was_ignored = False
        if args.grep:
            ran = [outcome for outcome in outcomes if outcome.status != "SKIP"]
            outcomes, was_ignored = filtered(outcomes, args.grep, tiers[name])
            left_out = [outcome for outcome in ran if outcome not in outcomes]
            if left_out:
                print(f"LEFT OUT {name}: {len(left_out)} test{'s' * (len(left_out) > 1)} of a "
                      f"longer id, {sum(each.status == 'FAIL' for each in left_out)} failed")
            if all(outcome.status == "SKIP" for outcome in outcomes):
                outcomes = []  # a runner reports the tests a filter passed over as skipped
        if args.keep and (failed or not status):
            keep(name, outcomes)
        if name in broken:
            print(f"FAIL {name}: its runner failed, though no test did")
        if not outcomes:
            print(f"NO TEST {name}" + (": its runner failed too. That is usual for an empty tier, and "
                                       "otherwise it broke before its first test"
                                       if status and found_none and not args.grep else ""))
            continue
        if was_ignored:
            print(f"NOT FILTERED {name}: its runner ran tests the pattern does not match. Its "
                  'command in roles.json may need "{filter}" before its files')
        for outcome in outcomes:
            counts[outcome.status] += 1
            if outcome.status == "FAIL" or not args.failures:
                show(name, outcome, args.view[0] == "tester"
                     or is_own(outcome, configuration["acceptance"]))
    print(f"{counts['PASS']} passed, {counts['FAIL']} failed, {counts['SKIP']} skipped"
          + (f", not run: {', '.join(not_run)}" if not_run else ""))
    if not any(counts.values()):
        print("NOT RUN - no tier found a test")
        return 2
    return 2 if not_run else 1 if counts["FAIL"] or broken else 0


if __name__ == "__main__":
    sys.exit(main())
