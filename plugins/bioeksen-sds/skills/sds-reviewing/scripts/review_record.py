#!/usr/bin/env python3
"""Keep a review record's ids and proofs, and say what in it blocks a stage.

    python review_record.py new --record RECORD
    python review_record.py close --record RECORD REVIEW
    python review_record.py fingerprint --specs SPECS --criterion WID-20.AC2 FILE ...
    python review_record.py check --specs SPECS --record RECORD ... 
                                  [--stage B2 --tests tests e2e]

RECORD is a reviewer's own folder, and SPECS the specification's directory.

new prints an id for a review: six random characters, so that two branches
reviewed at once never take the same one, as two that count would.

close renames a review's file once the README has every finding in it as Fixed,
and updates the record's links to it.

fingerprint prints a proofs row's **Holds while** cell: the criterion and each
file, with a hash of what it says now. A proof is tied to content because a
commit's hash does not survive a rebase. Files are named from the repository's
root.

check reports:
- each proof that no longer holds, because its criterion or a file it names
  changed: that test is proven again;
- each open finding of a blocking severity (Critical and Major, by default);
- an id two findings share, and a finding the README's status table lacks,
  which is what a badly resolved merge leaves;
- with --stage, each criterion due at that stage that has no standing proof, and
  each test citing one that has none: a criterion with two tests needs both
  proven. So --stage needs --tests, the acceptance tests' folders. --accepted
  names the criteria the user let through unproven.

It names each file that cites a due criterion in a language it cannot read,
since it cannot tell whether each test there has a proof. Nor can it tell
whether a test was seen red, or see a file a row does not name.
It exits 0 when it reports nothing, 1 when it reports something, and 2 when it
could not run. It needs only the standard library.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import secrets
import sys
from pathlib import Path
from typing import NamedTuple

SKILLS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILLS / skill / "scripts") for skill in ("sds-testing", "sds-planning")]

from check_specs import (  # noqa: E402 - the paths above have to be set first
    CRITERION, HEADING, ITEM_HEADING, Specification, tables, test_files)
from scan_tests import READABLE, read_tests  # noqa: E402

FINGERPRINT = re.compile(r"`([^`@]+)@([0-9a-f]{10})`")
FINDING = re.compile(r"^### ([A-Z][A-Z0-9]*-[\w-]*\d[\w-]*) ", re.M)
ID = re.compile(r"[A-Z][A-Z0-9]*-[\w-]*\d[\w-]*")
# `DEC-004`, or `DEC-004 to DEC-009`, which cites every decision between the two,
# whatever marks or link stand round each. After a word the second DEC- may be left out;
# after a dash it may not, because `DEC-004 - 120 at most` is no range.
DECISIONS = re.compile(
    r"DEC-(\d{3})(?!\d)(?:[`*_]*(?:\]\([^)\n]*\))?[`*_]*\s*"
    r"(?:\b(?:up\s+to|to|through|until)\b(?:\s+and\s+including\b)?\s*[`*_\[]*(?:DEC-)?"
    r"|(?:[\u2013\u2014-]|\.{2,3}|\u2026)\s*[`*_\[]*DEC-)(\d{3})(?!\d))?")


class Proof(NamedTuple):
    test: str
    where: str
    broken: list[str]  # why it no longer holds


def digest(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").strip().encode("utf-8")).hexdigest()[:10]


def criterion_text(spec: Specification, criterion: str) -> str | None:
    """What a test of the criterion is held to: the criterion, its item's rules, its
    main item's when it is a part, and the decisions they follow. Not the item's
    other criteria, whose changes leave this one's tests as they were."""
    item, _, number = criterion.partition(".AC")
    if item not in spec.items or not number.isdigit() or int(number) not in spec.items[item].criteria:
        return None
    parts: list[str] = []
    for name in filter(None, (spec.main_of(item), item)):
        text = spec.texts[spec.items[name].file]
        heading = next(m for m in ITEM_HEADING.finditer(text) if m.group(1) == name)
        following = HEADING.search(text, heading.end())
        body = text[heading.end():following.start() if following else len(text)]
        criteria = list(CRITERION.finditer(body))
        ends = [match.start() for match in criteria[1:]] + [len(body)]
        parts.append(body[:criteria[0].start()] if criteria else body)
        parts += [body[match.start():end] for match, end in zip(criteria, ends)
                  if name == item and match.group(1) == number]
    cited = set()
    for ends in DECISIONS.findall("\n".join(parts)):
        first, *_, last = sorted(int(end) for end in (ends[0], ends[1] or ends[0]))
        cited |= {f"DEC-{number:03}" for number in range(first, last + 1)}
    for text in spec.texts.values():
        for _, header, rows in tables(text, (0, len(text))):
            if header[:2] == ["ID", "Decision"]:
                parts += [row[1] for _, row in rows if row[0] in cited and len(row) > 1]
    return "\n".join(parts)


