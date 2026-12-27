#!/usr/bin/env python3
"""Find the tests that cannot prove anything, by reading their source.

    python scan_tests.py PATH [PATH ...]

It reads JavaScript and TypeScript tests written with it() or test(), as Jest,
Vitest and Playwright take them, and Python tests named test_..., as pytest and
unittest take them. It reports each one that:

- is skipped: .skip, .todo, .fixme, xit, a skipped describe, or test.skip()
  called with no condition in its body; in Python, a skip mark or decorator on
  the test, its class or its module, or a skip as a statement of its body;
- has no assertion: nothing in its body calls a function named expect... or
  assert..., so a project's own assertion helpers take one of those names. In
  Python, an assert statement, pytest.raises() and a function of the same file
  that asserts count too;
- asserts only in a catch block, a .catch() or an except, which nothing runs
  when nothing is thrown, unless the test fails there: a throw, a fail() or an
  assertion in the try, an else that asserts, or expect.assertions(n);
- asserts only on literals, as expect(true).toBe(true) and assert True do;
- is focused with .only, which keeps every other test from running.

A test marked expected to fail is a known defect, and is not reported. A test
whose body is a function defined elsewhere is not judged. A Python test's title
is its docstring, or its name when it has none.

A clean scan is not evidence that a test proves its rule. That takes breaking
the rule, per **A test that cannot fail proves nothing** in
sds-testing/SKILL.md. This finds only what no broken rule is needed to see.

sds-planning's check_specs.py and the project kit's check_tests.py read tests
through this file, so all three agree on which tests count. It needs only the
standard library. It exits 0 when no test is reported, 1 when one is, and 2
when a path does not exist or holds no test it can read.
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
import unittest
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sds-project" / "scripts"))

from check_comments import (  # noqa: E402 - the path above has to be set first
    C_LIKE, NAMES, SKIPPED_DIRS, SUFFIXES, Syntax)

READABLE = {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".py"}
# A project's own helper may act on the literals it is given; unittest's own only compare them.
UNITTEST_ASSERTIONS = {name for name in dir(unittest.TestCase) if name.startswith("assert")}
PYTEST_ASSERTIONS = {"pytest.raises", "pytest.warns", "pytest.deprecated_call", "pytest.fail"}
EXPECTED_TO_FAIL = "is expected to fail"
CALL = re.compile(r"(?<![\w.$])(it|test|describe|suite|xit|xtest|xdescribe|fit|fdescribe)"
                  r"(?=\s*[.(`])")
MODIFIER = re.compile(r"\s*\.\s*(\w+)")
# A modifier that takes arguments of its own before the title's call.
TAKES_ARGUMENTS = {"each", "for", "skipIf", "runIf", "extend"}
SKIPS = {"skip", "todo", "fixme"}
FAILS = {"failing", "fails", "fail"}
IN_BODY = re.compile(r"(?<![\w.$])(?:it|test)\.(skip|fixme|fail)\(\s*\)")
ASSERTION = re.compile(r"\b(?:expect(?!\s*\.)|(?<!expect\.)assert)\w*(?:\s*\.\s*\w+)*\s*(?:<[^()]*>)?\s*\("
                       r"|\bexpect\s*\.\s*(?:soft|poll|unreachable|fail)\s*\(")
LITERAL = re.compile(r"(?<![\w.$])expect\(\s*(?:true|false|null|undefined|-?\d[\d._]*"
                     r"|([\"'`])\s*\1)\s*\)")
MUST_ASSERT = re.compile(r"\bexpect\s*\.\s*(?:assertions|hasAssertions)\s*\(")
MUST_THROW = re.compile(r"\bthrow\b|\bfail\s*\(")
TRY = re.compile(r"(?<![\w.$])try\s*(?=\{)")
CATCH = re.compile(r"\s*catch\s*(?:\([^{]*\)\s*)?(?=\{)")
CAUGHT = re.compile(r"\.\s*catch\s*(?=\()")
IN_CATCH = "asserts only in a catch, which passes when nothing is thrown"
FUNCTION = re.compile(r"=>|\bfunction\b")
# What a / follows when it opens a pattern rather than divides.
BEFORE_PATTERN = re.compile(r"(?:^|[(,=:\[!&|?{};>+]|\breturn)\s*$")
PAIRS = {"(": ")", "[": "]", "{": "}"}


class Test(NamedTuple):
    title: str
    line: int
    start: int           # the span of the whole call in the source
    end: int
    focused: bool
    why: str | None      # why it proves nothing; None when nothing shows that
    # In Python, the module and class, and the function: a report names no docstring.
    runner: tuple[str, str] | None = None


def syntax_of(path: str) -> Syntax | None:
    """The comment syntax of a file, by its name; None for an unknown language."""
    name = path.rsplit("/", 1)[-1]
    return NAMES.get(name) or SUFFIXES.get(Path(name).suffix.lower())


def blank(text: str, syntax: Syntax = C_LIKE) -> tuple[str, str]:
    """The text without its comments, and without its comments or its strings'
    contents. Each keeps the text's length and lines, with spaces in the gaps."""
    bare, code = list(text), list(text)

    def clear(start: int, end: int, *targets: list[str]) -> None:
        for position in range(start, end):
            if text[position] != "\n":
                for target in targets:
                    target[position] = " "

    def string(start: int, quote: str) -> int:
        """Blank a string's contents from after its opening quote; its end."""
        i = start
        while i < len(text) and not text.startswith(quote, i):
            if text[i] == "\n" and len(quote) == 1 and quote != "`":
                break
            if quote == "`" and text.startswith("${", i):
                clear(i, i + 2, code)
                i = read(i + 2, nested=True)
                clear(i - 1, i, code)
                continue
            step = 2 if text[i] == "\\" else 1
            clear(i, min(i + step, len(text)), code)
            i += step
        return min(i + len(quote), len(text))

    def read(i: int, nested: bool = False) -> int:
        """Read code from i; when nested in a template string, to its closing brace."""
        depth = 0
        while i < len(text):
            if syntax.block and text.startswith(syntax.block[0], i):
                end = text.find(syntax.block[1], i + len(syntax.block[0]))
                end = len(text) if end < 0 else end + len(syntax.block[1])
                clear(i, end, bare, code)
                i = end
                continue
            marker = next((m for m in syntax.line if text.startswith(m, i)), None)
            if marker and not (syntax.hash_needs_space and i and not text[i - 1].isspace()):
                end = text.find("\n", i)
                end = len(text) if end < 0 else end
                clear(i, end, bare, code)
                i = end
                continue
            quote = next((q for q in syntax.quotes if text.startswith(q, i)), None)
            if quote:
                i = string(i + len(quote), quote)
                continue
            if syntax is C_LIKE and text[i] == "/" and BEFORE_PATTERN.search(
                    "".join(code[max(0, i - 20):i])):
                pattern = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/").match(text, i)
                if pattern:
                    clear(i + 1, pattern.end() - 1, code)
                    i = pattern.end()
                    continue
            if nested and text[i] == "{":
                depth += 1
            elif nested and text[i] == "}":
                if not depth:
                    return i + 1
                depth -= 1
            i += 1
        return i

    read(0)
    return "".join(bare), "".join(code)


