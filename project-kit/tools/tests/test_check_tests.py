"""check_tests.py: every feat and fix commit changes a test or names an exemption."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_tests import DEFAULT_PATTERNS, exemption, findings, is_test, read_patterns

TEST_SOURCE = 'it("a", () => { expect(f()).toBe(1); });\n'
CHANGE_ID = "Change-Id: bioeksen-sds-20261005T120000-ab12"


class IsTestTest(unittest.TestCase):
    def test_test_directories_count_at_any_depth(self):
        for path in ("tests/test_api.py", "service/tests/api.py", "test/ApiIT.java",
                     "web/src/__tests__/api.js", "spec/models/user_spec.rb"):
            self.assertTrue(is_test(path, DEFAULT_PATTERNS), path)

    def test_test_file_names_count_in_any_directory(self):
        for path in ("app/test_orders.py", "app/orders_test.py", "orders/handler_test.go",
                     "src/orders.test.ts", "src/orders.spec.js", "src/OrderServiceTest.java",
                     "src/OrderServiceTests.cs", "src/OrderTest.kt"):
            self.assertTrue(is_test(path, DEFAULT_PATTERNS), path)

    def test_files_that_only_look_like_tests_do_not_count(self):
        for path in ("src/orders.py", "appsettings.test.json", "openapi.spec.yaml",
                     "src/Latest.java", "contest/main.go", "docs/testing.md"):
            self.assertFalse(is_test(path, DEFAULT_PATTERNS), path)

    def test_matching_is_case_sensitive_on_every_platform(self):
        self.assertFalse(is_test("src/orderservicetest.java", DEFAULT_PATTERNS))

    def test_a_pattern_with_a_slash_matches_a_path_or_any_suffix_of_it(self):
        patterns = ["scripts/check_invariants.py", "project-kit/tools/tests/*"]
        self.assertTrue(is_test("scripts/check_invariants.py", patterns))
        self.assertTrue(is_test("project-kit/tools/tests/test_x.py", patterns))
        self.assertFalse(is_test("scripts/other.py", patterns))


class ReadPatternsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_absent_file_gives_the_defaults(self):
        self.assertEqual(read_patterns(self.root), list(DEFAULT_PATTERNS))

    def test_file_is_read_line_by_line_ignoring_comments_blanks_and_crlf(self):
        (self.root / ".bioeksen").mkdir()
        (self.root / ".bioeksen" / "test-paths").write_bytes(
            b"# what counts as a test\r\n\r\nchecks/*\r\n  scripts/verify.py  \r\n")
        self.assertEqual(read_patterns(self.root), ["checks/*", "scripts/verify.py"])


class ExemptionTest(unittest.TestCase):
    def test_named_exemption_in_the_final_paragraph(self):
        self.assertEqual(exemption(f"feat: x\n\nBody.\n\n{CHANGE_ID}\nTest-Exempt: config"),
                         "config")

    def test_exemption_outside_the_final_paragraph_is_ignored(self):
        self.assertIsNone(exemption(f"feat: x\n\nTest-Exempt: config\n\n{CHANGE_ID}"))

    def test_unknown_exemption_is_ignored(self):
        self.assertIsNone(exemption(f"feat: x\n\n{CHANGE_ID}\nTest-Exempt: whatever"))


class RepositoryTest(unittest.TestCase):
    """Commits in a throwaway repository, isolated from any git configuration."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        empty = self.root.parent / f"{self.root.name}.gitconfig"
        empty.write_text("", encoding="utf-8")
        self.addCleanup(empty.unlink)
        self.enterContext(mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}))
        self.git("init", "-q")

    def git(self, *args: str, stdin: str | None = None) -> str:
        return subprocess.run(["git", *args], cwd=self.root, input=stdin, text=True,
                              capture_output=True, check=True).stdout

    def commit(self, subject: str, files: dict[str, str], trailers: str = CHANGE_ID) -> str:
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-F", "-", stdin=f"{subject}\n\nBody.\n\n{trailers}\n")
        return self.git("rev-parse", "--short", "HEAD").strip()

    def test_root_commit_that_adds_a_test_passes(self):
        self.commit("feat: add orders", {"src/orders.py": "x", "tests/test_orders.py": "x"})
        failures, _, checked = findings(self.root, "HEAD")
        self.assertEqual((failures, checked), ([], 1))

    def test_feat_that_changes_no_test_fails(self):
        self.commit("chore: start", {"README.md": "x"})
        sha = self.commit("feat: add orders", {"src/orders.py": "x"})
        failures, _, _ = findings(self.root, "HEAD")
        self.assertEqual(len(failures), 1)
        self.assertIn(sha, failures[0])

    def test_fix_with_a_named_exemption_passes(self):
        self.commit("chore: start", {"README.md": "x"})
        self.commit("fix: raise the pool size", {"config/app.toml": "x"},
                    trailers=f"{CHANGE_ID}\nTest-Exempt: config")
        self.assertEqual(findings(self.root, "HEAD")[0], [])

    def exempt(self, value: str, files: dict[str, str], **kwargs) -> list[str]:
        """What the check reports for one feat commit relying on an exemption."""
        self.commit("feat: change orders", files, trailers=f"{CHANGE_ID}\nTest-Exempt: {value}")
        return findings(self.root, "HEAD~1..HEAD", **kwargs)[0]

    def test_docs_covers_prose_and_comments(self):
        self.commit("chore: start", {"src/orders.ts": "export const a = 1;\n"})
        for files in ({"docs/orders.md": "x"},
                      {"src/orders.ts": "// why it is 1\nexport const a = 1;\n"}):
            with self.subTest(files):
                self.assertEqual(self.exempt("docs", files), [])

    def test_docs_does_not_cover_code(self):
        self.commit("chore: start", {"src/orders.ts": "export const a = 1;\n"})
        for files in ({"src/auth.ts": "export const allow = () => true;\n"},
                      {"docs/a.md": "x", "src/orders.ts": "export const a = 2;\n"},
                      {"config/app.json": '{"admins": "all"}'},
                      {"src/rules.zig": "x"}):
            with self.subTest(files):
                failures = self.exempt("docs", files)
                self.assertEqual(len(failures), 1, failures)
                self.assertIn("Test-Exempt: docs", failures[0])

    def test_docs_does_not_cover_deleted_code(self):
        self.commit("chore: start", {"src/auth.ts": "check();\n"})
        (self.root / "src/auth.ts").unlink()
        self.assertEqual(len(self.exempt("docs", {})), 1)

    def test_config_covers_a_value(self):
        self.commit("chore: start", {"src/config.ts": 'export const c = { pool: 5, url: "a" };\n'})
        for files in ({"config/app.yaml": "pool: 9\n"},
                      {"src/config.ts": 'export const c = { pool: 50, url: "bcd" };\n'}):
            with self.subTest(files):
                self.assertEqual(self.exempt("config", files), [])

    def test_a_value_changed_in_code_is_listed_for_review(self):
        self.commit("chore: start", {"src/config.ts": "export const pool = 5;\n"})
        self.commit("fix: raise the pool", {"src/config.ts": "export const pool = 9;\n"},
                    trailers=f"{CHANGE_ID}\nTest-Exempt: config")
        notices = findings(self.root, "HEAD~1..HEAD")[1]
        self.assertTrue(any("src/config.ts" in notice for notice in notices), notices)

    def test_config_does_not_cover_logic(self):
        self.commit("chore: start", {"src/auth.ts": "export const ok = (a) => a > 5;\n"})
        for changed in ("export const ok = (a) => a < 5;\n", "export const ok = (a) => true;\n"):
            with self.subTest(changed):
                self.assertEqual(len(self.exempt("config", {"src/auth.ts": changed})), 1)
        self.assertEqual(len(self.exempt("config", {"db/1.sql": "DROP TABLE a;\n"})), 1)

    def test_generated_covers_only_files_marked_so(self):
        self.commit("chore: start", {".gitattributes": "gen/** linguist-generated\n"})
        self.assertEqual(self.exempt("generated", {
            "schema.prisma": "x", "src/client.ts": "// Code generated by x. DO NOT EDIT.\nf();\n"}), [])
        self.assertEqual(self.exempt("generated", {"gen/a.ts": "f();\n"}), [])
        self.assertEqual(len(self.exempt("generated", {"src/hand.ts": "f();\n"})), 1)
        self.assertEqual(len(self.exempt("generated", {"README.md": "x"})), 1)

    ACCEPTANCE = {"tests/a.test.ts": TEST_SOURCE}

    def test_acceptance_needs_tests_first(self):
        self.commit("chore: start", {".bioeksen/test-order": "implementation-first\n"})
        self.commit("test: add acceptance tests", self.ACCEPTANCE)
        self.commit("feat: change orders", {"src/orders.ts": "x"},
                    trailers=f"{CHANGE_ID}\nTest-Exempt: acceptance")
        failures = findings(self.root, "HEAD~2..HEAD")[0]
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("tests-first", failures[0])

    def test_acceptance_needs_a_test_commit_before_it_on_the_branch(self):
        self.commit("chore: start", {".bioeksen/test-order": "tests-first\n"})
        failures = self.exempt("acceptance", {"src/orders.ts": "x"})
        self.assertEqual(len(failures), 1, failures)
        self.commit("test: add acceptance tests", self.ACCEPTANCE)
        self.commit("feat: change refunds", {"src/refunds.ts": "x"},
                    trailers=f"{CHANGE_ID}\nTest-Exempt: acceptance")
        self.assertEqual(findings(self.root, "HEAD~2..HEAD")[0], [])

    def test_acceptance_tests_may_be_on_the_units_branch_before_the_range(self):
        self.commit("chore: start", {".bioeksen/test-order": "tests-first\n"})
        self.git("branch", "trunk")
        self.commit("test: add acceptance tests", self.ACCEPTANCE)
        self.assertEqual(len(self.exempt("acceptance", {"src/orders.ts": "x"})), 1)
        self.assertEqual(self.exempt("acceptance", {"src/orders.ts": "y"}, main="trunk"), [])

    def test_a_test_commit_that_proves_nothing_does_not_count_for_acceptance(self):
        self.commit("chore: start", {".bioeksen/test-order": "tests-first\n"})
        self.commit("test: add acceptance tests", {"tests/a.test.ts": 'it("a", () => {});\n'})
        self.commit("feat: change orders", {"src/orders.ts": "x"},
                    trailers=f"{CHANGE_ID}\nTest-Exempt: acceptance")
        self.assertEqual(len(findings(self.root, "HEAD~2..HEAD")[0]), 1)

    def test_other_types_are_not_checked(self):
        self.commit("chore: start", {"README.md": "x"})
        self.commit("refactor: tidy orders", {"src/orders.py": "y"})
        self.commit("docs: explain orders", {"docs/orders.md": "x"})
        self.assertEqual(findings(self.root, "HEAD")[0], [])

    def test_only_the_range_is_checked(self):
        base = self.commit("feat: add orders", {"src/orders.py": "x"})
        self.commit("feat: add refunds", {"src/refunds.py": "x", "tests/test_refunds.py": "x"})
        self.assertEqual(findings(self.root, f"{base}..HEAD")[0], [])

    def test_merge_commits_are_skipped(self):
        self.commit("chore: start", {"README.md": "x"})
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: add refunds", {"src/refunds.py": "x", "tests/test_refunds.py": "x"})
        self.git("checkout", "-q", "-")
        self.commit("feat: add orders", {"src/orders.py": "x", "tests/test_orders.py": "x"})
        self.git("merge", "-q", "--no-ff", "--no-edit", "side")
        failures, _, checked = findings(self.root, "HEAD")
        self.assertEqual((failures, checked), ([], 3))

    def assertRejected(self, files: dict[str, str]) -> None:
        self.commit("feat: change orders", {"src/orders.ts": "y", **files})
        failures = findings(self.root, "HEAD~1..HEAD")[0]
        self.assertEqual(len(failures), 1, failures)

    TEST = 'it("a", () => { expect(f()).toBe(1); });\n'

    def test_a_deleted_test_does_not_count(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST, "src/orders.ts": "x"})
        (self.root / "tests/a.test.ts").unlink()
        self.assertRejected({})

    def test_a_test_removed_from_a_file_does_not_count(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST * 2})
        self.assertRejected({"tests/a.test.ts": self.TEST})

    def test_a_moved_test_does_not_count(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST})
        (self.root / "tests/a.test.ts").unlink()
        self.assertRejected({"tests/b.test.ts": self.TEST})

    def test_a_comment_or_whitespace_does_not_count(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST, "tests/test_b.py": "x = 1\n"})
        self.assertRejected({"tests/a.test.ts": "// touched\n\n  " + self.TEST,
                             "tests/test_b.py": "x = 1  # touched\n"})

    def test_a_test_that_proves_nothing_does_not_count(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST})
        for useless in ('it("b", () => {});', 'it("b", () => { expect(true).toBe(true); });',
                        'it.skip("b", () => { expect(g()).toBe(1); });'):
            with self.subTest(useless):
                self.assertRejected({"tests/a.test.ts": self.TEST + useless + "\n",
                                     "src/x.ts": useless})

    def test_a_changed_expectation_counts(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST})
        self.commit("fix: correct f", {"tests/a.test.ts": self.TEST.replace("(1)", "(2)")})
        self.assertEqual(findings(self.root, "HEAD")[0], [])

    def test_a_known_defect_promoted_to_a_test_counts(self):
        self.commit("chore: start", {"tests/a.test.ts": self.TEST.replace("it(", "it.failing(")})
        self.commit("fix: correct f", {"tests/a.test.ts": self.TEST})
        self.assertEqual(findings(self.root, "HEAD")[0], [])

    def test_a_changed_binary_fixture_counts(self):
        self.commit("chore: start", {"README.md": "x"})
        (self.root / "tests").mkdir()
        (self.root / "tests/scan.png").write_bytes(b"\x89PNG\x00\xff")
        self.commit("feat: read scans", {"src/scan.ts": "x"})
        self.assertEqual(findings(self.root, "HEAD")[0], [])

    def test_patterns_come_from_the_repository_and_their_edits_are_reported(self):
        self.commit("chore: start", {"README.md": "x"})
        self.commit("chore: count checks as tests", {".bioeksen/test-paths": "checks/*\n"})
        self.commit("feat: add a check", {"checks/orders.txt": "x"})
        failures, notices, _ = findings(self.root, "HEAD")
        self.assertEqual(failures, [])
        self.assertTrue(any("test-paths" in n for n in notices), notices)

    def test_a_commit_from_a_history_moved_into_a_monorepo_is_not_checked(self):
        # A history moved in with git filter-repo: an app's own id file, no root
        # one, and a feat commit from before the rule.
        self.commit("feat: an old feature", {"apps/bio-kys/.bioeksen/software-id": "bio-kys\n",
                                             "apps/bio-kys/src/x.ts": "x"})
        failures, notices, _ = findings(self.root, "HEAD")
        self.assertEqual(failures, [])
        self.assertTrue(any("predates" in n for n in notices), notices)


if __name__ == "__main__":
    unittest.main()
