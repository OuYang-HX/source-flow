"""Exercise the summary runner with synthetic tests only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation import check


class CheckTests(unittest.TestCase):
    def invoke(self, suite, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(check, "select", return_value=suite), redirect_stdout(out), redirect_stderr(err):
            code = check.main(list(args))
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        return code, json.loads(out.getvalue())

    def test_quiet_success(self):
        def noisy():
            print("private")
            print("private", file=sys.stderr)

        code, report = self.invoke(unittest.FunctionTestCase(noisy), "sample")
        self.assertEqual(code, 0)
        self.assertEqual(report["run"], 1)
        self.assertEqual(len(report["slowest"]), 1)
        self.assertNotIn("private", str(report))

    def test_limited_failure_details_and_log(self):
        class Cases(unittest.TestCase):
            def test_many(self):
                print("private")
                for index in range(8):
                    with self.subTest(index=index):
                        self.fail("x" * 500 + "end")

            @unittest.expectedFailure
            def test_unexpected(self):
                pass

            def test_error(self):
                raise RuntimeError("example")

            @unittest.skip("example")
            def test_skip(self):
                pass

        with TemporaryDirectory() as folder:
            path = Path(folder) / "run.log"
            suite = unittest.TestLoader().loadTestsFromTestCase(Cases)
            code, report = self.invoke(suite, "--all", "--log", str(path))
            log = path.read_text(encoding="utf-8")
        self.assertIn("private", log)
        self.assertIn("index=7", log)
        self.assertEqual(code, 1)
        self.assertEqual(report["failures"], 8)
        self.assertEqual(report["errors"], 1)
        self.assertEqual(report["skipped"], 1)
        self.assertEqual(report["unexpected_successes"], 1)
        self.assertEqual(len(report["details"]), 5)
        self.assertTrue(all(len(d["tail"]) <= 240 for d in report["details"]))

    def test_empty_selection(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exit_info:
            check.main([])
        self.assertEqual(exit_info.exception.code, 2)
        self.assertEqual(self.invoke(unittest.TestSuite(), "--all")[0], 2)
        groups = [unittest.FunctionTestCase(lambda: None), unittest.TestSuite()]
        with patch.object(unittest.TestLoader, "loadTestsFromName", side_effect=groups):
            with self.assertRaisesRegex(ValueError, "empty"):
                check.select(["sample", "empty"])