def closing(code: str, start: int) -> int | None:
    """The position after the bracket that closes the one at start."""
    stack = []
    for position in range(start, len(code)):
        character = code[position]
        if character in PAIRS:
            stack.append(PAIRS[character])
        elif character in PAIRS.values():
            if not stack or stack.pop() != character:
                return None
            if not stack:
                return position + 1
    return None


def skip_arguments(code: str, position: int) -> int | None:
    """The position after a modifier's own arguments: (…), or a `…` table."""
    position += len(code[position:]) - len(code[position:].lstrip())
    if code.startswith("`", position):
        end = code.find("`", position + 1)
        return end + 1 if end > 0 else None
    return closing(code, position) if code.startswith("(", position) else None


def only_in_catch(code: str) -> bool:
    """Whether each assertion waits for something to be thrown, and nothing says it must be."""
    if MUST_ASSERT.search(code):
        return False
    waiting = []
    for match in TRY.finditer(code):
        end = closing(code, match.end())
        caught = CATCH.match(code, end) if end else None
        if caught and not MUST_THROW.search(code[match.end():end]):
            waiting.append((caught.end(), closing(code, caught.end()) or caught.end()))
    if not MUST_THROW.search(code):
        waiting += [(match.end(), closing(code, match.end()) or match.end())
                    for match in CAUGHT.finditer(code)]
    return all(any(start <= found.start() < end for start, end in waiting)
               for found in ASSERTION.finditer(code))


