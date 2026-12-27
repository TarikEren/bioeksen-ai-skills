"""sds-project's document set-up, as an installed plugin carries it."""
import importlib.util
import io
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SKILL = REPO / "plugins" / "bioeksen-sds" / "skills" / "sds-project"
SCRIPT = SKILL / "scripts" / "set_up_docs.py"

SPECS = "docs/specs/README.md"
QUESTIONS = "docs/questions.md"
PLAN = "docs/plans/test_plan.md"
REVIEWS = ["docs/review_findings/code-reviewer/README.md",
           "docs/review_findings/db-reviewer/README.md"]


def load():
    """The plugin's script as a fresh module, wherever the plugin is installed."""
    spec = importlib.util.spec_from_file_location("sds_set_up_docs", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SetUpDocsTest(unittest.TestCase):
    """A repository holding one service and none of its documents."""

    def setUp(self):
        self.module = load()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.software_id(self.root)

    def software_id(self, where: Path) -> None:
        (where / ".bioeksen").mkdir(parents=True)
        (where / ".bioeksen" / "software-id").write_text("bio-inventory\n", encoding="utf-8")

    def run_script(self, *args: str, path: Path | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main(["--path", str(path or self.root), *args])
        return status, out.getvalue()

    def files(self, where: Path | None = None) -> list[str]:
        base = where or self.root
        return sorted(p.relative_to(base).as_posix() for p in base.rglob("*.md"))

    def test_set_up_creates_what_every_service_has(self):
        status, out = self.run_script()
        self.assertEqual(status, 0, out)
        self.assertEqual(self.files(), sorted([SPECS, *REVIEWS]))
        for name in (SPECS, *REVIEWS):
            self.assertIn(f"created {name}", out)

    def test_each_file_is_the_skeleton_its_own_skill_gives(self):
        self.run_script("specification", "questions", "stage-plan", "review-record")
        for name, opening, closing in (
                (SPECS, "# {Product} — Specifications\n", "{meaning}.\n"),
                (QUESTIONS, "# Questions\n", "and who gave it}\n"),
                (PLAN, "# Stage {B n}: {name}\n", "to reuse or add.}\n"),
                (REVIEWS[0], "# Review findings\n", "why it matters>\n")):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith(opening), name)
            self.assertTrue(text.endswith(closing), name)
            self.assertNotIn("```", text)

    def test_a_named_document_is_created_alone(self):
        status, out = self.run_script("questions")
        self.assertEqual(status, 0, out)
        self.assertEqual(self.files(), [QUESTIONS])

    def test_an_existing_file_is_never_changed(self):
        path = self.root / SPECS
        path.parent.mkdir(parents=True)
        path.write_text("ours\n", encoding="utf-8")
        status, out = self.run_script()
        self.assertEqual(status, 0, out)
        self.assertEqual(path.read_text(encoding="utf-8"), "ours\n")
        self.assertIn(f"kept {SPECS}", out)

    def test_a_document_kept_elsewhere_gets_no_second_copy(self):
        status, out = self.run_script("--except", "review-record")
        self.assertEqual(status, 0, out)
        self.assertEqual(self.files(), [SPECS])

    def test_a_created_review_record_asks_for_its_read_denial(self):
        _, out = self.run_script()
        self.assertIn("deny the developers and the tester read access to "
                      "docs/review_findings/", out)
        _, out = self.run_script("questions")
        self.assertNotIn("deny", out)

    def test_a_monorepos_unit_holds_its_own_documents(self):
        unit = self.root / "apps" / "web"
        self.software_id(unit)
        status, out = self.run_script(path=unit)
        self.assertEqual(status, 0, out)
        self.assertIn(SPECS, self.files(unit))
        self.assertFalse((self.root / "docs").exists())

    def test_a_monorepos_root_is_not_a_service(self):
        self.software_id(self.root / "apps" / "web")
        status, out = self.run_script()
        self.assertEqual(status, 2, out)
        self.assertIn("apps/web", out)
        self.assertEqual(self.files(), [])

    def test_a_folder_inside_a_service_finds_the_service(self):
        inside = self.root / "src" / "lib"
        inside.mkdir(parents=True)
        status, out = self.run_script(path=inside)
        self.assertEqual(status, 0, out)
        self.assertIn(SPECS, self.files())

    def test_without_a_software_id_it_is_not_run(self):
        (self.root / ".bioeksen" / "software-id").unlink()
        self.software_id(self.root.parent)
        status, out = self.run_script()
        self.assertEqual(status, 2, out)
        self.assertEqual(self.files(), [])

    def test_an_unknown_document_is_not_run(self):
        for args in (("minutes",), ("--except", "minutes")):
            status, out = self.run_script(*args)
            self.assertEqual(status, 2, out)
            self.assertIn("minutes", out)
        self.assertEqual(self.files(), [])

    def test_the_paths_are_those_the_skill_gives(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        table = text.split("\n## Documents\n", 1)[1].split("\n## ", 1)[0]
        where = dict(re.findall(r"^\| `([a-z-]+)` \| [^|]+ \| `/([^`]+)`", table, re.M))
        for name, document in self.module.DOCUMENTS.items():
            self.assertIn(name, where)
            for path in document.files:
                fixed = where[name].split("{")[0]
                self.assertTrue(path.startswith(fixed), f"{path} is not under {fixed}")
