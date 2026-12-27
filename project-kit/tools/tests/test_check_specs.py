"""sds-planning's specification checker, as an installed plugin carries it."""
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SKILL = REPO / "plugins" / "bioeksen-sds" / "skills" / "sds-planning"
SCRIPT = SKILL / "scripts" / "check_specs.py"
EXAMPLE = SKILL / "references" / "example"

# Every acceptance criterion of the example set, by the stage its item is due in.
B0 = ["FND-01.AC1", "FND-01.AC2", "FND-02.AC1", "FND-02.AC2"]
B1 = ["WID-10.AC1", "WID-10.AC2", "WID-10.AC3", "WID-10.AC4", "WID-20.AC1", "WID-20.AC2"]
# WID-41 is a part of WID-40: listed in no stage, it is built in WID-40's.
B2 = ([f"WID-30.AC{n}" for n in range(1, 8)] + ["WID-40.AC1", "WID-40.AC2", "WID-40.AC3"]
      + ["WID-41.AC1", "WID-41.AC2"])


def load():
    """The plugin's script as a fresh module, wherever the plugin is installed."""
    spec = importlib.util.spec_from_file_location("sds_check_specs", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SpecTest(unittest.TestCase):
    """A copy of the example set to break, one rule at a time."""

    def setUp(self):
        self.module = load()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.specs = self.root / "specs"
        shutil.copytree(EXAMPLE, self.specs)

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.specs / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"the example's {name} no longer holds {old!r}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def citing_tests(self, *ids: str) -> Path:
        folder = self.root / "tests"
        folder.mkdir(exist_ok=True)
        body = "".join(f'it("{ref}: a rule", () => {{ expect(act()).toBe(1); }});\n' for ref in ids)
        (folder / "widgets.test.ts").write_text(body, encoding="utf-8")
        return folder

    def run_check(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main(["--specs", str(self.specs), *args])
        return status, out.getvalue()

    def assertFinding(self, *expected: str, args: tuple[str, ...] = ()) -> None:
        status, out = self.run_check(*args)
        self.assertEqual(status, 1, out)
        for text in expected:
            self.assertIn(text, out)


class ConsistentSetTest(SpecTest):
    def test_the_skills_example_set_is_consistent(self):
        status, out = self.run_check()
        self.assertEqual(status, 0, out)
        self.assertIn("7 decisions, 7 items and 22 acceptance criteria", out)

    def test_a_missing_directory_is_not_run(self):
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main(["--specs", str(self.root / "nowhere")])
        self.assertEqual(status, 2, out.getvalue())
        self.assertIn("NOT RUN", out.getvalue())

    def test_a_set_without_its_readme_is_not_run(self):
        (self.specs / "README.md").unlink()
        status, out = self.run_check()
        self.assertEqual(status, 2, out)
        self.assertIn("README.md", out)


class IdentifierTest(SpecTest):
    def test_an_id_defined_twice(self):
        self.edit("widgets.md", "| DEC-007 | QA decides", "| DEC-006 | QA decides")
        self.assertFinding("DEC-006 is defined more than once")

    def test_an_item_defined_twice(self):
        self.edit("widgets.md", "### WID-40 Retire requests", "### WID-30 Retire requests")
        self.assertFinding("WID-30 is defined more than once")

    def test_a_reference_to_a_decision_that_does_not_exist(self):
        self.edit("widgets.md", "persons (DEC-005, WID-20)", "persons (DEC-009, WID-20)")
        self.assertFinding("widgets.md:", "DEC-009, which does not exist")

    def test_a_reference_to_a_criterion_that_does_not_exist(self):
        self.edit("README.md", "for example `WID-30.AC6`", "for example `WID-30.AC9`")
        self.assertFinding("README.md:", "WID-30.AC9, which does not exist")

    def test_an_item_outside_the_file_the_readme_names(self):
        (self.specs / "other.md").write_text(
            "# Other\n\n### WID-50 Stray\n\n**What.** A stray item.\n\n**Rules.** None.\n\n"
            "**Acceptance.**\n- **AC1.** It exists.\n", encoding="utf-8")
        self.edit("README.md", "| **B2 Review and retirement** | WID-30 (the moves 4 and 5), WID-40",
                  "| **B2 Review and retirement** | WID-30 (the moves 4 and 5), WID-40, WID-50")
        self.assertFinding("WID-50 is in other.md", "widgets.md")

    def test_a_decision_outside_its_files_range(self):
        self.edit("README.md", "`widgets.md`: DEC-001 to DEC-007.", "`widgets.md`: DEC-001 to DEC-006.")
        self.assertFinding("DEC-007")


class DecisionTest(SpecTest):
    def test_a_pending_decision_must_ask_its_question(self):
        self.edit("widgets.md", "| Pending | QA | questions.md 1 |", "| Pending | QA | — |")
        self.assertFinding("DEC-003 is Pending")

    def test_an_unknown_status(self):
        self.edit("widgets.md", "| Default | PO | — | WID-20", "| Agreed | PO | — | WID-20")
        self.assertFinding("DEC-005", "Agreed")

    def test_an_owner_the_readme_does_not_list(self):
        self.edit("widgets.md", "| Default | QA | — | WID-40", "| Default | HR | — | WID-40")
        self.assertFinding("DEC-007", "HR")

    def test_an_ask_that_names_no_question(self):
        self.edit("widgets.md", "| Decided | PO | questions.md 2 |", "| Decided | PO | ask QA |")
        self.assertFinding("DEC-004", "ask QA")

    def test_affects_names_only_items(self):
        self.edit("widgets.md", "| WID-20, WID-30 | §3.3 |", "| WID-20, DEC-002 | §3.3 |")
        self.assertFinding("DEC-005", "DEC-002")

    def test_a_decision_table_with_other_columns(self):
        self.edit("widgets.md", "| ID | Decision | Status | Owner | Ask | Affects | Trace |",
                  "| ID | Decision | Status | Owner | Affects | Ask | Trace |")
        self.assertFinding("ID, Decision, Status, Owner, Ask, Affects, Trace")


class HistoryTest(SpecTest):
    """A specification states each rule as it is now; version control keeps how it changed."""

    def test_a_decision_that_records_when_it_was_decided(self):
        self.edit("widgets.md", "two different persons. | Default",
                  "two different persons, decided on 2026-10-09. | Default")
        self.assertFinding("DEC-005", "history")

    def test_a_decision_that_names_its_former_rule(self):
        self.edit("widgets.md", "needs a reason. | Pending",
                  "needs a reason; it was optional. | Pending")
        self.assertFinding("DEC-006", "history")

    def test_an_item_that_records_its_history(self):
        self.edit("widgets.md", "3. A request names a widget by its numeric id.",
                  "3. A request names a widget by its numeric id, previously by its code.")
        self.assertFinding("WID-10", "history")

    def test_a_rule_that_names_a_date_is_not_history(self):
        self.edit("widgets.md", "The code never changes. | Pending",
                  "The code never changes, also for widgets made before 2026-01-01. | Pending")
        status, out = self.run_check()
        self.assertEqual(status, 0, out)


class FileLengthTest(SpecTest):
    """A specification file holds at most 200 lines."""

    def pad_to(self, name: str, lines: int) -> None:
        path = self.specs / name
        text = path.read_text(encoding="utf-8")
        missing = lines - len(text.splitlines())
        path.write_text(text + "Each widget has one owner.\n" * missing, encoding="utf-8")

    def test_a_file_of_200_lines(self):
        self.pad_to("widgets.md", 200)
        status, out = self.run_check()
        self.assertEqual(status, 0, out)

    def test_a_file_of_201_lines(self):
        self.pad_to("widgets.md", 201)
        self.assertFinding("widgets.md:201", "200 lines")


class SplitTest(SpecTest):
    """One prefix's items may span files, by ranges the README names."""

    def split_retirement(self) -> None:
        widgets = self.specs / "widgets.md"
        head, tail = widgets.read_text(encoding="utf-8").split("### WID-40 Retire requests")
        widgets.write_text(head, encoding="utf-8")
        (self.specs / "retirement.md").write_text(
            "# Widget Registry — Retirement\n\n## Retirement\n\n### WID-40 Retire requests" + tail,
            encoding="utf-8")

    def test_a_prefix_split_across_files_by_range(self):
        self.split_retirement()
        self.edit("README.md", "- The items `FND` and `WID` are in `widgets.md`.",
                  "- The items `FND` and `WID-10` to `WID-39` are in `widgets.md`.\n"
                  "- The items `WID-40` to `WID-49` are in `retirement.md`.")
        status, out = self.run_check()
        self.assertEqual(status, 0, out)

    def test_two_ranges_on_one_line(self):
        self.split_retirement()
        self.edit("README.md", "- The items `FND` and `WID` are in `widgets.md`.",
                  "- The items `FND` are in `widgets.md`.\n"
                  "- The items `WID-10` to `WID-39` are in `widgets.md`, and `WID-40` to "
                  "`WID-49` in `retirement.md`.")
        status, out = self.run_check()
        self.assertEqual(status, 0, out)

    def test_an_item_outside_every_range(self):
        self.split_retirement()
        self.edit("README.md", "- The items `FND` and `WID` are in `widgets.md`.",
                  "- The items `FND` and `WID-10` to `WID-39` are in `widgets.md`.\n"
                  "- The items `WID-50` to `WID-59` are in `retirement.md`.")
        self.assertFinding("WID-40", "retirement.md")


class ItemTest(SpecTest):
    def test_an_item_without_acceptance_criteria(self):
        self.edit("widgets.md",
                  "**Acceptance.**\n- **AC1.** If a person without the `CREATOR` role creates a "
                  "widget, the\n  creation fails.\n- **AC2.** If the creator of a widget approves "
                  "it, the approval fails.\n", "")
        self.assertFinding("WID-20", "Acceptance")

    def test_an_item_without_what(self):
        self.edit("widgets.md", "**What.** These roles act on widgets.\n", "")
        self.assertFinding("WID-20", "What")

    def test_criteria_numbered_out_of_order(self):
        self.edit("widgets.md", "- **AC3.** If a person deletes", "- **AC5.** If a person deletes")
        self.assertFinding("WID-10", "AC1, AC2, AC5, AC4", "rise")

    def test_a_number_used_twice(self):
        self.edit("widgets.md", "- **AC3.** If a person deletes", "- **AC2.** If a person deletes")
        self.assertFinding("WID-10", "AC1, AC2, AC2, AC4")

    def test_a_removed_criterion_leaves_its_number_unused(self):
        # Renumbering AC4 to AC3 would re-point every test citing it.
        self.edit("widgets.md", "- **AC3.** If a person deletes a widget, the deletion fails, "
                                "and the row\n  stays.\n", "")
        status, out = self.run_check()
        self.assertEqual(status, 0, out)


class PartTest(SpecTest):
    """An item that is not the first of its group is a part of the group's main item."""

    def test_a_part_shares_its_main_items_what_rules_and_stages(self):
        # WID-41 has only its criteria, and no stage lists it.
        status, out = self.run_check()
        self.assertEqual(status, 0, out)

    def test_a_part_is_due_with_its_main_item(self):
        tests = self.citing_tests(*B0, *B1)
        status, out = self.run_check("--tests", str(tests), "--through", "B1")
        self.assertEqual(status, 0, out)
        self.assertFinding("WID-41.AC1", args=("--tests", str(tests), "--through", "B2"))

    def test_an_item_whose_group_has_no_main_item_stands_alone(self):
        self.edit("widgets.md", "### WID-41 Retire notices", "### WID-51 Retire notices")
        self.assertFinding("WID-51 has no **What.** block", "WID-51 has no **Rules.** block",
                           "WID-51 is in no stage")


class BuildOrderTest(SpecTest):
    def test_every_item_is_in_a_stage(self):
        self.edit("README.md", "WID-30 (the moves 4 and 5), WID-40 |", "WID-30 (the moves 4 and 5) |")
        self.assertFinding("WID-40 is in no stage")

    def test_an_item_in_two_stages_names_its_part_in_each(self):
        self.edit("README.md", "WID-30 (the moves 4 and 5), WID-40", "WID-30, WID-40")
        self.assertFinding("WID-30", "names its part")

    def test_the_open_list_holds_every_pending_decision(self):
        self.edit("README.md", "| DEC-006 | B1 |\n", "")
        self.assertFinding("DEC-006 is Pending", "Open decisions")

    def test_the_open_list_holds_only_pending_decisions(self):
        self.edit("README.md", "| DEC-006 | B1 |\n", "| DEC-006 | B1 |\n| DEC-001 | B0 |\n")
        self.assertFinding("DEC-001", "not Pending")

    def test_the_open_list_names_a_stage_that_exists(self):
        self.edit("README.md", "| DEC-006 | B1 |", "| DEC-006 | B9 |")
        self.assertFinding("DEC-006", "B9")

    def test_a_phase_is_a_stage_the_open_list_may_name(self):
        self.edit("README.md", "**The B1 order.**",
                  "| Phase | Items |\n|---|---|\n| B2.1 Review | WID-30 |\n\n**The B1 order.**")
        self.edit("README.md", "| DEC-006 | B1 |", "| DEC-006 | B2.1 |")
        status, out = self.run_check()
        self.assertEqual(status, 0, out)


class CitationTest(SpecTest):
    def test_every_criterion_cited(self):
        status, out = self.run_check("--tests", str(self.citing_tests(*B0, *B1, *B2)))
        self.assertEqual(status, 0, out)
        self.assertIn("22 of 22", out)

    def test_an_uncited_criterion(self):
        tests = self.citing_tests(*B0, *B1, *[ref for ref in B2 if ref != "WID-30.AC6"])
        self.assertFinding("WID-30.AC6", "no test cites", args=("--tests", str(tests)))

    def test_a_citation_of_a_criterion_that_does_not_exist(self):
        tests = self.citing_tests(*B0, *B1, *B2, "WID-30.AC8")
        self.assertFinding("widgets.test.ts:23", "WID-30.AC8, which does not exist",
                           args=("--tests", str(tests)))

    def test_only_the_stages_so_far_are_due(self):
        tests = self.citing_tests(*B0)
        status, out = self.run_check("--tests", str(tests), "--through", "B0")
        self.assertEqual(status, 0, out)
        self.assertFinding("WID-10.AC1", args=("--tests", str(tests), "--through", "B1"))

    def test_a_split_item_is_due_at_the_last_stage_that_lists_it(self):
        # WID-30 is listed in B1 and in B2, so its criteria are due at B2.
        tests = self.citing_tests(*B0, *B1)
        status, out = self.run_check("--tests", str(tests), "--through", "B1")
        self.assertEqual(status, 0, out)
        self.assertFinding("WID-30.AC1", args=("--tests", str(tests), "--through", "B2"))

    def test_a_stage_that_does_not_exist_is_not_run(self):
        status, out = self.run_check("--tests", str(self.citing_tests(*B0)), "--through", "B7")
        self.assertEqual(status, 2, out)
        self.assertIn("B7", out)

    def test_a_tests_path_that_does_not_exist_is_not_run(self):
        status, out = self.run_check("--tests", str(self.root / "nowhere"))
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN", out)

    def cite_with(self, name: str, text: str) -> tuple[str, str]:
        """Every criterion cited by a test but WID-30.AC6, which only `text` cites."""
        tests = self.citing_tests(*B0, *B1, *[ref for ref in B2 if ref != "WID-30.AC6"])
        (tests / name).write_text(text, encoding="utf-8")
        return "--tests", str(tests)

    def test_a_test_that_proves_nothing_covers_no_criterion(self):
        for source, reason in (
                ('it("WID-30.AC6: a", () => {});', "no assertion"),
                ('it.skip("WID-30.AC6: a", () => { expect(f()).toBe(1); });', "skipped"),
                ('it.failing("WID-30.AC6: a", () => { expect(f()).toBe(1); });',
                 "expected to fail")):
            with self.subTest(reason):
                self.assertFinding("WID-30.AC6", reason, args=self.cite_with("b.test.ts", source))

    def test_a_citation_outside_a_test_title_covers_no_criterion(self):
        self.assertFinding("WID-30.AC6", "no test cites",
                           args=self.cite_with("b.test.ts", "// WID-30.AC6 is covered\n"))
        self.assertFinding("WID-30.AC6", "no test cites",
                           args=self.cite_with("README.md", "| WID-30.AC6 | a.test.ts |\n"))

    def test_a_python_test_cites_in_its_docstring(self):
        status, out = self.run_check(*self.cite_with(
            "test_b.py", 'def test_b():\n    """WID-30.AC6: a rule."""\n    assert f()\n'))
        self.assertEqual(status, 0, out)

    def test_a_python_test_that_proves_nothing_covers_no_criterion(self):
        for source, reason in (
                ('def test_b():\n    """WID-30.AC6: a rule."""\n', "no assertion"),
                ('@pytest.mark.skip\ndef test_b():\n    """WID-30.AC6: a"""\n    assert f()\n',
                 "skipped"),
                ('"""WID-30.AC6 is covered."""\n', "no test cites")):
            with self.subTest(reason):
                self.assertFinding("WID-30.AC6", reason, args=self.cite_with("test_b.py", source))

    def test_a_citation_in_a_language_it_cannot_read_is_not_judged(self):
        status, out = self.run_check(*self.cite_with("b_test.go", "// WID-30.AC6: a rule\n"))
        self.assertEqual(status, 2, out)
        self.assertIn("WID-30.AC6", out)
        self.assertIn("--results", out)


class ResultsTest(SpecTest):
    """--results: a cited criterion also needs a test that passed."""

    def jest(self, **statuses: str) -> Path:
        """A Jest report with every test passed, but the statuses given."""
        tests = [{"title": f"{ref}: a rule", "status": statuses.get(ref.replace("-", "_")
                                                                   .replace(".", "_"), "passed")}
                 for ref in (*B0, *B1, *B2)]
        path = self.root / "jest.json"
        path.write_text(json.dumps({"testResults": [{"assertionResults": tests}]}),
                        encoding="utf-8")
        return path

    def args(self, *results: Path) -> tuple[str, ...]:
        return ("--tests", str(self.citing_tests(*B0, *B1, *B2)),
                "--results", *map(str, results))

    def test_every_criterion_passed(self):
        status, out = self.run_check(*self.args(self.jest()))
        self.assertEqual(status, 0, out)
        self.assertIn("passed", out)

    def test_a_failed_test(self):
        self.assertFinding("WID-30.AC6", "failed", args=self.args(self.jest(WID_30_AC6="failed")))

    def test_a_test_that_did_not_run(self):
        self.assertFinding("WID-30.AC6", "no test citing it passed",
                           args=self.args(self.jest(WID_30_AC6="pending")))

    def test_a_junit_report(self):
        report = self.root / "e2e.xml"
        report.write_text('<testsuites><testsuite><testcase name="lifecycle › WID-30.AC6: a rule">'
                          '<failure message="x"/></testcase></testsuite></testsuites>',
                          encoding="utf-8")
        self.assertFinding("WID-30.AC6", "failed", args=self.args(self.jest(), report))

    def junit(self, name: str, case: str) -> Path:
        report = self.root / name
        report.write_text(f"<testsuites><testsuite>{case}</testsuite></testsuites>",
                          encoding="utf-8")
        return report

    def cited_by(self, name: str, text: str) -> tuple[str, ...]:
        """Every criterion cited and passed in Jest, but WID-30.AC6, which `text` cites."""
        others = [ref for ref in (*B0, *B1, *B2) if ref != "WID-30.AC6"]
        tests = self.citing_tests(*others)
        (tests / name).write_text(text, encoding="utf-8")
        jest = self.root / "jest.json"
        jest.write_text(json.dumps({"testResults": [{"assertionResults": [
            {"title": f"{ref}: a rule", "status": "passed"} for ref in others]}]}),
            encoding="utf-8")
        return "--tests", str(tests), "--results", str(jest)

    def test_a_python_test_is_found_in_the_report_by_its_name(self):
        args = self.cited_by("test_b.py", 'class TestB:\n    def test_b(self):\n'
                                          '        """WID-30.AC6: a rule."""\n        assert f()\n')
        case = '<testcase classname="tests.test_b.TestB" name="test_b[1]">{}</testcase>'
        status, out = self.run_check(*args, str(self.junit("p.xml", case.format(""))))
        self.assertEqual(status, 0, out)
        self.assertFinding("WID-30.AC6", "failed", args=(
            *args, str(self.junit("p.xml", case.format('<failure message="x"/>')))))
        other = case.replace("test_b.TestB", "test_c.TestB").format("")
        self.assertFinding("WID-30.AC6", "no test citing it passed",
                           args=(*args, str(self.junit("p.xml", other))))

    def test_another_language_is_judged_by_its_report(self):
        args = self.cited_by("b_test.go", 't.Run("WID-30.AC6: a rule", f)\n')
        case = '<testcase classname="b" name="WID-30.AC6: a rule">{}</testcase>'
        status, out = self.run_check(*args, str(self.junit("g.xml", case.format(""))))
        self.assertEqual(status, 0, out)
        self.assertFinding("WID-30.AC6", "no test citing it passed", args=(
            *args, str(self.junit("g.xml", case.format("<skipped/>")))))

    def test_a_known_defect_reported_as_passed_is_not_a_pass(self):
        tests = self.citing_tests(*B0, *B1, *B2)
        path = tests / "widgets.test.ts"
        path.write_text(path.read_text(encoding="utf-8").replace(
            'it("WID-30.AC6', 'it.failing("WID-30.AC6'), encoding="utf-8")
        self.assertFinding("WID-30.AC6", "expected to fail",
                           args=("--tests", str(tests), "--results", str(self.jest())))

    def test_a_report_that_cannot_be_read_is_not_run(self):
        broken = self.root / "broken.json"
        broken.write_text("{", encoding="utf-8")
        for path in (broken, self.root / "missing.json"):
            status, out = self.run_check(*self.args(path))
            self.assertEqual(status, 2, out)
            self.assertIn("NOT RUN", out)


if __name__ == "__main__":
    unittest.main()