def judge(code: str, modifiers: set[str], in_skipped: bool) -> str | None:
    """Why a test proves nothing, from its call's code; None when nothing shows it."""
    in_body = set(IN_BODY.findall(code))
    if in_skipped or (modifiers | in_body) & SKIPS:
        return "is skipped"
    if FUNCTION.search(code):
        assertions = len(ASSERTION.findall(code))
        if not assertions:
            return "has no assertion"
        if len(LITERAL.findall(code)) == assertions:
            return "asserts only on a literal"
        if only_in_catch(code):
            return IN_CATCH
    return EXPECTED_TO_FAIL if (modifiers | in_body) & FAILS else None


def called(node: ast.AST) -> str:
    """The dotted name a call, a decorator or a mark goes by."""
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return f"{called(node.value)}.{node.attr}"
    return node.id if isinstance(node, ast.Name) else ""


def is_literal(node: ast.AST) -> bool:
    """Whether an expression names nothing, so that it always gives the same value."""
    return not any(isinstance(part, (ast.Name, ast.Call, ast.Attribute))
                   for part in ast.walk(node))


def python_assertions(function: ast.AST, helpers: set[str]) -> list[bool]:
    """Each assertion of a function: whether it asserts only on literals."""
    found = []
    for node in ast.walk(function):
        if isinstance(node, ast.Assert):
            found.append(is_literal(node.test))
        elif isinstance(node, ast.Call):
            name = called(node).rsplit(".", 1)[-1]
            if name in UNITTEST_ASSERTIONS and name not in helpers:
                found.append(bool(node.args) and all(map(is_literal, node.args)))
            elif (name.lower().startswith(("assert", "expect")) or name in helpers
                  or called(node) in PYTEST_ASSERTIONS):
                found.append(False)
    return found


def only_in_except(function: ast.AST, helpers: set[str], assertions: int) -> bool:
    """As only_in_catch, for Python: no assertion is outside the handlers of a try
    that may end with nothing raised."""
    waiting: list[ast.AST] = []
    for node in ast.walk(function):
        if isinstance(node, ast.Try) and not any(
                isinstance(part, ast.Raise)
                or isinstance(part, ast.Call) and called(part).rsplit(".", 1)[-1] == "fail"
                for statement in node.body for part in ast.walk(statement)):
            waiting += node.handlers
    inner = {id(part) for handler in waiting for part in ast.walk(handler) if part is not handler}
    return assertions == sum(len(python_assertions(handler, helpers))
                             for handler in waiting if id(handler) not in inner)


def judge_python(function: ast.AST, marks: list[ast.AST], helpers: set[str]) -> str | None:
    names = {called(mark).rsplit(".", 1)[-1] for mark in marks}
    statements = {called(statement.value).rsplit(".", 1)[-1] for statement in function.body
                  if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)}
    if "skip" in names or statements & {"skip", "skipTest"}:
        return "is skipped"
    assertions = python_assertions(function, helpers)
    if not assertions:
        return "has no assertion"
    if all(assertions):
        return "asserts only on a literal"
    if only_in_except(function, helpers, len(assertions)):
        return IN_CATCH
    return EXPECTED_TO_FAIL if names & {"xfail", "expectedFailure"} else None


def read_python_tests(text: str, path: str) -> list[Test]:
    """Every test function of a Python source; none when it does not parse."""
    try:
        module = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)
    functions = [node for node in ast.walk(module)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    helpers: set[str] = set()
    while True:  # a helper may assert through another helper
        found = {node.name for node in functions if python_assertions(node, helpers)}
        if found <= helpers:
            break
        helpers |= found
    tests: list[Test] = []

    def visit(body: list[ast.stmt], marks: list[ast.AST], scope: str) -> None:
        for node in body:
            if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "pytestmark"
                    for target in node.targets):
                marks = marks + (node.value.elts if isinstance(node.value, (ast.List, ast.Tuple))
                                 else [node.value])
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, marks + node.decorator_list, f"{scope}.{node.name}")
            elif (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                  and node.name.startswith("test")):
                first = min([node.lineno, *(mark.lineno for mark in node.decorator_list)])
                tests.append(Test(ast.get_docstring(node) or node.name, node.lineno,
                                  starts[first - 1], min(starts[node.end_lineno], len(text)),
                                  False, judge_python(node, marks + node.decorator_list, helpers),
                                  (scope, node.name)))

    visit(module.body, [], Path(path).stem)
    return tests


