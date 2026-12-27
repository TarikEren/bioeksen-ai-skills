"""check_project.py: the test scan and the specification check, as CI runs them."""
import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

from check_project import main
from tests.repository import RepositoryTest

EXAMPLE = (Path(__file__).resolve().parents[3] / "plugins" / "bioeksen-sds" / "skills"
           / "sds-planning" / "references" / "example")
GOOD = 'it("{}: a rule", () => {{ expect(f()).toBe(1); }});\n'
B0 = ("FND-01.AC1", "FND-01.AC2", "FND-02.AC1", "FND-02.AC2")


class CheckProjectTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.commit("chore: initial commit", {".bioeksen/software-id": "bio-x\n"})

    def add_specs(self, service: str = "") -> None:
        shutil.copytree(EXAMPLE, self.root / service / "docs/specs")

    def check(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            status = main(["--root", str(self.root), "--range", "HEAD~1..HEAD", *args])
        return status, out.getvalue()

    def test_a_test_added_that_proves_nothing_fails(self):
        self.commit("test: x", {"tests/a.test.ts": 'it.skip("a", () => { expect(f()); });\n'})
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("tests/a.test.ts:1", out)

    def test_a_focused_test_fails(self):
        self.commit("test: x", {"tests/a.test.ts": 'it.only("a", () => { expect(f()).toBe(1); });'})
        self.assertEqual(self.check()[0], 1)

    def test_only_the_test_files_the_range_changes_are_scanned(self):
        self.commit("test: old", {"tests/old.test.ts": 'it("a", () => {});\n'})
        self.commit("test: x", {"tests/a.test.ts": GOOD.format("a")})
        status, out = self.check()
        self.assertEqual(status, 0, out)

    def test_a_deleted_test_file_is_not_read(self):
        self.commit("test: x", {"tests/a.test.ts": GOOD.format("a")})
        (self.root / "tests/a.test.ts").unlink()
        self.commit("test: y", {})
        self.assertEqual(self.check()[0], 0)

    def test_a_defect_in_the_specification_fails(self):
        self.add_specs()
        path = self.root / "docs/specs/widgets.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nSee DEC-999.\n", encoding="utf-8")
        self.commit("docs: specify", {})
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("DEC-999", out)

    def test_no_specification_yet_is_said_and_not_failed(self):
        self.commit("docs: x", {"docs/specs/README.md": "# {Product} — Specifications\n"})
        for args in ((), ("--specs", "elsewhere")):
            status, out = self.check(*args)
            self.assertEqual(status, 0, out)
            self.assertIn("NOT CHECKED", out)

    def test_a_citation_of_no_criterion_fails_before_any_stage_is_done(self):
        self.add_specs()
        self.commit("test: x", {"tests/a.test.ts": GOOD.format("WID-30.AC99")})
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("WID-30.AC99", out)

    def test_only_the_stages_before_the_plans_must_be_covered(self):
        self.add_specs()
        self.commit("docs: plan", {"docs/plans/test_plan.md": "# Stage B0: foundations\n"})
        self.assertEqual(self.check()[0], 0)
        self.commit("docs: plan", {"docs/plans/test_plan.md": "# Stage B1: widgets\n"})
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("FND-01.AC1", out)
        self.assertNotIn("WID-10.AC1", out)
        self.commit("test: x", {"tests/a.test.ts": "".join(map(GOOD.format, B0))})
        status, out = self.check()
        self.assertEqual(status, 0, out)

    def test_each_service_of_a_monorepo_is_checked(self):
        self.write({"apps/a/.bioeksen/software-id": "bio-a\n",
                    "apps/a/tests/a.test.ts": GOOD.format("WID-30.AC99")})
        self.add_specs("apps/a")
        self.commit("feat: add a", {})
        status, out = self.check()
        self.assertEqual(status, 1, out)
        self.assertIn("WID-30.AC99", out)
