"""sds-reviewing's review_record.py: review ids, proofs and what blocks a stage."""
import importlib.util
import io
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[3] / "plugins" / "bioeksen-sds" / "skills"
SCRIPT = SKILLS / "sds-reviewing" / "scripts" / "review_record.py"
EXAMPLE = SKILLS / "sds-planning" / "references" / "example"
DUE_B0 = ("FND-01.AC1", "FND-01.AC2", "FND-02.AC1", "FND-02.AC2")


def load():
    spec = importlib.util.spec_from_file_location("sds_review_record", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.module = load()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tests = ("--tests", str(self.root / "tests"))
        shutil.copytree(EXAMPLE, self.root / "specs")
        self.write("src/rule.ts", "if (a) refuse();\n")
        self.write("tests/a.test.ts", "".join(
            f'it("{ref}: a rule", () => {{ expect(f()).toBe(1); }});\n' for ref in DUE_B0))
        self.readme()
        self.prove(*DUE_B0)

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def readme(self, *rows: str) -> None:
        self.write("record/README.md", "## Status at a glance\n\n| ID | Title | Severity | Status |"
                                       "\n|---|---|---|---|\n" + "".join(f"{r}\n" for r in rows))

    def run_script(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main([*args, "--root", str(self.root)])
        return status, out.getvalue()

    def fingerprint(self, criterion: str) -> str:
        status, out = self.run_script("fingerprint", "--specs", str(self.root / "specs"),
                                      "--criterion", criterion, "tests/a.test.ts", "src/rule.ts")
        self.assertEqual(status, 0, out)
        return out.strip()

    def prove(self, *criteria: str) -> None:
        rows = "".join(f"| {ref}: a rule | `src/rule.ts`, `f` | the check removed | `abc`, review 1 "
                       f"| {self.fingerprint(ref)} |\n" for ref in criteria)
        self.write("record/proofs.md", "| Test | Rule at | Broken by | Proven at | Holds while |\n"
                                       "|---|---|---|---|---|\n" + rows)

    def check(self, *args: str) -> tuple[int, str]:
        return self.run_script("check", "--specs", str(self.root / "specs"),
                               "--record", str(self.root / "record"), *args)

    def assertBlocked(self, *expected: str, args: tuple[str, ...] = ()) -> None:
        status, out = self.check(*args)
        self.assertEqual(status, 1, out)
        for part in expected:
            self.assertIn(part, out)

    def test_every_proof_stands(self):
        status, out = self.check("--stage", "B0", "--tests", str(self.root / "tests"))
        self.assertEqual(status, 0, out)

    def test_a_due_criterion_with_no_proof(self):
        self.prove(*DUE_B0[1:])
        self.assertBlocked(DUE_B0[0], "no proof", args=("--stage", "B0", *self.tests))
        self.assertEqual(self.check()[0], 0)

    def test_an_earlier_stages_criteria_are_not_asked_for_again(self):
        self.prove()
        status, out = self.check("--stage", "B1", *self.tests)
        self.assertEqual(status, 1, out)
        self.assertIn("WID-10.AC1", out)
        self.assertNotIn("FND-01.AC1", out)

    def test_a_criterion_the_user_accepted_unproven_is_said_and_does_not_block(self):
        self.prove(*DUE_B0[1:])
        status, out = self.check("--stage", "B0", *self.tests, "--accepted", DUE_B0[0])
        self.assertEqual(status, 0, out)
        self.assertIn(f"{DUE_B0[0]} is accepted without a proof", out)

    def test_a_stage_is_not_checked_without_its_tests(self):
        with redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as stopped:
            self.check("--stage", "B0")
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("--stage needs --tests", said.getvalue())
        self.write("empty/notes.md", "none")
        status, out = self.check("--stage", "B0", "--tests", str(self.root / "empty"))
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN", out)

    def test_tests_it_cannot_read_are_said(self):
        self.write("tests/b.go", "// FND-01.AC1: another\n")
        status, out = self.check("--stage", "B0", *self.tests)
        self.assertEqual(status, 0, out)
        self.assertIn("b.go", out)

    def test_a_second_test_of_a_criterion_needs_its_own_proof(self):
        self.write("tests/b.test.ts", 'it("FND-01.AC1: another", () => { expect(f()).toBe(1); });')
        self.assertBlocked("FND-01.AC1: another", args=(
            "--stage", "B0", "--tests", str(self.root / "tests")))

    def test_a_changed_or_deleted_file_ends_the_proofs_that_name_it(self):
        self.write("src/rule.ts", "if (b) refuse();\n")
        self.assertBlocked("FND-01.AC1", "src/rule.ts")
        (self.root / "src/rule.ts").unlink()
        self.assertBlocked("src/rule.ts")

    def test_line_endings_do_not_end_a_proof(self):
        (self.root / "src/rule.ts").write_bytes(b"if (a) refuse();\r\n")
        self.assertEqual(self.check()[0], 0)

    def test_a_changed_criterion_ends_its_own_proof_alone(self):
        path = self.root / "specs/foundation.md"
        path = path if path.exists() else next(
            p for p in (self.root / "specs").glob("*.md") if "### FND-01" in p.read_text("utf-8"))
        text = path.read_text(encoding="utf-8")
        item = text.index("### FND-01")
        at = text.index("- **AC1.**", item) + len("- **AC1.**")
        path.write_text(text[:at] + " Changed." + text[at:], encoding="utf-8")
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("FND-01.AC1", out)
        self.assertNotIn("FND-01.AC2", out)

    def test_a_changed_decision_ends_the_proofs_of_a_rule_that_names_it_in_a_range(self):
        names = [f"DEC-{number}" for number in range(901, 906)]
        path = next(p for p in (self.root / "specs").glob("*.md")
                    if "### FND-01" in p.read_text("utf-8"))
        text = path.read_text(encoding="utf-8")
        at = text.index("- **AC1.**", text.index("### FND-01")) + len("- **AC1.**")
        rows = "".join(f"| {name} | the rule of {name} | *Default* |\n" for name in names)
        table = "\n| ID | Decision | Status |\n|---|---|---|\n" + rows
        for cited in ("DEC-902 to DEC-904", "DEC-902 to 904", "DEC-902\u2013DEC-904",
                      "DEC-902 through\nDEC-904", "`DEC-902` to `DEC-904`",
                      "**DEC-902** until **DEC-904**", "DEC-902..DEC-904", "DEC-904 to DEC-902",
                      "[DEC-902](a.md) to [DEC-904](a.md)", "DEC-902 up to and including DEC-904"):
            path.write_text(f"{text[:at]} Per {cited}.{text[at:]}{table}", encoding="utf-8")
            self.prove("FND-01.AC1")
            for name in names:
                with self.subTest(cited, name=name):
                    self.write("specs/" + path.name, f"{text[:at]} Per {cited}.{text[at:]}"
                               + table.replace(f"rule of {name}", "opposite"))
                    inside = name in names[1:4]
                    self.assertEqual(self.check()[0], 1 if inside else 0)

    def test_a_number_after_a_dash_is_no_range(self):
        cited = [match.groups() for match in self.module.DECISIONS.finditer(
            "DEC-004 - 120 at most, DEC-005, DEC-009 and DEC-011")]
        self.assertEqual(cited, [("004", None), ("005", None), ("009", None), ("011", None)])

    def test_a_row_without_fingerprints_does_not_stand(self):
        self.write("record/proofs.md", "| Test | Rule at | Broken by | Proven at |\n|---|---|---|---|"
                                       "\n| FND-01.AC1: a rule | `x` | y | `abc`, review 1 |\n")
        self.assertBlocked("FND-01.AC1", "names no file")

    def test_an_open_major_finding_blocks(self):
        for severity in ("Critical", "Major"):
            self.readme(f"| [CR-a1b2c3-1](x) | a hole | {severity} | **Open** — found in review 1 |")
            self.assertBlocked("CR-a1b2c3-1", severity)

    def test_a_minor_or_a_closed_finding_does_not_block(self):
        self.readme("| CR-a1b2c3-1 | a | Minor | **Open** |", "| CR-a1b2c3-2 | b | Major | Fixed (x) |",
                    "| CR-a1b2c3-3 | c | Major | Won't fix (x) |")
        status, out = self.check()
        self.assertEqual(status, 0, out)

    def test_an_id_two_findings_share(self):
        self.readme("| R-001 | a | Minor | Fixed (x) |")
        self.write("record/review_1.md", "### R-001 — a\n")
        self.write("record/fixed_review_2.md", "### R-001 — b\n")
        self.assertBlocked("R-001", "review_1.md", "fixed_review_2.md")

    def test_a_finding_a_merge_dropped_from_the_readme(self):
        self.write("record/review_a1b2c3.md", "### CR-a1b2c3-1 — a\n")
        self.assertBlocked("CR-a1b2c3-1", "Status at a glance")

    def test_a_review_is_closed_once_every_finding_is_fixed(self):
        text = "# Review a1b2c3\n\n### CR-a1b2c3-1 — a\n"
        self.write("record/review_a1b2c3.md", text)
        self.write("record/review_d4e5f6.md", "See [it](review_a1b2c3.md#x).\n")
        close = ("close", "--record", str(self.root / "record"), "a1b2c3")
        for row in ("| [CR-a1b2c3-1](review_a1b2c3.md#x) | a | Minor | **Open** |", ""):
            self.readme(row)
            status, out = self.run_script(*close)
            self.assertEqual(status, 1, out)
            self.assertIn("CR-a1b2c3-1", out)
            self.assertTrue((self.root / "record/review_a1b2c3.md").exists())
        self.readme("| [CR-a1b2c3-1](review_a1b2c3.md#x) | a | Minor | Fixed (x) |")
        self.assertEqual(self.run_script(*close)[0], 0)
        self.assertFalse((self.root / "record/review_a1b2c3.md").exists())
        self.assertEqual((self.root / "record/fixed_review_a1b2c3.md").read_text("utf-8"), text)
        for name in ("README.md", "review_d4e5f6.md"):
            found = (self.root / "record" / name).read_text(encoding="utf-8")
            self.assertIn("(fixed_review_a1b2c3.md#x)", found)
        status, out = self.run_script(*close)
        self.assertEqual(status, 2, out)

    def test_a_new_review_gets_an_id_no_branch_can_take_by_counting(self):
        ids = {self.run_script("new", "--record", str(self.root / "record"))[1].strip()
               for _ in range(20)}
        self.assertGreater(len(ids), 15)
        for review in ids:
            self.assertTrue(re.fullmatch(r"[0-9a-f]{6}", review), review)

    def test_a_record_or_a_specification_that_is_missing_is_not_run(self):
        for args in (("--record", str(self.root / "nowhere"), "--specs", str(self.root / "specs")),
                     ("--record", str(self.root / "record"), "--specs", str(self.root / "nowhere"))):
            status, out = self.run_script("check", *args)
            self.assertEqual(status, 2, out)
            self.assertIn("NOT RUN", out)


class TemplateTest(unittest.TestCase):
    """The skeletons have a place for all that SKILL.md requires of a record."""

    def test_the_templates_hold_every_part_of_the_report(self):
        text = (SKILLS / "sds-reviewing/SKILL.md").read_text(encoding="utf-8")
        report = text[text.index("## 8. The report"):text.index("# Part B")]
        templates = (SKILLS / "sds-reviewing/references/record-templates.md").read_text("utf-8")
        review = templates[templates.index("## `<record>/review_"):templates.index("## `<record>/proofs")]
        finding = templates[templates.index("## A finding"):]
        parts = re.findall(r"^- \*\*([A-Z][\w ]+):\*\*", report, re.M)
        fields = re.findall(r"\*\*([A-Z]\w+)(?::\*\*|\*\* and|\*\*,)", report[report.index("**Title:**"):
                                                                       report.index("**Earlier")])
        self.assertIn("Not verified", parts)
        self.assertIn("Owner", fields)
        for part in set(parts) - {"Scope", "Verdict"}:
            self.assertIn(f"## {part}", review)
        for field in set(fields) - {"Title"}:
            self.assertIn(f"**{field}", finding)
        self.assertIn("**Category:**", finding)


if __name__ == "__main__":
    unittest.main()