def read_proofs(record: Path, spec: Specification, root: Path) -> list[Proof]:
    path = record / "proofs.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    proofs = []
    for _, header, rows in tables(text, (0, len(text))):
        if header[:1] != ["Test"]:
            continue
        for line, row in rows:
            if row[0].startswith("<"):
                continue  # the skeleton's own row
            named = FINGERPRINT.findall(row[-1])
            broken = [] if named else ["its row names no file it holds while unchanged"]
            for name, expected in named:
                if spec.citation.fullmatch(name):
                    now = criterion_text(spec, name)
                else:
                    file = root / name
                    now = (file.read_text(encoding="utf-8", errors="replace")
                           if file.is_file() else None)
                if now is None:
                    broken.append(f"{name} is gone")
                elif digest(now) != expected:
                    broken.append(f"{name} changed")
            proofs.append(Proof(row[0].replace("\\|", "|"), f"{path}:{line}", broken))
    return proofs


def check_findings(record: Path, blocking: list[str]) -> list[str]:
    """What the findings of one record hold up, and where its files disagree."""
    problems = []
    readme = (record / "README.md").read_text(encoding="utf-8")
    listed: set[str] = set()
    for _, header, rows in tables(readme, (0, len(readme))):
        if header[:1] != ["ID"] or "Severity" not in header or "Status" not in header:
            continue
        for line, row in rows:
            found = ID.search(row[0])
            if not found or len(row) < len(header):
                continue
            listed.add(found.group(0))
            severity = row[header.index("Severity")].strip("* ")
            if (row[header.index("Status")].strip("* ").lower().startswith("open")
                    and severity.lower() in blocking):
                problems.append(f"{record / 'README.md'}:{line}: {found.group(0)} is open, and "
                                f"{severity}")
    homes: dict[str, str] = {}
    for path in sorted(record.glob("*review_*.md")):
        for finding in FINDING.findall(path.read_text(encoding="utf-8")):
            if finding in homes:
                problems.append(f"{path}: {finding} is also a finding of {homes[finding]}: "
                                "one id names one finding")
            elif finding not in listed:
                problems.append(f"{path}: {finding} has no row under Status at a glance")
            homes[finding] = path.name
    return problems


def close(record: Path, review: str) -> int:
    """Rename a review whose findings are all fixed, and update the links to it."""
    path = record / f"review_{review}.md"
    if not re.fullmatch(r"\w+", review) or not path.is_file():
        return not_run(f"{record} has no open review {review}")
    readme = (record / "README.md").read_text(encoding="utf-8")
    fixed = set()
    for _, header, rows in tables(readme, (0, len(readme))):
        if header[:1] == ["ID"] and "Status" in header:
            fixed |= {found.group(0) for _, row in rows
                      if len(row) >= len(header) and (found := ID.search(row[0]))
                      and row[header.index("Status")].strip("* ").lower().startswith("fixed")}
    left = [finding for finding in FINDING.findall(path.read_text(encoding="utf-8"))
            if finding not in fixed]
    for finding in left:
        print(f"{path}: {finding} is not Fixed under Status at a glance")
    if left:
        return 1
    link = re.compile(rb"(?<![\w-])" + re.escape(path.name.encode()))
    for file in record.glob("*.md"):
        text = file.read_bytes()
        if link.search(text):
            file.write_bytes(link.sub(b"fixed_" + path.name.encode(), text))
    path.rename(record / f"fixed_{path.name}")
    return 0


def unproven(spec: Specification, stage: int, accepted: list[str], proofs: list[Proof],
             tests: list[Path]) -> tuple[list[str], int, list[Path]]:
    """Each criterion due at a stage, and each test citing one, that no standing
    proof covers; how many tests it read, and the files citing one it could not.
    An earlier stage's criteria were asked for when it ended."""
    standing = {proof.test for proof in proofs if not proof.broken}
    covered = {reference for test in standing for reference in spec.cited_in(test)}
    earlier = set(spec.due(stage - 1)) | set(accepted)
    due = [reference for reference in spec.due(stage) if reference not in earlier]
    problems = [f"{reference} is due at {spec.stages[stage]}, and has no proof that holds"
                for reference in due if reference not in covered]
    count, unread = 0, []
    for path in tests:
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix.lower() not in READABLE:
            if spec.cited_in(text) & set(due):
                unread.append(path)
            continue
        for test in read_tests(text, path.name):
            count += 1
            if spec.cited_in(test.title) & set(due) and test.title not in standing:
                problems.append(f'{path}:{test.line}: "{test.title}" has no proof that holds')
    return problems, count, unread


