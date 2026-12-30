"""sds-testing's conformance check, as an installed plugin carries it."""
import importlib.util
import io
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "plugins" / "bioeksen-sds" / "skills" / "sds-testing" / "scripts" / "check_service.py"
sys.path.insert(0, str(REPO / "project-kit" / "conformance"))

from http.server import ThreadingHTTPServer  # noqa: E402

from stub_service import DEFAULT_TOKEN, Handler, serve  # noqa: E402


class ForeignOriginAccepted(Handler):
    """The stub, taking every origin for its own."""

    def origin(self) -> str:
        return self.headers.get("Origin", "")


class ReportsRateLimited(Handler):
    """The stub, with every client error report over its source's allowance."""

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.request_id = self.headers.get("X-Request-Id", "rate-limited")
        self.send(429, {"status": "fail", "code": "RATE-4400",
                        "message": "Rate limit exceeded", "details": None})


class Without(Handler):
    """The stub, leaving one header out of every response."""

    left_out = ""

    def send_header(self, keyword: str, value: str) -> None:
        if keyword != self.left_out:
            super().send_header(keyword, value)


class NoChallenge(Without):
    left_out = "WWW-Authenticate"


class NoAllow(Without):
    left_out = "Allow"


class AllowsAnotherMethod(Handler):
    """The stub, whose 405 does not name the method the path serves."""

    def send_header(self, keyword: str, value: str) -> None:
        super().send_header(keyword, "POST" if keyword == "Allow" else value)


def serving(test: unittest.TestCase, handler: type[Handler]) -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_address[1]}"


def load(name: str = "sds_check_service"):
    """The plugin's script as a fresh module, wherever the plugin is installed."""
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(module, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        status = module.main(list(args))
    return status, out.getvalue()


class SchemasTest(unittest.TestCase):
    def test_the_standard_endpoints_schema_is_the_only_one(self):
        self.assertEqual(set(load().SCHEMA_FILES), {"openapi.yaml"})


class AgainstTheStubTest(unittest.TestCase):
    def setUp(self):
        self.module = load()
        server = serve(port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def test_a_conforming_service_passes_every_check(self):
        status, out = run(self.module, "--base-url", self.url, "--operator-token",
                          DEFAULT_TOKEN)
        self.assertEqual(status, 0, out)
        self.assertNotIn("NOT RUN", out)

    def test_checks_skipped_without_an_operator_token_are_not_run_not_passed(self):
        with mock.patch.dict("os.environ", {"BIOEKSEN_OPERATOR_TOKEN": ""}):
            status, out = run(self.module, "--base-url", self.url)
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN", out)
        self.assertNotIn("FAIL", out)


class RejectionHeadersTest(unittest.TestCase):
    """What RFC 9110 requires of a 401 and a 405."""

    def check(self, handler: type[Handler]) -> tuple[int, str]:
        return run(load(), "--base-url", serving(self, handler), "--operator-token",
                   DEFAULT_TOKEN)

    def test_a_401_without_a_challenge_fails(self):
        status, out = self.check(NoChallenge)
        self.assertEqual(status, 1, out)
        self.assertIn("no WWW-Authenticate header", out)

    def test_a_405_that_does_not_say_what_the_path_serves_fails(self):
        status, out = self.check(NoAllow)
        self.assertEqual(status, 1, out)
        self.assertIn("no Allow header", out)

    def test_a_405_that_leaves_out_the_served_method_fails(self):
        status, out = self.check(AllowsAnotherMethod)
        self.assertEqual(status, 1, out)
        self.assertIn("Allow does not name GET", out)


class ClientErrorsTest(unittest.TestCase):
    def test_a_service_logging_reports_from_another_site_fails(self):
        status, out = run(load(), "--base-url", serving(self, ForeignOriginAccepted),
                          "--operator-token", DEFAULT_TOKEN)
        self.assertEqual(status, 1, out)
        self.assertIn("FAIL     POST /api/client-errors from another site", out)

    def test_a_report_the_rate_limit_refuses_is_not_run_not_passed(self):
        status, out = run(load(), "--base-url", serving(self, ReportsRateLimited),
                          "--operator-token", DEFAULT_TOKEN)
        self.assertEqual(status, 2, out)
        self.assertIn("NOT RUN  POST /api/client-errors", out)
        self.assertIn("rate limit", out)
        self.assertNotIn("FAIL", out)


class NotRunTest(unittest.TestCase):
    def test_a_service_that_cannot_be_reached_is_not_run(self):
        status, out = run(load(), "--base-url", "http://127.0.0.1:9")
        self.assertEqual(status, 2, out)
        self.assertIn("not run", out)

    def test_missing_packages_are_named_and_the_check_is_not_run(self):
        with mock.patch.dict(sys.modules, {"jsonschema": None}):
            module = load("sds_check_service_without_jsonschema")
        status, out = run(module, "--base-url", "http://127.0.0.1:9")
        self.assertEqual(status, 2, out)
        self.assertIn("pip install -r", out)
        self.assertIn("requirements.txt", out)


if __name__ == "__main__":
    unittest.main()
