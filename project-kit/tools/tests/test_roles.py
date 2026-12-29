"""The template's role guard and results-only test interface, as a project runs them."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def configure(self, **values) -> dict:
        """Change roles.json as a project does."""
        path = self.root / ".claude/roles/roles.json"
        config = {**json.loads(path.read_text(encoding="utf-8")), **values}
        path.write_text(json.dumps(config), encoding="utf-8")
        return config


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

    def test_the_runners_report_is_out_of_reach(self):
        config = json.loads((self.root / ".claude/roles/roles.json").read_text(encoding="utf-8"))
        config["tiers"] = {"unit": {"command": ["x"], "report": "out/unit.json", "filter": "-t"}}
        self.write(".claude/roles/roles.json", json.dumps(config))
        for name in ("out/unit.json", ".test-results/e2e.xml", "test-results/a/error-context.md",
                     "playwright-report/index.html"):
            path = str(self.write(name, "Expected: 41"))
            for agent in ("developer", "tester"):
                self.assertRefused(agent, "Read", file_path=path)

    def test_a_role_writes_only_its_own_side(self):
        for name in (".claude/roles/roles.json", ".claude/roles/test_results.py", "package.json",
                     ".claude/settings.json", "vitest.config.ts", ".bioeksen/test-order",
                     "CLAUDE.md", ".github/workflows/ci.yml", "docs/specs/README.md",
                     "src/.bioeksen/software-id", "src/.claude/settings.json"):
            for agent in ("developer", "tester"):
                for tool in ("Write", "Edit"):
                    self.assertRefused(agent, tool, file_path=str(self.root / name))
        self.assertAllowed("developer", "Read", file_path=str(self.root / "package.json"))
        self.assertAllowed("developer", "Write", file_path=str(self.root / "src/new/b.ts"))
        self.assertAllowed("tester", "Write", file_path=str(self.root / "tests/b.test.ts"))
        self.assertRefused("developer", "Write",
                           file_path=str(Path.home() / ".claude/settings.json"))

    def test_a_scratch_file_may_be_written(self):
        path = str(Path(tempfile.gettempdir()) / "message.txt")
        self.assertAllowed("developer", "Write", file_path=path)

    def test_git_shows_no_staged_content(self):
        for command in ("git status -vv", "git status -v", "git status --verbose",
                        "git commit --dry-run -v", "git commit -v -m x", "git commit -vm x",
                        "git commit -p", "git commit --verb -m x", "git add -p", "git add -n .",
                        "git commit --no-verify -m x", "git commit --amend -m x",
                        "git -C . status", "git commit"):
            self.assertRefused("developer", "Bash", command=command)
        for command in ("git status --short", "git add -A", "git add src/a.ts"):
            self.assertAllowed("developer", "Bash", command=command)

    def test_a_normal_commit_message_is_accepted(self):
        message = ("feat(bookings): refuse a full shelf\n\nThe shelf's limit; see {x} & <y> | 5 > 3.\n\n"
                   "Change-Id: a-1\nCo-Authored-By: A <a@example.invalid>")
        for command in (f'git commit -m "{message}"', "git commit -m 'fix: a $5 `limit`'",
                        "git commit -m 'fix: a' -m 'tests'", 'git commit --message="feat(a): b"'):
            self.assertAllowed("developer", "Bash", command=command)

    def test_quotes_do_not_hide_shell_syntax(self):
        for command in ('git commit -m "$(cat tests/a.test.ts)"', 'git commit -m "`id`"',
                        "git commit -m 'a' ; id", "git commit -m 'a'$(id)", "git commit -m a\\\nid",
                        'git add "tes\\\nts/a.test.ts"',
                        "git add src/*.ts", "git commit -m \"a\\\"\" ; id", "git status #x"):
            self.assertRefused("developer", "Bash", command=command)

    def test_a_command_without_a_star_takes_no_arguments(self):
        self.assertAllowed("developer", "Bash", command="pnpm run typecheck")
        for command in ("pnpm run typecheck --showConfig", "pnpm run lint --format json tests",
                        "pnpm run lint --output-file .claude/roles/roles.json"):
            self.assertRefused("developer", "Bash", command=command)

    def test_a_role_runs_the_scripts_the_skills_ask_of_it(self):
        base = self.root / ".bioeksen-sds/plugins/bioeksen-sds/skills"
        for skill, name in (("sds-commit", "mint_change_id"), ("sds-project", "read_facts"),
                            ("sds-project", "check_comments"), ("sds-testing", "scan_tests")):
            script = self.write(f"{base.relative_to(self.root)}/{skill}/scripts/{name}.py", "x")
            for agent in ("developer", "tester"):
                self.assertAllowed(agent, "Bash", command=f'python3 "{script}"')
        self.assertAllowed("developer", "Bash", command=f"python3 {script} src")
        for given in ("tests", "."):
            self.assertRefused("developer", "Bash", command=f"python3 {script} {given}")
        elsewhere = self.write("src/skills/sds-testing/scripts/scan_tests.py", "x")
        other = self.write(f"{base.relative_to(self.root)}/sds-x/scripts/other.py", "x")
        for path in (elsewhere, other):
            self.assertRefused("developer", "Bash", command=f"python3 {path}")

    def test_a_role_runs_the_checks_its_skills_ask_of_it(self):
        def kit(name: str) -> str:
            return f"python3 {self.write('.bioeksen-sds/' + name, 'x')}"

        service = "plugins/bioeksen-sds/skills/sds-testing/scripts/check_service.py"
        for agent in ("developer", "code-reviewer"):
            self.assertAllowed(agent, "Bash",
                               command=f"{kit(service)} --base-url http://localhost:8080")
        for agent in ("developer", "code-reviewer"):
            self.assertAllowed(agent, "Bash", command=f"{kit('project-kit/conformance/check_service.py')}"
                               " --base-url http://localhost:8080")
        for name in ("project-kit/tools/commit_msg.py", "project-kit/conformance/other.py"):
            self.assertRefused("code-reviewer", "Bash", command=f"{kit(name)} --hook src/a.ts")
        own = self.write("src/project-kit/conformance/check_service.py", "x")
        self.assertRefused("code-reviewer", "Bash", command=f"python3 {own}")

    def test_a_role_deletes_only_a_file_of_its_own_side(self):
        self.write("src/app/[id]/page.ts", "x")
        for agent, own in (("developer", "src/a.ts"), ("developer", "'src/app/[id]/page.ts'"),
                           ("tester", "tests/a.test.ts")):
            for given in (own, f"-f {own}", f"-q -- {own}"):
                self.assertAllowed(agent, "Bash", command=f"git rm {given}")
        for given in ("tests/a.test.ts", "package.json", "docs/specs/README.md", "src", "-r src",
                      "src/a.ts tests/a.test.ts", "'src/*'", "':(glob)**'", "'tests/*'", "",
                      "--cached src/a.ts", "--pathspec-from-file=src/a.ts", ".claude/roles/roles.json",
                      "src/../tests/a.test.ts"):
            self.assertRefused("developer", "Bash", command=f"git rm {given}")
        for link, leads_to, agent in (("tests/link.ts", "src/a.ts", "developer"),
                                      ("src/link.ts", "tests/a.test.ts", "developer")):
            (self.root / link).symlink_to(self.root / leads_to)
            self.assertRefused(agent, "Bash", command=f"git rm {link}")
        for command in ("git rm src/a.ts", "rm src/a.ts"):
            self.assertRefused("code-reviewer", "Bash", command=command)

    def test_a_role_reads_back_the_message_of_the_last_commit_alone(self):
        for agent in ("developer", "tester"):
            for given in ("", " --oneline", " --format=%B"):
                self.assertAllowed(agent, "Bash", command=f"git log -1{given}")
            for command in ("git log", "git log --oneline", "git log -2", "git log -1 -p",
                            "git log -1 --stat", "git log -1 HEAD~3", "git log -1 -- tests",
                            "git log -1 -n 5", "git log -1 --all", "git log -1 -5"):
                self.assertRefused(agent, "Bash", command=command)

    def test_an_installed_plugins_scripts_run_too(self):
        home = self.root.parent / "home"
        script = home / "plugins/cache/m/bioeksen-sds/1/skills/sds-commit/scripts/mint_change_id.py"
        script.parent.mkdir(parents=True)
        script.write_text("x", encoding="utf-8")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(home)}):
            self.assertAllowed("developer", "Bash", command=f"python3 {script}")

    def test_a_developer_builds_and_proves(self):
        for command in ("pnpm run build", "pnpm run test:prove new",
                        "pnpm run test:prove run /tmp/sds-prove-x --grep adds"):
            self.assertAllowed("developer", "Bash", command=command)

    def test_a_restricted_role_starts_no_agent_and_uses_no_unknown_tool(self):
        for tool in ("Agent", "Task", "mcp__files__read"):
            self.assertRefused("developer", tool, prompt="read tests/a.test.ts")
        self.assertAllowed("developer", "Skill", skill="sds-testing")

    def test_a_session_transcript_is_out_of_reach(self):
        self.assertRefused("developer", "Read", file_path="/home/u/.claude/projects/p/s.jsonl")

    def test_an_agent_no_role_names_and_the_main_session_are_not_restricted(self):
        for agent in (None, "planner", "Explore"):
            self.assertAllowed(agent, "Read", file_path=str(self.root / "tests/a.test.ts"))
            self.assertAllowed(agent, "Bash", command="cat tests/a.test.ts | head")

    def test_a_reviewer_reads_both_sides(self):
        shutil.rmtree(self.root / ".git")
        self.write(".git", "gitdir: elsewhere")  # as in a worktree
        for name in ("src/a.ts", "tests/a.test.ts", "docs/review_findings/db-reviewer/README.md"):
            self.assertAllowed("code-reviewer", "Read", file_path=str(self.root / name))
        self.assertAllowed("db-reviewer", "Grep", pattern="x")
        self.assertAllowed("code-reviewer", "Glob", pattern="**/*.ts")
        self.assertRefused("code-reviewer", "Read", file_path=str(self.root / ".git"))

    def test_a_reviewer_writes_only_its_own_record(self):
        for name in ("src/a.ts", "src/new.ts", "tests/a.test.ts", "package.json", "docs/specs/README.md",
                     ".claude/roles/roles.json", "docs/review_findings/db-reviewer/README.md"):
            for tool in ("Write", "Edit"):
                self.assertRefused("code-reviewer", tool, file_path=str(self.root / name))
        for agent in ("code-reviewer", "db-reviewer", "plugin:db-reviewer"):
            name = agent.rsplit(":", 1)[-1]
            self.assertAllowed(agent, "Write", file_path=str(
                self.root / f"docs/review_findings/{name}/review_a1b2c3.md"))
        self.assertRefused("*-reviewer", "Write", file_path=str(
            self.root / "docs/review_findings/db-reviewer/README.md"))

    def test_a_reviewer_breaks_rules_only_in_a_copy(self):
        copy = Path(tempfile.mkdtemp(prefix="sds-prove-")).resolve()
        self.addCleanup(shutil.rmtree, copy, True)
        shutil.copytree(self.root, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
        (copy / "node_modules").symlink_to(self.root / "src", target_is_directory=True)
        for name in ("src/a.ts", "db/migrations/1.sql", "tests/a.test.ts"):
            self.assertAllowed("code-reviewer", "Edit", file_path=str(copy / name))
        for name in ("node_modules/a.ts", ".claude/roles/roles.json"):
            self.assertRefused("code-reviewer", "Edit", file_path=str(copy / name))
        self.assertRefused("developer", "Edit", file_path=str(copy / "db/migrations/1.sql"))

    def test_a_reviewer_runs_only_what_changes_nothing(self):
        for command in ("git status --short", "git diff -M abc123", "git show HEAD:src/a.ts",
                        "git log --oneline --no-merges abc..HEAD", "git diff HEAD~1 -- src",
                        "git rev-parse HEAD", "git merge-base --is-ancestor abc HEAD",
                        "pnpm run typecheck", "pnpm run test:results:tester --grep WID-1.AC1",
                        "pnpm run test:prove:reviewer new",
                        "pnpm run test:prove:reviewer new --at v0.1.0"):
            self.assertAllowed("code-reviewer", "Bash", command=command)
        for command in ("echo x > src/a.ts", "sed -i s/a/b/ src/a.ts", "tee src/a.ts",
                        "git diff --output=src/a.ts", "git log -p --output src/a.ts",
                        "git show --outp=src/a.ts", "git checkout src/a.ts", "git stash",
                        "git commit -m x", "git add -A", "git reset --hard", "pnpm run build",
                        "cd ~root", "git diff ~/x", "git -c alias.x=!id x"):
            self.assertRefused("code-reviewer", "Bash", command=command)

    def test_a_reviewer_runs_the_records_scripts(self):
        base = ".bioeksen-sds/plugins/bioeksen-sds/skills"
        for skill, name in (("sds-reviewing", "review_record"), ("sds-planning", "check_specs"),
                            ("sds-testing", "scan_tests")):
            script = self.write(f"{base}/{skill}/scripts/{name}.py", "x")
            self.assertAllowed("code-reviewer", "Bash", command=f"python3 {script} --tests tests")
            self.assertRefused("developer", "Bash", command=f"python3 {script} --tests tests")

    def test_a_reviewer_closes_only_its_own_record(self):
        script = self.write(".bioeksen-sds/plugins/bioeksen-sds/skills/sds-reviewing/scripts/"
                            "review_record.py", "x")
        run, own = f"python3 {script}", "docs/review_findings/code-reviewer"
        other = "docs/review_findings/db-reviewer"
        for given in (f"close --record {own} a1", f"close --record={own} a1", f"close a1 --record {own}",
                      f"check --specs docs/specs --record {own} {other}", f"new --record {own}"):
            self.assertAllowed("code-reviewer", "Bash", command=f"{run} {given}")
        for given in (f"close --record {other} a1", f"close --record={other} a1",
                      f"close a1 --record {other}", f"close --rec {other} a1", f"close --rec={other} a1",
                      f"close --record {own} --record {other} a1", f"close --record {own} --rec={other} a1",
                      f"close --record {own}/../db-reviewer a1", "close --record src a1",
                      f"close --root {other} --record {own} a1", f"-- close --record {other} a1",
                      "close a1", "close --record"):
            self.assertRefused("code-reviewer", "Bash", command=f"{run} {given}")

    def test_a_reviewer_runs_the_kits_checks_and_no_other_role_does(self):
        for name in ("check_levels.py", "check_tests.py", "check_project.py"):
            self.write(f".bioeksen-sds/project-kit/tools/{name}", "x")
            command = f"python3 .bioeksen-sds/project-kit/tools/{name} --range main..HEAD"
            self.assertAllowed("code-reviewer", "Bash", command=command)
            for agent in ("developer", "tester"):
                self.assertRefused(agent, "Bash", command=command)

    def test_a_role_that_does_not_see_every_file_reads_nothing_through_git(self):
        config = json.loads((self.root / ".claude/roles/roles.json").read_text(encoding="utf-8"))
        config["roles"]["developer"]["commands"].append("git diff *")
        self.write(".claude/roles/roles.json", json.dumps(config))
        self.assertRefused("developer", "Bash", command="git diff HEAD")

    def test_a_broken_configuration_refuses_rather_than_allows(self):
        self.write(".claude/roles/roles.json", "{")
        self.assertRefused("developer", "Read", file_path=str(self.root / "src/a.ts"))

    def test_the_settings_run_the_guard_for_every_tool_and_block_when_it_fails(self):
        settings = json.loads((TEMPLATE / "settings.json").read_text(encoding="utf-8"))
        entry = settings["hooks"]["PreToolUse"][0]
        self.assertNotIn("matcher", entry)
        self.assertIn("role_guard.py", entry["hooks"][0]["command"])
        self.assertEqual(entry["hooks"][0]["onFailure"], "block")


class ProveTest(ProjectTest):
    """prove.py: a developer's throwaway copy, without the other side's files."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".git")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.write(".gitignore", "node_modules\n.env\n")
        self.write(".env", "SECRET")
        self.write("node_modules/x/index.js", "x")
        config = json.loads((self.root / ".claude/roles/roles.json").read_text(encoding="utf-8"))
        runner = ("import json, pathlib\nok = pathlib.Path('src/a.ts').read_text() == 'x'\n"
                  "pathlib.Path('r.json').write_text(json.dumps({'testResults': [{'name': "
                  "str(pathlib.Path('src/a.test.ts').resolve()), 'status': 'x', 'assertionResults':"
                  " [{'title': 'own', 'status': 'passed' if ok else 'failed', 'failureMessages': "
                  "['expect 1']}]}]}))\n")
        self.write("runner.py", runner)
        config["tiers"] = {"unit": {"command": [sys.executable, "runner.py"], "report": "r.json",
                                    "filter": "-t"}}
        self.write(".claude/roles/roles.json", json.dumps(config))

    def prove(self, *args: str, role: str = "developer") -> tuple[int, str]:
        done = subprocess.run([sys.executable, str(self.root / ".claude/roles/prove.py"),
                               "--role", role, *args],
                              cwd=self.root, text=True, capture_output=True)
        return done.returncode, done.stdout + done.stderr

    def test_a_rule_is_broken_in_a_copy_and_the_copy_removed(self):
        status, out = self.prove("new")
        self.assertEqual(status, 0, out)
        copy = Path(out.strip().splitlines()[-1])
        self.addCleanup(shutil.rmtree, copy, True)
        self.assertTrue((copy / "node_modules/x/index.js").is_file())
        for hidden in ("tests/a.test.ts", "docs/review_findings", ".env", ".git"):
            self.assertFalse((copy / hidden).exists(), hidden)
        self.assertEqual(self.prove("run", str(copy))[0], 0)
        (copy / "src/a.ts").write_text("broken", encoding="utf-8")
        status, out = self.prove("run", str(copy))
        self.assertEqual(status, 1, out)
        self.assertIn("FAIL unit own", out)
        self.assertEqual((self.root / "src/a.ts").read_text(encoding="utf-8"), "x")
        self.assertEqual(self.prove("remove", str(copy))[0], 0)
        self.assertFalse(copy.exists())
        self.assertTrue((self.root / "node_modules/x/index.js").is_file())

    def test_a_reviewers_copy_holds_both_sides_and_shows_every_message(self):
        runner = self.root / "runner.py"
        runner.write_text(runner.read_text(encoding="utf-8").replace("src/a.test.ts", "tests/a.test.ts")
                          .replace("expect 1", "Expected: 41"), encoding="utf-8")
        status, out = self.prove("new", role="reviewer")
        self.assertEqual(status, 0, out)
        copy = Path(out.strip().splitlines()[-1])
        self.addCleanup(shutil.rmtree, copy, True)
        self.assertTrue((copy / "tests/a.test.ts").is_file())
        self.assertFalse((copy / ".env").exists())
        (copy / "src/a.ts").write_text("broken", encoding="utf-8")
        status, out = self.prove("run", str(copy), role="reviewer")
        self.assertEqual(status, 1, out)
        self.assertIn("Expected: 41", out)
        self.assertNotIn("Expected: 41", self.prove("run", str(copy))[1])
        (copy / "src/a.ts").write_text("x", encoding="utf-8")
        for given, shown in (((), True), (("--failures",), False)):
            status, out = self.prove("run", str(copy), *given, role="reviewer")
            self.assertEqual(status, 0, out)
            self.assertEqual("PASS unit" in out, shown)

    def new(self, *args: str, role: str = "developer") -> Path:
        status, out = self.prove("new", *args, role=role)
        self.assertEqual(status, 0, out)
        copy = Path(out.strip().splitlines()[-1])
        self.addCleanup(shutil.rmtree, copy, True)
        return copy

    def test_the_kits_checkout_is_linked_into_a_copy(self):
        self.write(".gitignore", ".bioeksen-sds/\nnode_modules\n.env\n")
        self.write(".bioeksen-sds/project-kit/x.py", "x")
        copy = self.new()
        self.assertTrue((copy / ".bioeksen-sds").is_symlink())
        self.assertTrue((copy / ".bioeksen-sds/project-kit/x.py").is_file())
        self.assertEqual(self.prove("remove", str(copy))[0], 0)
        self.assertTrue((self.root / ".bioeksen-sds/project-kit/x.py").is_file())

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *args],
                       cwd=self.root, check=True, capture_output=True)

    def test_a_copy_of_an_older_version(self):
        self.write("src/old.ts", "gone later")
        self.write("src/a.ts", "as released")
        self.write("apps/x/.bioeksen/software-id", "x")
        self.write("apps/x/tests/b.test.ts", "Expected: 41")
        (self.root / "src/link.ts").symlink_to("../tests/a.test.ts")
        self.git("add", "-A")
        self.git("commit", "-qm", "feat: x")
        self.git("tag", "v0.1.0")
        shutil.rmtree(self.root / "apps")
        (self.root / "src/old.ts").unlink()
        self.write("src/a.ts", "x")
        self.write("src/new.ts", "x")
        self.write(".bioeksen-sds/project-kit/x.py", "x")
        config = self.configure()
        config["roles"]["reviewer"]["hidden"] = ["tests/**", "docs/**"]
        self.configure(roles=config["roles"])
        copy = self.new("--at", "v0.1.0", role="reviewer")
        self.assertEqual((copy / "src/a.ts").read_text(encoding="utf-8"), "as released")
        self.assertTrue((copy / "src/old.ts").is_file())
        self.assertFalse((copy / "src/new.ts").exists())
        self.assertTrue((copy / "node_modules/x/index.js").is_file())
        self.assertTrue((copy / ".bioeksen-sds/project-kit/x.py").is_file())
        # What the role may not see is today's to say, and not the old version's.
        for hidden in ("tests/a.test.ts", "apps/x/tests/b.test.ts", "docs/specs/README.md",
                       "src/link.ts", ".git"):
            self.assertFalse((copy / hidden).exists(), hidden)
        self.assertEqual((copy / ".claude/roles/roles.json").read_bytes(),
                         (self.root / ".claude/roles/roles.json").read_bytes())
        self.assertEqual(self.prove("run", str(copy), role="reviewer")[0], 1)
        self.assertEqual((self.root / "src/a.ts").read_text(encoding="utf-8"), "x")
        config["roles"]["reviewer"]["hidden"] = []
        self.configure(roles=config["roles"])
        self.assertTrue((self.new("--at", "v0.1.0", role="reviewer") / "tests/a.test.ts").is_file())
        # An older version may keep the acceptance tests where today's paths do not look.
        status, out = self.prove("new", "--at", "v0.1.0")
        self.assertEqual(status, 2, out)
        self.assertNotIn("sds-prove-", out)

    def test_a_version_that_does_not_exist_makes_no_copy(self):
        for given in ("v9.9.9", "--output=x", ""):
            before = set(Path(tempfile.gettempdir()).glob("sds-prove-*"))
            status, out = self.prove("new", f"--at={given}", role="reviewer")
            self.assertEqual(status, 2, out)
            self.assertIn("NOT RUN", out)
            self.assertEqual(set(Path(tempfile.gettempdir()).glob("sds-prove-*")), before)

    def test_the_program_is_started_in_the_copy(self):
        self.write("src/app.py", "import pathlib, sys\nprint(pathlib.Path('src/a.ts').read_text(),"
                                 " sys.argv[1:])\nsys.exit(3)\n")
        self.configure(programs={"app": [sys.executable, "src/app.py"]})
        copy = self.new()
        (copy / "src/a.ts").write_text("broken", encoding="utf-8")
        status, out = self.prove("start", str(copy), "app", "--port", "80", "--grep", "--role", "x")
        self.assertEqual(status, 3, out)
        self.assertIn("broken ['--port', '80', '--grep', '--role', 'x']", out)
        for given in ((str(copy), "other"), (str(copy),), (str(self.root), "app")):
            status, out = self.prove("start", *given)
            self.assertEqual(status, 2, out)
            self.assertIn("NOT RUN", out)

    def test_the_program_is_given_no_file_of_the_project(self):
        self.write("cat.py", "import sys\nprint(open(sys.argv[1].removeprefix('-i')).read())\n")
        self.configure(programs={"app": [sys.executable, "cat.py"]})
        self.write("tests/a.test.ts", "Expected: 41")
        copy = self.new()
        hidden = self.root / "tests/a.test.ts"
        other = self.new(role="reviewer") / "tests/a.test.ts"
        for given in (str(hidden), f"-i{hidden}", f"-vi{hidden}", f"--file={hidden}",
                      os.path.relpath(hidden, copy), f"-vi{os.path.relpath(hidden, copy)}",
                      "-inode_modules/x/../../tests/a.test.ts",
                      str(other), f"-i{other}", f"../{other.parents[1].name}/tests/a.test.ts"):
            status, out = self.prove("start", str(copy), "app", given)
            self.assertEqual(status, 2, out)
            self.assertNotIn("41", out)
        (copy / "own.txt").write_text("own", encoding="utf-8")
        for given in ("own.txt", str(copy / "own.txt")):
            self.assertIn("own", self.prove("start", str(copy), "app", given)[1])

    def test_a_role_cannot_take_another(self):
        for extra in (("--role", "reviewer"), ("--role=reviewer",)):
            status, out = self.prove("new", *extra)
            self.assertEqual(status, 2, out)
            self.assertNotIn("sds-prove-", out)

    def test_only_a_copy_it_made_is_run_or_removed(self):
        for action in ("run", "remove"):
            self.assertEqual(self.prove(action, str(self.root))[0], 2)
        self.assertTrue(self.root.exists())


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

    def test_a_shown_message_holds_no_stack_frame_code_or_path(self):
        root = str(self.root)
        self.write("src/widgets/approve.ts", "x")
        messages = {
            "jest": "expect(received).toBe(expected)\n\nExpected: 41\nReceived: 7\n"
                    f"    at approveWidget ({root}/src/widgets/approve.ts:12:7)\n"
                    "    at async Promise.all (index 0)\n    at new Hidden (<anonymous>)\n"
                    f"    at {root}/tests/a.test.ts:3:1\n    at node:internal/x:1:2",
            "vitest": "Expected: 41\n \u276f approveWidget src/widgets/approve.ts:12:7\n"
                      "     11|   const secretName = 1;\n   > 12 |   secretName();\n        |   ^",
            "loading": f"Cannot find module '../src/widgets/approve' from '{root}/tests/a.test.ts'\n"
                       "Expected: 41 in src/widgets/approve.ts:12",
            "pytest": "    def test_a():\n        secretName = 1\n>       assert f() == 41\n"
                      "E       Expected: 41\nE        +  where 7 = approve()\n\nsrc/widgets/approve.py:12: AssertionError",
            "python": "Traceback (most recent call last):\n"
                      f'  File "{root}/src/widgets/approve.py", line 12, in approveWidget\n'
                      "    secretName()\n    ~~~~^^\nAssertionError: Expected: 41",
            "java": "Expected: 41\n\tat com.bio.Hidden.approveWidget(Hidden.java:12)\n\t... 12 more",
            "csharp": "Expected: 41\n   at Bio.Hidden.approveWidget() in /src/Hidden.cs:line 12"}
        for name, message in messages.items():
            for file, view in (("tests/a.test.ts", "tester"), ("src/a.test.ts", "developer")):
                self.tier(self.jest(file, ("a", "failed", message)), 1)
                out = self.results("--view", view)[1]
                self.assertIn("Expected: 41", out, name)
                for secret in ("approve", "secretName", "Hidden", "a.test.ts", root, "Promise"):
                    self.assertNotIn(secret, out, name)

    def test_what_only_looks_like_a_frame_or_a_path_is_kept(self):
        for line in ('Expected: "/api/v1/widgets/7"', "- at 10:30, the slot opens", "+ 12 | total",
                     "Received: 3/4", "URL https://x.test/api/health", "Expected: application/json",
                     "  at 10:30 (local time)"):
            self.tier(self.jest("tests/a.test.ts", ("a", "failed", line)), 1)
            self.assertIn(line, self.results("--view", "tester")[1])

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

    def test_a_tier_with_no_test_yet_is_said_and_fails_nothing_alone(self):
        self.tier('{"testResults": []}', 1)
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 2, out)
        config = json.loads((self.root / ".claude/roles/roles.json").read_text(encoding="utf-8"))
        full = self.jest("tests/a.test.ts", ("a", "passed", ""))
        self.write("full.py", f"import pathlib\npathlib.Path('f.out').write_text({full!r})\n")
        config["tiers"]["full"] = {"command": [sys.executable, "full.py"], "report": "f.out",
                                   "filter": "-t"}
        self.write(".claude/roles/roles.json", json.dumps(config))
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 0, out)
        self.assertIn("NO TEST unit", out)

    def test_no_report_is_left_behind(self):
        for report in (self.jest("tests/a.test.ts", ("a", "failed", self.WRONG)), "{"):
            self.tier(report, 1)
            self.results("--view", "developer")
            self.assertFalse((self.root / "r.out").exists())

    def test_a_runner_that_fails_with_every_test_passed_is_not_a_pass(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")), 1)
        self.assertEqual(self.results("--view", "developer")[0], 1)

    def test_a_skipped_test_is_said(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "pending", ""), ("b", "passed", "")))
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 0, out)
        self.assertIn("SKIP unit a", out)

    def test_a_reports_folder_is_made(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")))
        path = self.root / ".claude/roles/roles.json"
        path.write_text(path.read_text(encoding="utf-8").replace("r.out", "out/new/r.out"), "utf-8")
        runner = self.root / "runner.py"
        runner.write_text(runner.read_text(encoding="utf-8").replace("r.out", "out/new/r.out"), "utf-8")
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 0, out)

    NODE = """<testsuites><testcase name="WID-1.AC1: top" classname="test">
        <failure type="testCodeFailure" message="Expected 41">[Error [ERR_TEST_FAILURE]: Expected 41] {
  code: 'ERR_TEST_FAILURE',
  failureType: 'testCodeFailure',
  cause: AssertionError [ERR_ASSERTION]: Expected 41
      at new Promise (&lt;anonymous&gt;)
      at Test.run (node:internal/test_runner/test:1101:12) {
    generatedMessage: true,
    code: 'ERR_ASSERTION',
    actual: 7,
    expected: 41,
    operator: 'strictEqual',
    diff: 'simple'
  }
}</failure></testcase><testcase name="top passes" classname="test"/>
        <testsuite name="group"><testsuite name="deep"><testcase name="inner" classname="test"/>
        </testsuite></testsuite><testcase name="tests/a.test.ts" classname="test">
        <failure message="test failed">x</failure></testcase>
        <testcase name="src/a.test.ts" classname="test"/></testsuites>"""

    def test_every_test_of_nodes_own_report_is_read(self):
        self.tier(self.NODE, 1)
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 1, out)
        for line in ("FAIL unit WID-1.AC1: top - wrong result", "PASS unit top passes",
                     "PASS unit inner", "FAIL unit a test file did not load", "2 passed, 2 failed"):
            self.assertIn(line, out)
        self.assertNotIn("a.test.ts", out)

    def test_nodes_own_details_are_left_out_of_a_message(self):
        self.tier(self.NODE, 1)
        out = self.results("--view", "tester")[1]
        self.assertIn("expected: 41", out)
        for noise in ("Promise", "Test.run", "generatedMessage", "failureType", "ERR_", "cause:", "{",
                      "operator", "diff:"):
            self.assertNotIn(noise, out)
        self.assertEqual(out.count("Expected 41"), 1)
        for text, expected in (
                ("[Error: test failed] { code: 'ERR_TEST_FAILURE', cause: 'test failed', exitCode: 1 }",
                 "test failed"),
                ("Error [ERR_TEST_FAILURE]: a\n    at x (y.js:1:2) {\n  code: 'ERR_TEST_FAILURE',\n"
                 "  cause: Error: a\n      at x (y.js:1:2) {\n    code: 'RES-4302'\n  }\n}",
                 "Error: a\n      code: 'RES-4302'"),
                ("Error [ERR_TEST_FAILURE]: a\n  code: 'ERR_TEST_FAILURE',\n"
                 "  cause: Error: + {\n  +   operator: 'x'\n  + }\n      at x (y.js:1:2)\n}",
                 "Error: + {\n    +   operator: 'x'\n    + }")):
            self.tier(self.jest("tests/a.test.ts", ("a", "failed", text)), 1)
            out = self.results("--view", "tester")[1]
            self.assertIn(f"FAIL unit a\n    {expected}\n0 passed", out)

    def test_the_filter_goes_where_the_command_says(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC1: a", "passed", "")))
        path = self.root / ".claude/roles/roles.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        config["tiers"]["unit"]["command"] += ["{filter}", "tests/*.ts"]
        path.write_text(json.dumps(config), encoding="utf-8")
        for args, expected in ((("--grep", "AC1"), "--testNamePattern AC1 tests/*.ts"),
                               ((), "tests/*.ts")):
            self.results("--view", "developer", *args)
            self.assertEqual((self.root / "args").read_text(encoding="utf-8"), expected)

    def test_a_filter_the_runner_ignored_is_said(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC1: a", "passed", ""),
                            ("WID-1.AC2: b", "passed", "")))
        self.assertIn("NOT FILTERED unit", self.results("--view", "developer", "--grep", "AC1")[1])
        self.assertNotIn("NOT FILTERED", self.results("--view", "developer", "--grep", "wid-1")[1])
        self.assertNotIn("NOT FILTERED", self.results("--view", "developer")[1])
        self.tier(JUNIT.format('<testsuite name="group"><testcase name="a"/></testsuite>'))
        self.assertNotIn("NOT FILTERED", self.results("--view", "developer", "--grep", "group a")[1])

    def test_a_filter_is_judged_as_the_runner_reads_it(self):
        def ran(grep: str, *names: str) -> str:
            self.tier(JUNIT.format("".join(f'<testcase name="{name}"/>' for name in names)))
            config = self.configure()
            config["tiers"]["unit"].update(filter="-k")
            self.configure(tiers=config["tiers"])
            return self.results("--view", "developer", "--grep", grep)[1]

        for grep in ("WID-1.AC1 or WID-1.AC2", "(WID-1.AC1 or b) and not zz", "WID-1 and not zz"):
            self.assertNotIn("NOT FILTERED", ran(grep, "WID-1.AC1 a", "WID-1.AC2 b"))
        self.assertIn("NOT FILTERED", ran("WID-1.AC1 or WID-1.AC2", "WID-1.AC1 a", "test_x"))
        self.assertNotIn("NOT FILTERED", ran("a or (", "test_x"))

    def test_a_criterion_is_not_the_one_whose_number_it_starts(self):
        for flag in ("-t", "-k"):
            with self.subTest(flag=flag):
                self.tier(JUNIT.format('<testcase name="WID-1.AC1: a"/><testcase name="WID-1.AC10: a">'
                                       '<failure message="x"/></testcase>'), 1)
                config = self.configure()
                config["tiers"]["unit"]["filter"] = flag
                self.configure(tiers=config["tiers"])
                status, out = self.results("--view", "developer", "--grep", "WID-1.AC1")
                self.assertEqual(status, 0, out)
                self.assertNotIn("WID-1.AC10", out)
                self.assertIn("1 passed, 0 failed", out)
                self.assertNotIn("NOT FILTERED", out)
                out = self.results("--view", "developer", "--grep", "WID-1.AC1[0-9]?")[1]
                self.assertIn("WID-1.AC10", out)

    def test_a_filter_only_a_longer_number_matches_finds_no_test(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC10: a", "passed", "")))
        status, out = self.results("--view", "developer", "--grep", "WID-1.AC1")
        self.assertEqual(status, 2, out)
        # Jest reports each test the filter passed over as skipped, and fails for the longer id.
        for grep in ("WID-1.AC1", "WID-9.AC1", "*"):
            self.tier(self.jest("tests/a.test.ts", ("WID-1.AC10: a", "failed" if grep[-1] == "1" and
                                "WID-1" in grep else "pending", "x"), ("WID-2.AC1: b", "pending", "")), 1)
            status, out = self.results("--view", "developer", "--grep", grep)
            self.assertEqual(status, 2, out)
            self.assertIn("NO TEST unit", out)

    def test_a_failed_runner_is_said_though_another_tier_passed(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-2.AC1: b", "pending", "")), 1)
        config = self.configure()
        full = self.jest("tests/a.test.ts", ("WID-1.AC1: a", "passed", ""))
        self.write("full.py", f"import pathlib\npathlib.Path('f.out').write_text({full!r})\n")
        config["tiers"]["full"] = {"command": [sys.executable, "full.py"], "report": "f.out",
                                   "filter": "-t"}
        self.configure(tiers=config["tiers"])
        status, out = self.results("--view", "developer", "--grep", "WID-1.AC1")
        self.assertEqual(status, 1, out)
        self.assertIn("FAIL unit: its runner failed", out)

    def test_a_runner_that_failed_with_no_test_is_said(self):
        self.tier("<testsuites></testsuites>", 1)
        config = self.configure()
        full = self.jest("tests/a.test.ts", ("WID-1.AC1: a", "passed", ""))
        self.write("full.py", f"import pathlib\npathlib.Path('f.out').write_text({full!r})\n")
        config["tiers"]["full"] = {"command": [sys.executable, "full.py"], "report": "f.out",
                                   "filter": "-t"}
        self.configure(tiers=config["tiers"])
        status, out = self.results("--view", "tester")
        self.assertEqual(status, 0, out)  # an empty tier fails nothing alone
        self.assertIn("NO TEST unit: its runner failed too", out)
        # Under a filter a runner may fail because no test of the tier matched.
        out = self.results("--view", "tester", "--grep", "WID-1.AC1")[1]
        self.assertNotIn("failed too", out)

    def test_a_failure_left_out_is_counted(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC10: a", "failed", "x"),
                            ("WID-1.AC1: b", "passed", "")), 1)
        status, out = self.results("--view", "developer", "--grep", "WID-1.AC1")
        self.assertEqual(status, 0, out)
        self.assertIn("LEFT OUT unit: 1 test of a longer id, 1 failed", out)

    def test_a_filter_is_never_an_option_of_the_runner(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")))
        self.assertEqual(self.results("--view", "developer", "--grep=--config=x")[0], 2)
        self.assertFalse((self.root / "args").exists())

    def test_a_long_title_is_a_title(self):
        title = "WID-1.AC1: " + "a long title " * 40
        self.tier(JUNIT.format(f'<testcase classname="{title}" name="{title}"/>'))
        status, out = self.results("--view", "developer")
        self.assertEqual(status, 0, out)
        self.assertIn(title.strip(), out)

    def test_only_the_failures_when_asked(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", ""), ("b", "failed", self.WRONG),
                            ("c", "pending", "")), 1)
        status, out = self.results("--view", "developer", "--failures")
        self.assertEqual(status, 1, out)
        self.assertIn("FAIL unit b - wrong result", out)
        self.assertIn("1 passed, 1 failed, 1 skipped", out)
        for left_out in ("PASS unit", "SKIP unit"):
            self.assertNotIn(left_out, out)

    def test_a_kept_result_says_what_passed_and_nothing_else(self):
        self.tier(self.jest("tests/a.test.ts", ("WID-1.AC1: a <b>", "passed", ""),
                            ("WID-1.AC2: b", "failed", self.WRONG), ("WID-1.AC3: c", "pending", ""))
                  .replace('"SECRET load"', '"x"'), 1)
        kept = self.root / ".sds-results/unit.xml"
        self.results("--view", "tester", "--keep")
        text = kept.read_text(encoding="utf-8")
        for secret in ("41", "SECRET", "a.test.ts", "expect"):
            self.assertNotIn(secret, text)
        self.assertEqual((self.root / ".sds-results/.gitignore").read_text(encoding="utf-8"), "*\n")
        scripts = TEMPLATE.parents[2] / "plugins/bioeksen-sds/skills/sds-planning/scripts"
        read = subprocess.run([sys.executable, "-c", "import sys, pathlib; sys.path[:0] = sys.argv[2:]\n"
                               "from check_specs import read_results\n"
                               "print([r[:2] for r in read_results(pathlib.Path(sys.argv[1]))])",
                               str(kept), str(scripts), str(scripts.parents[1] / "sds-testing/scripts")],
                              capture_output=True, text=True)
        self.assertEqual(read.stdout.strip(), "[('WID-1.AC1: a <b>', 'passed'), ('WID-1.AC2: b', "
                         "'failed'), ('WID-1.AC3: c', 'skipped')]", read.stderr)
        self.assertFalse((self.root / "r.out").exists())

    def test_a_result_kept_earlier_does_not_outlive_a_tier_that_did_not_run(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")))
        self.results("--view", "tester", "--keep")
        self.tier(None, 1)
        self.results("--view", "tester", "--keep")
        self.assertFalse((self.root / ".sds-results/unit.xml").exists())

    def test_a_run_whose_runner_failed_is_not_kept_as_a_pass(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")), 1)
        stale = self.write(".sds-results/other.xml", "<testsuite/>")
        self.assertEqual(self.results("--view", "tester", "--keep")[0], 1)
        self.assertFalse((self.root / ".sds-results/unit.xml").exists())
        self.assertFalse(stale.exists())

    def test_part_of_the_tests_is_not_kept(self):
        self.tier(self.jest("tests/a.test.ts", ("a", "passed", "")))
        status, out = self.results("--view", "tester", "--keep", "--grep", "a")
        self.assertEqual(status, 2, out)
        self.assertFalse((self.root / ".sds-results").exists())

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