def not_run(reason: str) -> int:
    print(f"NOT RUN - {reason}")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keep a review record's ids and proofs.")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="print an id for a new review")
    closes = commands.add_parser("close", help="rename a review whose findings are all fixed")
    prints = commands.add_parser("fingerprint", help="print a proof's Holds while cell")
    check = commands.add_parser("check", help="report what blocks a stage")
    for command in (new, closes, prints, check):
        command.add_argument("--root", type=Path, default=Path.cwd(),
                             help="the repository's root (default: the working directory)")
    new.add_argument("--record", type=Path, required=True)
    closes.add_argument("--record", type=Path, required=True)
    closes.add_argument("review", help="the review's id")
    prints.add_argument("--criterion", action="append", required=True)
    prints.add_argument("files", nargs="+")
    for command in (prints, check):
        command.add_argument("--specs", type=Path, required=True)
    check.add_argument("--record", type=Path, nargs="+", required=True)
    check.add_argument("--stage", help="the stage that ends, whose criteria must all be proven")
    check.add_argument("--accepted", nargs="+", default=[], metavar="CRITERION",
                       help="criteria the user accepted without a proof")
    check.add_argument("--tests", type=Path, nargs="+", help="the acceptance tests' folders, which --stage needs")
    check.add_argument("--blocking", nargs="+", default=["Critical", "Major"],
                       help="the severities an open finding blocks at")
    args = parser.parse_args(argv)

    if args.command == "new":
        taken = " ".join(path.name for path in args.record.glob("*review_*.md"))
        review = secrets.token_hex(3)
        while review in taken:
            review = secrets.token_hex(3)
        print(review)
        return 0

    if args.command == "close":
        if not (args.record / "README.md").is_file():
            return not_run(f"{args.record} has no README.md, the record's entry point")
        return close(args.record, args.review)

    spec = Specification(args.specs)
    reason = spec.load()
    if reason:
        return not_run(reason)
    spec.check()
    if args.command == "fingerprint":
        entries = []
        for criterion in args.criterion:
            text = criterion_text(spec, criterion)
            if text is None:
                return not_run(f"{criterion} does not exist")
            entries.append(f"`{criterion}@{digest(text)}`")
        for name in args.files:
            if not (args.root / name).is_file():
                return not_run(f"{name} is not a file under {args.root}")
            text = (args.root / name).read_text(encoding="utf-8", errors="replace")
            entries.append(f"`{name}@{digest(text)}`")
        print(", ".join(entries))
        return 0

    if (args.tests or args.accepted) and not args.stage:
        parser.error("--tests and --accepted need --stage")
    if args.stage and not args.tests:
        parser.error("--stage needs --tests: each test of a criterion needs its own proof")
    for record in args.record:
        if not (record / "README.md").is_file():
            return not_run(f"{record} has no README.md, the record's entry point")
    if args.stage and args.stage not in spec.stages:
        return not_run(f"--stage {args.stage} names no stage of the build order")
    missing = [str(path) for path in args.tests or [] if not path.exists()]
    if missing:
        return not_run(f"{', '.join(missing)} does not exist")
    proofs = [proof for record in args.record for proof in read_proofs(record, spec, args.root)]
    problems = [f'{proof.where}: "{proof.test}" must be proven again: {", ".join(proof.broken)}'
                for proof in proofs if proof.broken]
    blocking = [severity.lower() for severity in args.blocking]
    for record in args.record:
        problems += check_findings(record, blocking)
    for reference in args.accepted:
        print(f"note: {reference} is accepted without a proof")
    if args.stage:
        found, count, unread = unproven(spec, spec.stages.index(args.stage), args.accepted, proofs,
                                        test_files(args.tests))
        if not count and not unread:
            return not_run("--tests holds no acceptance test it can read")
        problems += found
        for path in unread:
            print(f"note: {path} is in a language this cannot read: check that each of its tests "
                  "has a proof")
    for problem in problems:
        print(problem)
    standing = sum(not proof.broken for proof in proofs)
    print(f"{'FAIL' if problems else 'OK'} - {standing} of {len(proofs)} proofs hold, "
          f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
