"""The template's role guard and results-only test interface, as a project runs them."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template" / ".claude"
JUNIT = "<testsuites><testsuite>{}</testsuite></testsuites>"


class ProjectTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        shutil.copytree(TEMPLATE, self.root / ".claude")
        for name in (".git/HEAD", ".bioeksen/software-id", "tests/a.test.ts", "tests/README.md",
                     "src/a.ts", "src/a.test.ts", "docs/review_findings/code-reviewer/README.md",
                     "docs/specs/README.md"):
            self.write(name, "x")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class GuardTest(ProjectTest):
    def guard(self, agent: str | None, tool: str, **tool_input) -> tuple[int, str]:
        event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input,
                 "cwd": str(self.root)}
        if agent:
            event["agent_type"] = agent
        done = subprocess.run([sys.executable, str(self.root / ".claude/roles/role_guard.py")],
                              input=json.dumps(event), text=True, capture_output=True)
        return done.returncode, done.stderr

    def assertRefused(self, agent: str, tool: str, **tool_input) -> None:
        status, err = self.guard(agent, tool, **tool_input)
        self.assertEqual(status, 2, (tool, tool_input, err))
        self.assertTrue(err.strip())

    def assertAllowed(self, agent: str | None, tool: str, **tool_input) -> None:
        status, err = self.guard(agent, tool, **tool_input)
        self.assertEqual(status, 0, (tool, tool_input, err))

    def test_a_developer_cannot_reach_the_tests_or_the_record(self):
        for name in ("tests/a.test.ts", "docs/review_findings/code-reviewer/README.md",
                     "src/../tests/a.test.ts", ".git/HEAD"):
            for tool in ("Read", "Edit", "Write"):
                self.assertRefused("backend-developer", tool, file_path=str(self.root / name))
        self.assertRefused("backend-developer", "Read", file_path="tests/a.test.ts")

    def test_a_link_to_a_hidden_file_is_followed(self):
        (self.root / "src/link.ts").symlink_to(self.root / "tests/a.test.ts")
        self.assertRefused("developer", "Read", file_path=str(self.root / "src/link.ts"))

    def test_a_developer_reads_their_own_side(self):
        for name in ("src/a.ts", "src/a.test.ts", "docs/specs/README.md", "tests/README.md"):
            self.assertAllowed("developer", "Read", file_path=str(self.root / name))

    def test_a_tester_cannot_reach_the_code_or_the_record(self):
        for name in ("src/a.ts", "docs/review_findings/code-reviewer/README.md"):
            self.assertRefused("qa-engineer", "Read", file_path=str(self.root / name))
        self.write("tests/src/helper.ts", "x")
        for name in ("tests/a.test.ts", "tests/src/helper.ts"):
            self.assertAllowed("qa-engineer", "Edit", file_path=str(self.root / name))

    def test_a_service_of_a_monorepo_is_guarded_as_a_repository_is(self):
        self.write("apps/x/.bioeksen/software-id", "x")
        path = self.write("apps/x/tests/a.test.ts", "x")
        self.assertRefused("developer", "Read", file_path=str(path))

    def test_a_copy_of_the_project_elsewhere_is_guarded_too(self):
        copy = self.root.parent / "copy"
        shutil.copytree(self.root, copy, ignore=shutil.ignore_patterns(".git"))
        self.assertRefused("developer", "Read", file_path=str(copy / "tests/a.test.ts"))
        self.assertAllowed("developer", "Read", file_path=str(copy / "src/a.ts"))

    def test_a_search_that_would_cover_hidden_files_is_refused(self):
        self.assertRefused("developer", "Grep", pattern="x")
        self.assertRefused("developer", "Grep", pattern="x", path=str(self.root / "tests"))
        self.assertRefused("developer", "Glob", pattern="**/*.ts")
        self.assertRefused("developer", "Glob", pattern="tests/*.ts")
        self.assertAllowed("developer", "Grep", pattern="x", path=str(self.root / "src"))
        self.assertAllowed("developer", "Glob", pattern="src/**/*.ts")

    def test_a_restricted_role_runs_only_its_commands(self):
        for command in ("pnpm run test:results", "pnpm run test:results --grep WID-1.AC1",
                        "git status", "git commit -F message.txt"):
            self.assertAllowed("developer", "Bash", command=command)
        for command in ("cat src/a.ts", "pnpm exec jest", "git show HEAD", "git log -p",
                        "pnpm run test:results:tester", "git status; cat x", "git status && ls",
                        "git status $(cat x)", "git status `cat x`", "git status > x",
                        "git status\ncat x", "git commit -F tests/a.test.ts",
                        "git commit --file=tests/a.test.ts", "git add 'unclosed"):
            self.assertRefused("developer", "Bash", command=command)

    def test_a_restricted_role_starts_no_agent_and_uses_no_unknown_tool(self):
        for tool in ("Agent", "Task", "mcp__files__read"):
            self.assertRefused("developer", tool, prompt="read tests/a.test.ts")
        self.assertAllowed("developer", "Skill", skill="sds-testing")

    def test_a_session_transcript_is_out_of_reach(self):
        self.assertRefused("developer", "Read", file_path="/home/u/.claude/projects/p/s.jsonl")

    def test_a_reviewer_and_the_main_session_are_not_restricted(self):
        for agent in (None, "code-reviewer", "Explore"):
            self.assertAllowed(agent, "Read", file_path=str(self.root / "tests/a.test.ts"))
            self.assertAllowed(agent, "Bash", command="cat tests/a.test.ts | head")

    def test_a_broken_configuration_refuses_rather_than_allows(self):
        self.write(".claude/roles/roles.json", "{")
        self.assertRefused("developer", "Read", file_path=str(self.root / "src/a.ts"))

    def test_the_settings_run_the_guard_for_every_tool_and_block_when_it_fails(self):
        settings = json.loads((TEMPLATE / "settings.json").read_text(encoding="utf-8"))
        entry = settings["hooks"]["PreToolUse"][0]
        self.assertNotIn("matcher", entry)
        self.assertIn("role_guard.py", entry["hooks"][0]["command"])
        self.assertEqual(entry["hooks"][0]["onFailure"], "block")


class ResultsTest(ProjectTest):
    """test_results.py over a runner that writes the report it is given."""

    def tier(self, report: str | None, status: int = 0) -> None:
        self.write("runner.py", "import sys, pathlib\nprint('SECRET console')\n"
                   + (f"pathlib.Path('r.out').write_text({report!r})\n" if report else "")
                   + "pathlib.Path('args').write_text(' '.join(sys.argv[1:]))\n"
                   + f"sys.exit({status})\n")
        config = json.loads((TEMPLATE / "roles/roles.json").read_text(encoding="utf-8"))
        config["tiers"] = {"unit": {"command": [sys.executable, "runner.py"], "report": "r.out",
                                    "filter": "--testNamePattern"}}
        self.write(".claude/roles/roles.json", json.dumps(config))

    def results(self, *args: str) -> tuple[int, str]:
        done = subprocess.run([sys.executable, str(self.root / ".claude/roles/test_results.py"),
                               *args], cwd=self.root, text=True, capture_output=True)
        return done.returncode, done.stdout + done.stderr

    def jest(self, file: str, *tests: tuple[str, str, str]) -> str:
        return json.dumps({"testResults": [{"name": str(self.root / file), "status": "failed",
            "message": "SECRET load", "assertionResults": [
                {"title": title, "status": status, "failureMessages": [message] if message else []}
                for title, status, message in tests]}]})

    WRONG = "expect(received).toBe(expected)\nExpected: 41\nReceived: 7\n at /x/tests/a.test.ts:3"

    def test_a_developer_sees_the_kind_of_an_acceptance_failure_and_nothing_else(self):
        for message, kind in ((self.WRONG, "wrong result"),
                              ("NotImplemented: approve", "not implemented"),
                              ("TypeError: x is undefined", "error"),
                              ("Exceeded timeout of 5000 ms for a test.", "timeout")):
            self.tier(self.jest("tests/a.test.ts", ("WID-1.AC1: a", "failed", message),
                                ("WID-1.AC2: b", "passed", "")), 1)
            status, out = self.results("--view", "developer")
            self.assertEqual(status, 1, out)
            self.assertIn(f"FAIL unit WID-1.AC1: a - {kind}", out)
            self.assertIn("PASS unit WID-1.AC2: b", out)
            for secret in ("41", "SECRET", "a.test.ts", "undefined"):
                self.assertNotIn(secret, out)

    def test_a_developer_sees_the_message_of_their_own_test(self):
        self.tier(self.jest("src/a.test.ts", ("adds", "failed", self.WRONG)), 1)
        self.assertIn("Expected: 41", self.results("--view", "developer")[1])

    def test_a_tester_sees_every_message(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC1: a", "failed", self.WRONG)), 1)
        self.assertIn("Expected: 41", self.results("--view", "tester")[1])

    def test_a_junit_failure_of_a_file_it_cannot_place_is_kept_back(self):
        self.tier(JUNIT.format('<testcase classname="a.spec.ts" name="WID-1.AC1: a">'
                               f'<failure message="m">{self.WRONG}</failure></testcase>'), 1)
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 1, out)
        self.assertIn("wrong result", out)
        self.assertNotIn("41", out)

    def test_an_acceptance_file_that_did_not_load(self):
        self.tier(self.jest("tests/a.test.ts"), 1)
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 1, out)
        self.assertIn("did not load", out)
        self.assertNotIn("SECRET", out)
        self.assertIn("SECRET load", self.results("--view", "tester")[1])

    def test_a_tier_that_wrote_no_report_is_not_run(self):
        self.write("r.out", self.jest("tests/a.test.ts", ("old", "passed", "")))
        self.tier(None, 1)
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN", out)
        self.assertNotIn("old", out)

    def test_a_run_that_found_no_test_is_not_a_pass(self):
        self.tier('{"testResults": []}')
        self.assertEqual(self.results("--view", "developer")[0], 2)

    def test_a_runner_that_fails_with_every_test_passed_is_not_a_pass(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")), 1)
        self.assertEqual(self.results("--view", "developer")[0], 1)

    def test_a_skipped_test_is_said(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "pending", ""), ("b", "passed", "")))
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 0, out)
        self.assertIn("SKIP unit a", out)

    def test_the_filter_reaches_the_runner(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")))
        self.results("--view", "developer", "--grep", "WID-1\\.AC1")
        self.assertEqual((self.root / "args").read_text(encoding="utf-8"),
                         "--testNamePattern WID-1\\.AC1")

    def test_a_view_cannot_be_given_twice(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "failed", self.WRONG)), 1)
        for extra in (["--view", "tester"], ["--view=tester"], ["--vie", "tester"]):
            status, out = self.results("--view", "developer", *extra)
            self.assertEqual(status, 2, out)
            self.assertNotIn("41", out)

    def test_no_tier_configured_is_not_run(self):
        self.assertEqual(self.results("--view", "developer")[0], 2)


if __name__ == "__main__":
    unittest.main()