def read_tests(text: str, path: str = "") -> list[Test]:
    """Every test of a source, in the language its path names: Python, or else
    each it() and test() call of JavaScript or TypeScript."""
    if path.endswith(".py"):
        return read_python_tests(text, path)
    bare, code = blank(text)
    tests: list[Test] = []
    skipped: list[tuple[int, int]] = []
    for match in CALL.finditer(code):
        name, position, modifiers = match.group(1), match.end(), set()
        if name.startswith("x"):
            modifiers.add("skip")
        if name.startswith("f"):
            modifiers.add("only")
        while position is not None and (modifier := MODIFIER.match(code, position)):
            modifiers.add(modifier.group(1))
            position = modifier.end()
            if modifier.group(1) in TAKES_ARGUMENTS:
                position = skip_arguments(code, position)
        opening = re.compile(r"\s*\(\s*").match(code, position) if position is not None else None
        if not opening:
            continue
        end = closing(code, code.index("(", position))
        quote = code[opening.end():opening.end() + 1]
        if name in ("describe", "suite", "xdescribe", "fdescribe") or "describe" in modifiers:
            if modifiers & SKIPS and end:
                skipped.append((match.start(), end))
            continue
        if quote not in ("'", '"', "`") or not quote:
            continue  # test.skip(condition) and its like, not a test
        title_end = code.find(quote, opening.end() + 1)
        if end is None:  # an apostrophe in JSX text, say: keep the test, unjudged
            tests.append(Test(bare[opening.end() + 1:title_end],
                              text.count("\n", 0, match.start()) + 1, match.start(),
                              opening.end(), "only" in modifiers,
                              "is skipped" if modifiers & SKIPS else None))
            continue
        inside = any(start <= match.start() < stop for start, stop in skipped)
        tests.append(Test(bare[opening.end() + 1:title_end],
                          text.count("\n", 0, match.start()) + 1, match.start(), end,
                          "only" in modifiers,
                          judge(code[match.start():end], modifiers, inside)))
    return tests


def substance(path: str, text: str) -> list[str]:
    """A test file's lines that can prove something, each without its indentation:
    its comments left out and, where its tests can be read, the ones that prove nothing."""
    syntax = syntax_of(path)
    bare = blank(text, syntax)[0] if syntax else text
    if Path(path).suffix.lower() in READABLE:
        for test in read_tests(text, path):
            if test.why:
                bare = (bare[:test.start] + re.sub(r"[^\n]", " ", bare[test.start:test.end])
                        + bare[test.end:])
    return [line.strip() for line in bare.splitlines() if re.search(r"\w", line)]


def source_files(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        found += [path] if path.is_file() else sorted(
            p for p in path.rglob("*")
            if p.is_file() and not SKIPPED_DIRS & set(p.relative_to(path).parts))
    return [path for path in found if path.suffix.lower() in READABLE]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find the tests that cannot prove anything.")
    parser.add_argument("paths", nargs="+", type=Path, help="test files or folders")
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.paths if not path.exists()]
    if missing:
        print(f"NOT RUN - {', '.join(missing)} does not exist")
        return 2
    count = reported = 0
    for path in source_files(args.paths):
        try:
            tests = read_tests(path.read_text(encoding="utf-8"), str(path))
        except (OSError, UnicodeDecodeError) as error:
            print(f"NOT RUN - cannot read {path}: {error}")
            return 2
        for test in tests:
            count += 1
            reasons = [test.why] if test.why and test.why != EXPECTED_TO_FAIL else []
            reasons += ["is focused with .only"] if test.focused else []
            if reasons:
                reported += 1
                print(f"{path}:{test.line}: \"{test.title}\" {' and '.join(reasons)}")
    if not count:
        print("NOT RUN - the paths hold no JavaScript, TypeScript or Python test")
        return 2
    print(f"{'FAIL' if reported else 'OK'} - {reported} of {count} tests cannot prove anything "
          "as written")
    return 1 if reported else 0


if __name__ == "__main__":
    sys.exit(main())
