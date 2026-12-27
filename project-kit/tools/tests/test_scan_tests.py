"""sds-testing's scan for tests that cannot prove anything."""
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = (REPO / "plugins" / "bioeksen-sds" / "skills" / "sds-testing" / "scripts"
          / "scan_tests.py")


def load():
    """The plugin's script as a fresh module, wherever the plugin is installed."""
    spec = importlib.util.spec_from_file_location("sds_scan_tests", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReadTestsTest(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def why(self, source: str) -> list[str | None]:
        return [test.why for test in self.module.read_tests(source)]

    def assertProves(self, source: str) -> None:
        self.assertEqual(self.why(source), [None], source)

    def assertFlagged(self, source: str, reason: str) -> None:
        found = self.why(source)
        self.assertEqual(len(found), 1, source)
        self.assertIn(reason, found[0] or "", source)

    def test_a_test_with_an_assertion_proves(self):
        for source in (
                'it("a", () => { expect(add(1, 1)).toBe(2); });',
                'test("a", async ({ page }) => { await expect(page).toHaveTitle("x"); });',
                'it("a", () => expect(f()).rejects.toMatchObject({ code: "RES-4302" }));',
                'it("a", function () { assert.equal(f(), 2); });',
                'it("a", async () => { await request(app).get("/").expect(200); });',
                'it("a", async () => { await expectRefusal(f(), "RES-4302"); });',
                'it("a", () => { expect<number>(f()).toBe(2); });',
                'it("a", async () => { await expect.poll(() => f()).toBe(2); });'):
            self.assertProves(source)

    def test_a_test_without_an_assertion(self):
        for source in ('it("a", () => {});',
                       'it("a", async () => { await save(); });',
                       'it("a", () => { /* expect(f()).toBe(2) */ f(); });',
                       'it("a", () => { log("expect(f()).toBe(2)"); });',
                       'it("a", () => { expect.assertions(1); f(); });'):
            self.assertFlagged(source, "no assertion")

    def test_a_test_that_asserts_only_on_a_literal(self):
        for source in ('it("a", () => { expect(true).toBe(true); });',
                       'it("a", () => { f(); expect("x").toBe("x"); });'):
            self.assertFlagged(source, "literal")

    def test_a_test_that_asserts_only_where_something_was_thrown(self):
        for source in (
                'it("a", async () => { try { await f(); } catch (e) { expect(e.code).toBe(1); } });',
                'it("a", async () => { try { await f(); } catch { expect(g()).toBe(1); } finally { h(); } });',
                'it("a", () => { try { f(); } catch (e) { try { g(); } catch (x) { expect(x).toBe(1); } } });',
                'it("a", async () => { await f().catch((e) => { expect(e.code).toBe(1); }); });'):
            self.assertFlagged(source, "only in a catch")

    def test_a_catch_that_must_be_reached_proves(self):
        for source in (
                'it("a", () => { expect.assertions(1); try { f(); } catch (e) { expect(e.code).toBe(1); } });',
                'it("a", () => { expect.hasAssertions(); try { f(); } catch (e) { expect(e).toBe(1); } });',
                'it("a", () => { try { f(); throw new Error("no"); } catch (e) { expect(e.code).toBe(1); } });',
                'it("a", () => { try { f(); fail("no"); } catch (e) { expect(e.code).toBe(1); } });',
                'it("a", () => { try { f(); expect.unreachable(); } catch (e) { expect(e.code).toBe(1); } });',
                'it("a", () => { let x; try { f(); } catch (e) { x = e; } expect(x.code).toBe(1); });',
                'it("a", async () => { const x = await f().catch((e) => e); expect(x.code).toBe(1); });',
                'it("a", () => { try { f(); } catch (e) { expect(e).toBe(1); } expect(g()).toBe(2); });'):
            self.assertProves(source)

    def test_a_literal_beside_a_real_assertion_proves(self):
        self.assertProves('it("a", () => { expect(1).toBe(1); expect(f()).toBe(2); });')

    def test_a_skipped_test(self):
        for source in ('it.skip("a", () => { expect(f()).toBe(2); });',
                       'xit("a", () => { expect(f()).toBe(2); });',
                       'it.todo("a");',
                       'test.fixme("a", async () => { expect(f()).toBe(2); });',
                       'describe.skip("d", () => { it("a", () => { expect(f()).toBe(2); }); });',
                       'test("a", () => { test.skip(); expect(f()).toBe(2); });'):
            self.assertFlagged(source, "skipped")

    def test_a_test_expected_to_fail(self):
        for source in ('it.failing("a", () => { expect(f()).toBe(2); });',
                       'test.fails("a", () => { expect(f()).toBe(2); });',
                       'test("a", () => { test.fail(); expect(f()).toBe(2); });'):
            self.assertFlagged(source, "expected to fail")

    def test_a_table_of_cases_is_one_test(self):
        self.assertProves('it.each([[1, 2], [3, 4]])("a %i", (a, b) => { expect(f(a)).toBe(b); });')
        self.assertProves('it.each`\n a | b\n ${1} | ${2}\n`("a $a", ({ a }) => { expect(f(a)).toBe(2); });')
        self.assertFlagged('it.skip.each([1])("a", (a) => { expect(f(a)).toBe(2); });', "skipped")

    def test_a_skipped_group_ends_where_it_ends(self):
        source = ('describe.skip("d", () => { it("a", () => { expect(f()).toBe(1); }); });\n'
                  'it("b", () => { expect(f()).toBe(1); });\n')
        found = self.module.read_tests(source)
        self.assertEqual([test.title for test in found], ["a", "b"])
        self.assertIsNone(found[1].why)
        self.assertEqual(found[1].line, 2)

    def test_brackets_and_quotes_in_strings_and_patterns_do_not_confuse_it(self):
        self.assertProves('it("a)", () => { f(")"); g(/["\')(]/); expect(`${h("}")}`).toBe("("); });')

    def test_a_body_it_cannot_see_is_not_accused(self):
        self.assertProves('it("a", sharedCase);')

    def test_a_test_whose_end_it_cannot_find_is_kept_and_not_accused(self):
        source = "it(\"a\", () => { render(<p>Don't (stop</p>); expect(f()).toBe(1); });"
        self.assertProves(source)

    def test_a_call_that_only_looks_like_a_test_is_not_one(self):
        self.assertEqual(self.why('submit("a"); page.it("b"); // it("c", () => {});'), [])


class PythonTest(unittest.TestCase):
    """Tests as pytest and unittest take them."""

    def setUp(self):
        self.module = load()

    def why(self, source: str) -> list[str | None]:
        return [test.why for test in self.module.read_tests(source, "test_a.py")]

    def test_a_test_with_an_assertion_proves(self):
        for source in ("def test_a():\n    assert f() == 1\n",
                       "async def test_a():\n    assert await f()\n",
                       "def test_a():\n    with pytest.raises(ValueError):\n        f()\n",
                       "class TestA:\n    def test_a(self):\n        self.assertEqual(f(), 1)\n",
                       "def test_a():\n    client.save.assert_called_once()\n",
                       "def check(x):\n    assert x\ndef test_a():\n    check(f())\n",
                       "@pytest.mark.skipif(OLD, reason='x')\ndef test_a():\n    assert f()\n"):
            with self.subTest(source):
                self.assertEqual(self.why(source), [None])

    def test_a_test_that_proves_nothing(self):
        for source, reason in (
                ("def test_a():\n    f()\n", "no assertion"),
                ("def test_a():\n    'assert f()'\n", "no assertion"),
                ("def test_a():\n    assert True\n", "literal"),
                ("def test_a():\n    assert 1 + 1 == 2\n", "literal"),
                ("class A(TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
                 "literal"),
                ("@pytest.mark.skip\ndef test_a():\n    assert f()\n", "skipped"),
                ("@unittest.skip('x')\nclass A(TestCase):\n    def test_a(self):\n"
                 "        self.assertTrue(f())\n", "skipped"),
                ("pytestmark = pytest.mark.skip\ndef test_a():\n    assert f()\n", "skipped"),
                ("def test_a():\n    pytest.skip('x')\n    assert f()\n", "skipped"),
                ("@pytest.mark.xfail(strict=True)\ndef test_a():\n    assert f()\n",
                 "expected to fail")):
            with self.subTest(source):
                found = self.why(source)
                self.assertEqual(len(found), 1)
                self.assertIn(reason, found[0] or "")

    def test_assertions_only_in_an_except(self):
        self.assertIn("only in a catch", self.why(
            "def test_a():\n    try:\n        f()\n    except E as e:\n        assert e.code == 1\n")[0] or "")
        for body in ("        f()\n        raise RuntimeError\n    except E as e:\n        assert e.code == 1\n",
                     "        f()\n        self.fail()\n    except E as e:\n        assert e.code == 1\n",
                     "        f()\n    except E as e:\n        assert e.code == 1\n    else:\n"
                     "        pytest.fail('no')\n",
                     "        f()\n    except E as e:\n        assert e.code == 1\n    assert g()\n"):
            self.assertEqual(self.why("def test_a(self):\n    try:\n" + body), [None], body)

    def test_the_title_is_the_docstring_and_the_line_the_functions(self):
        source = 'import x\n\ndef test_a():\n    """WID-1.AC1: a rule."""\n    assert f()\n'
        found = self.module.read_tests(source, "test_a.py")
        self.assertEqual((found[0].title, found[0].line), ("WID-1.AC1: a rule.", 3))

    def test_a_projects_own_helper_given_literals_proves(self):
        self.assertEqual(self.why("class A(Base):\n    def test_a(self):\n"
                                  "        self.assertRefused('x', 1)\n"), [None])

    def test_a_file_that_does_not_parse_is_not_judged(self):
        self.assertEqual(self.why("def test_a(:\n"), [])

    def test_substance_leaves_out_a_python_test_that_proves_nothing(self):
        kept = "def test_a():\n    assert f()\n"
        self.assertEqual(self.module.substance("test_a.py", kept + "def test_b():\n    pass\n"),
                         ["def test_a():", "assert f()"])


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.module = load()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def scan(self, files: dict[str, str]) -> tuple[int, str]:
        for name, text in files.items():
            (self.root / name).write_text(text, encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main([str(self.root)])
        return status, out.getvalue()

    def test_each_useless_test_is_reported_where_it_is(self):
        status, out = self.scan({"a.test.ts": '\nit("a", () => {});\n'})
        self.assertEqual(status, 1, out)
        self.assertIn("a.test.ts:2", out)

    def test_a_focused_test_is_reported(self):
        status, out = self.scan({"a.test.ts": 'it.only("a", () => { expect(f()).toBe(1); });'})
        self.assertEqual(status, 1, out)
        self.assertIn(".only", out)

    def test_a_known_defect_is_not_reported(self):
        status, out = self.scan({"a.test.ts": 'it.failing("a", () => { expect(f()).toBe(1); });'})
        self.assertEqual(status, 0, out)

    def test_a_known_defect_that_asserts_nothing_is_reported(self):
        status, out = self.scan({"a.test.ts": 'it.failing("a", () => { f(); });'})
        self.assertEqual(status, 1, out)

    def test_nothing_it_can_read_is_not_run(self):
        status, out = self.scan({"a_test.go": "func TestA(t *testing.T) {}\n"})
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN", out)

    def test_a_path_that_does_not_exist_is_not_run(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.module.main([str(self.root / "nowhere")]), 2)


if __name__ == "__main__":
    unittest.main()
