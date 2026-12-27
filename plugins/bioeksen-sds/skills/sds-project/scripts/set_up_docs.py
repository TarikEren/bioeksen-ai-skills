#!/usr/bin/env python3
"""Create a service's missing documents, each from the skeleton its own skill gives.

    python set_up_docs.py [--path DIR] [--except NAME ...] [NAME ...]

A NAME is a document of the **Documents** table in sds-project/SKILL.md. With
none, it creates what every service has from the start: the specification's
README and each reviewer's record. --except leaves out a document the project
already keeps somewhere else, so that it never gets a second copy.

The files go in the service's directory: the nearest one at or above DIR (the
working directory by default) that holds .bioeksen/software-id, never past the
repository's root. A monorepo's root is no service, and is refused.

An existing file is kept as it is. It exits 0 when every document asked for
exists, and 2 when it could not run and created nothing. It needs only the
standard library, and git to recognise a monorepo's root.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

SKILLS = Path(__file__).resolve().parents[2]
REVIEWS = "docs/review_findings/"


class Document(NamedTuple):
    files: tuple[str, ...]  # What is created, from the service's directory
    source: str             # The skill document holding its skeleton
    heading: str            # The section whose first fenced block is the skeleton
    at_set_up: bool         # Whether every service has it from the start


# The locations are SKILL.md's, in its Documents table; the unit tests hold these to it.
DOCUMENTS = {
    "specification": Document(("docs/specs/README.md",),
                              "sds-planning/references/spec-format.md", "The README", True),
    "questions": Document(("docs/questions.md",),
                          "sds-planning/references/spec-format.md", "The questions file", False),
    "stage-plan": Document(("docs/plans/test_plan.md",),
                           "sds-planning/references/spec-format.md", "The stage plan", False),
    "review-record": Document((f"{REVIEWS}code-reviewer/README.md",
                               f"{REVIEWS}db-reviewer/README.md"),
                              "sds-reviewing/references/record-templates.md",
                              "`<record>/README.md`", True),
}


def skeleton(document: Document) -> str:
    """The first fenced block under the document's heading, in the skill that owns it."""
    text = (SKILLS / document.source).read_text(encoding="utf-8")
    body = re.split(rf"^## {re.escape(document.heading)}$", text, maxsplit=1, flags=re.M)
    block = re.search(r"^(`{3,})markdown\n(.*?)^\1$", body[1], re.M | re.S) if body[1:] else None
    if not block:
        raise ValueError(f"{document.source} has no skeleton under {document.heading!r}")
    return block.group(2)


def service_directory(start: Path) -> Path | None:
    """The nearest directory at or above start holding a software id, never past the root."""
    for folder in (start, *start.parents):
        if (folder / ".bioeksen" / "software-id").is_file():
            return folder
        if (folder / ".git").exists():
            return None
    return None


def units_below(service: Path) -> list[str]:
    """The directories below that hold an id of their own, which make this a monorepo's root."""
    try:
        listed = subprocess.run(
            ["git", "-C", str(service), "ls-files", "-z", "--cached", "--others",
             "--exclude-standard", "--", "*/.bioeksen/software-id"],
            capture_output=True, text=True, encoding="utf-8", check=False)
    except FileNotFoundError:
        return []
    return sorted({path.removesuffix("/.bioeksen/software-id")
                   for path in listed.stdout.split("\0") if path})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a service's missing documents.")
    parser.add_argument("--path", type=Path, default=Path.cwd(),
                        help="the service's directory, or a file or folder in it")
    parser.add_argument("--except", dest="skipped", action="append", default=[], metavar="NAME",
                        help="a document the project keeps elsewhere; may be repeated")
    parser.add_argument("names", nargs="*", help=", ".join(DOCUMENTS))
    args = parser.parse_args(argv)

    unknown = [name for name in (*args.names, *args.skipped) if name not in DOCUMENTS]
    if unknown:
        print(f"NOT RUN - not a document this creates: {', '.join(unknown)}. "
              f"It creates {', '.join(DOCUMENTS)}")
        return 2
    start = args.path.resolve()
    service = service_directory(start.parent if start.is_file() else start)
    if service is None:
        print(f"NOT RUN - no .bioeksen/software-id at or above {start}: "
              "settle the project's facts first")
        return 2
    units = units_below(service)
    if units:
        print(f"NOT RUN - {service} is a monorepo's root: give --path one of {', '.join(units)}")
        return 2

    names = args.names or [name for name, document in DOCUMENTS.items() if document.at_set_up]
    names = [name for name in names if name not in args.skipped]
    try:
        texts = {name: skeleton(DOCUMENTS[name]) for name in names}
    except (OSError, ValueError) as error:
        print(f"NOT RUN - {error}")
        return 2
    for name, text in texts.items():
        for file in DOCUMENTS[name].files:
            path = service / file
            if path.exists():
                print(f"kept {file}")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"created {file}")
    if "review-record" in texts:
        print(f"Check: deny the developers and the tester read access to {REVIEWS}, "
              "before a review is written there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
