"""check_levels.py: a change marked small is small, and a high-risk path is seen."""
import contextlib
import importlib
import io

from check_levels import SMALL_LINES, main
from tests.repository import RepositoryTest

LINES = "".join(f"x{n} = {n}\n" for n in range(200))
SMALL = "Risk-Level: small"


class LevelTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.base = self.commit("chore: initial commit\n\nChange-Id: app-20261008T100000Z-aaaa\n",
                                {"src/app.py": LINES, "src/other.py": LINES,
                                 "docs/specs/widgets.md": "| DEC-001 | One a day |\n",
                                 "db/migrations/001.sql": "create table a (b int);\n"})
        self.first = self.base

    def change(self, subject: str, files: dict[str, str], *trailers: str) -> None:
        self.commit("\n".join([subject, "", "Change-Id: app-20261008T100000Z-bbbb", *trailers]),
                    files)

    def check(self, revisions: str | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = main(["--range", revisions or f"{self.base}..HEAD", "--root", str(self.root)])
        return status, out.getvalue()

    def assertRefused(self, *said: str):
        status, out = self.check()
        self.assertEqual(status, 1, out)
        for text in said:
            self.assertIn(text, out)

    def assertPasses(self) -> str:
        status, out = self.check()
        self.assertEqual(status, 0, out)
        return out

    @staticmethod
    def edited(count: int, start: int = 0) -> str:
        """The file with count lines changed, each one line removed and one added."""
        lines = LINES.splitlines(keepends=True)
        for n in range(start, start + count):
            lines[n] = f"y{n} = {n}\n"
        return "".join(lines)

    def test_a_few_lines_are_small(self):
        self.change("fix: x", {"src/app.py": self.edited(SMALL_LINES // 2)}, SMALL)
        self.assertPasses()

    def test_more_lines_than_the_limit_are_not_small(self):
        self.change("fix: x", {"src/app.py": self.edited(SMALL_LINES // 2 + 1)}, SMALL)
        self.assertRefused(str(SMALL_LINES + 2), str(SMALL_LINES))

    def test_a_change_split_into_small_commits_is_counted_whole(self):
        half = SMALL_LINES // 2
        self.change("fix: x", {"src/app.py": self.edited(half)}, SMALL)
        self.change("fix: y", {"src/other.py": self.edited(half)}, SMALL)
        self.assertRefused(str(SMALL_LINES * 2))

    def test_tests_prose_and_lockfiles_do_not_count(self):
        self.change("fix: x", {"tests/test_app.py": LINES, "README.md": LINES,
                               "package-lock.json": LINES, "web/pnpm-lock.yaml": LINES,
                               "src/app.py": self.edited(1)}, SMALL)
        self.assertPasses()

    def test_a_generated_file_does_not_count(self):
        self.change("fix: x", {"src/client.py": "# Code generated. DO NOT EDIT.\n" + LINES}, SMALL)
        self.assertPasses()

    def test_a_file_that_only_now_says_it_is_generated_counts(self):
        self.change("refactor: x", {"src/app.py": "# Do not edit without asking.\n"
                                    + self.edited(100)}, SMALL)
        self.assertRefused(str(SMALL_LINES))

    def test_a_deleted_or_moved_file_is_counted_by_its_changed_lines(self):
        self.git("mv", "src/app.py", "src/moved.py")
        self.change("refactor: x", {}, SMALL)
        self.assertPasses()
        (self.root / "src/other.py").unlink()
        self.change("refactor: y", {}, SMALL)
        self.assertRefused("200")

    def test_a_feature_is_not_small(self):
        self.change("feat: x", {"src/app.py": self.edited(1)}, SMALL)
        self.assertRefused("feat")

    def test_a_feature_that_changes_only_a_value_is(self):
        self.change("feat: x", {"src/app.py": LINES.replace("x3 = 3\n", "x3 = 4\n")},
                    SMALL, "Test-Exempt: config")
        self.assertPasses()

    def test_a_breaking_change_is_not_small(self):
        self.change("fix(app)!: x", {"src/app.py": self.edited(1)}, SMALL,
                    "BREAKING CHANGE: x is gone")
        self.assertRefused("breaking")

    def test_a_changed_specification_is_not_small(self):
        self.change("fix: x", {"src/app.py": self.edited(1),
                               "docs/specs/widgets.md": "| DEC-001 | Two a day |\n"}, SMALL)
        self.assertRefused("docs/specs/widgets.md", "specification")

    def test_a_units_specification_counts_too(self):
        self.change("fix: x", {"apps/web/docs/specs/a.md": "x\n"}, SMALL)
        self.assertRefused("apps/web/docs/specs/a.md")

    def test_wording_in_the_specification_is_for_the_review_to_judge(self):
        self.change("docs: x", {"docs/specs/widgets.md": "| DEC-001 | One each day |\n"}, SMALL)
        out = self.assertPasses()
        self.assertIn("docs/specs/widgets.md", out)

    def test_a_high_risk_path_is_not_small(self):
        for path in ("db/migrations/002.sql", "src/auth/session.py", ".github/workflows/ci.yml",
                     ".gitlab-ci.yml", ".bioeksen/test-paths", ".claude/roles/roles.json",
                     "apps/web/.bioeksen/depends-on", ".claude/agents/reviewer.md",
                     "src/auth.ts", "src/proxy.ts", "src/app/(auth)/login/page.tsx"):
            with self.subTest(path):
                self.git("reset", "-q", "--hard", self.base)
                self.change("chore: x", {path: "x\n"}, SMALL)
                self.assertRefused(path, "high-risk")

    def test_moving_a_file_out_of_a_high_risk_path_is_not_small(self):
        self.git("mv", "db/migrations/001.sql", "old.sql")
        self.change("chore: x", {}, SMALL)
        self.assertRefused("db/migrations/001.sql")

    def test_a_path_that_only_looks_high_risk_is_not(self):
        self.change("fix: x", {"src/authors.py": "x\n", "src/auth/README.md": "x\n"}, SMALL)
        self.assertPasses()

    def test_the_projects_own_paths_add_to_the_built_in_ones(self):
        self.commit("chore: y\n", {".bioeksen/high-risk-paths": "# money\n\nsrc/billing/*\r\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.change("fix: x", {"src/billing/total.py": "x\n"}, SMALL)
        self.assertRefused("src/billing/total.py")
        self.git("reset", "-q", "--hard", self.base)
        self.change("docs: x", {"src/billing/rules.md": "x\n"}, SMALL)
        self.assertRefused("src/billing/rules.md")
        self.git("reset", "-q", "--hard", self.base)
        self.change("fix: x", {"db/migrations/002.sql": "x\n"}, SMALL)
        self.assertRefused("db/migrations/002.sql")

    def test_a_high_risk_path_without_the_level_is_noted_for_the_review(self):
        for trailers in ((), ("Risk-Level: normal",)):
            with self.subTest(trailers):
                self.git("reset", "-q", "--hard", self.base)
                self.change("feat: x", {"db/migrations/002.sql": "x\n"}, *trailers)
                out = self.assertPasses()
                self.assertIn("note:", out)
                self.assertIn("db/migrations/002.sql", out)

    def test_a_high_risk_change_that_says_so_is_not_noted(self):
        self.change("feat!: x", {"db/migrations/002.sql": LINES}, "Risk-Level: high")
        self.assertNotIn("note:", self.assertPasses())

    def test_a_breaking_change_without_the_level_is_noted(self):
        self.change("feat(app)!: x", {"src/app.py": self.edited(1)}, "BREAKING CHANGE: x is gone")
        out = self.assertPasses()
        self.assertIn("note:", out)
        self.assertIn("breaking", out)

    def test_a_change_of_two_levels_is_noted(self):
        self.change("fix: x", {"src/app.py": self.edited(1)}, SMALL)
        self.change("feat: y", {"src/other.py": self.edited(60)})
        out = self.assertPasses()
        self.assertIn("note:", out)
        self.assertIn("highest", out)

    def limit(self, spec: str, new: str = "8888", *trailers: str) -> None:
        self.git("reset", "-q", "--hard", self.base)
        self.commit("docs: y\n", {"docs/specs/limits.md": spec, "src/limits.py": "most = 9999\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.change("fix: x", {"src/limits.py": f"most = {new}\n"}, SMALL,
                    *(trailers or ("Test-Exempt: config",)))

    def test_a_value_the_specification_states_is_not_small_as_configuration(self):
        for stated in ("At most 9999 are kept.", "At most 9,999 are kept.", "From 1-9999.",
                       "At most 9999 are kept. It answers 8888.", "At most 9999MB."):
            with self.subTest(stated):
                self.limit(f"# Limits\n\n{stated}\n")
                self.assertRefused("9999", "docs/specs/limits.md:3", "states")

    def test_a_value_put_back_to_what_the_specification_states_is_small(self):
        self.limit("At most 8888.\n")
        self.assertNotIn("states", self.assertPasses())

    def test_a_changed_value_is_seen_however_it_is_written(self):
        for before, after, spec in (("most = 120\n", "most = 200  # was 120\n", "120 are kept"),
                                    ("a = 120\nb = 120\n", "a = 120\nb = 200\n", "120 are kept"),
                                    ('most = "500MB"\n', 'most = "900MB"\n', "500 MB are kept"),
                                    ("most = 12.75\n", "most = 14.25\n", "costs 12.75 each")):
            for name in ("src/m.py", "conf/m.conf"):
                with self.subTest(before, name=name):
                    self.git("reset", "-q", "--hard", self.first)
                    self.commit("docs: y\n", {name: before, "docs/specs/m.md": spec + "\n"})
                    self.base = self.git("rev-parse", "HEAD").strip()
                    self.change("fix: x", {name: after}, SMALL, "Test-Exempt: config")
                    self.assertRefused("states", "docs/specs/m.md:1")

    def test_a_changed_value_is_seen_in_an_option_and_a_moved_file(self):
        self.commit("docs: y\n", {"a.conf": "--most=120\n" + LINES, "docs/specs/m.md": "120\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("mv", "a.conf", "b.conf")
        self.change("fix: x", {"b.conf": "--most=200\n" + LINES}, SMALL, "Test-Exempt: config")
        self.assertRefused("120", "states")

    def test_a_date_and_a_percentage_are_no_value_the_specification_states(self):
        self.commit("docs: y\n", {"src/m.py": "year = 2026\nwidth = 100\n",
                                  "docs/specs/m.md": "On 2026-12-28, 100% and 100 % of lines.\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.change("fix: x", {"src/m.py": "year = 2027\nwidth = 140\n"}, SMALL,
                    "Test-Exempt: config")
        self.assertNotIn("states", self.assertPasses())

    def test_a_range_is_never_an_option_of_git(self):
        for name in ("check_levels", "check_tests", "check_project", "commit_msg"):
            for option in (["--range"], ["--range", "HEAD", "--main"]):
                if name != "check_tests" and len(option) > 1:
                    continue
                with self.subTest(name, option=option):
                    with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(
                            SystemExit) as stopped:
                        importlib.import_module(name).main(
                            [*option[:-1], f"{option[-1]}=--output=src/app.py",
                             *([] if name == "commit_msg" else ["--root", str(self.root)])])
                    self.assertEqual(stopped.exception.code, 2)
        self.assertEqual((self.root / "src/app.py").read_text(encoding="utf-8"), LINES)

    def test_a_value_no_rule_states_is_small(self):
        for spec in ("At most 10 are kept.\n", "See DEC-9999 and x9999.\n", "It is 19999.\n"):
            with self.subTest(spec):
                self.limit(spec)
                self.assertNotIn("states", self.assertPasses())

    def test_a_stated_value_a_tested_fix_or_a_moved_line_changes_is_only_noted(self):
        self.limit("At most 9999 are kept.\n", "8888", "Test-Exempt: docs")
        self.assertIn("docs/specs/limits.md:1", self.assertPasses())
        self.limit("At most 9999 are kept.\n", "9999  # as before")
        self.assertNotIn("states", self.assertPasses())

    def test_a_short_value_is_only_noted(self):
        self.commit("docs: y\n", {"docs/specs/a.md": "At most 3 are kept.\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.change("fix: x", {"src/app.py": LINES.replace("x3 = 3\n", "x3 = 7\n")}, SMALL,
                    "Test-Exempt: config")
        self.assertIn("docs/specs/a.md:1", self.assertPasses())

    def test_a_small_change_is_told_when_the_project_lists_no_high_risk_path(self):
        self.change("fix: x", {"src/app.py": self.edited(1)}, SMALL)
        self.assertIn(".bioeksen/high-risk-paths", self.assertPasses())
        self.git("reset", "-q", "--hard", self.base)
        self.commit("chore: y\n", {".bioeksen/high-risk-paths": "# none\n"})
        self.base = self.git("rev-parse", "HEAD").strip()
        self.change("fix: x", {"src/app.py": self.edited(1)}, SMALL)
        self.assertNotIn(".bioeksen/high-risk-paths", self.assertPasses())

    def test_a_level_outside_the_final_paragraph_is_no_claim(self):
        self.commit("fix: x\n\nRisk-Level: small\n\nChange-Id: app-20261008T100000Z-bbbb\n",
                    {"src/app.py": self.edited(60)})
        self.assertPasses()

    def test_a_binary_file_has_no_lines(self):
        (self.root / "logo.png").write_bytes(b"\0\1\2")
        self.change("fix: x", {}, SMALL)
        self.assertPasses()
