"""Use isolated source trees, without importing their contents."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.affected import main, suggest


class AffectedTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name, source=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")

    def test_direct_and_literal(self):
        self.write("tests/test_blue_sky.py")
        self.write("tests/test_cloud.py", "from jstring import blue_sky as color")
        self.write("tests/test_fact.py", "raise RuntimeError('blue-sky')")
        self.write("tests/test_unused.py", "# import jstring.blue_sky")
        self.write("tests/test_other.py", "import jstring.blue_sky_more")
        self.write("tests/test_edit.py")
        self.write("tests/helper.py", "import jstring.blue_sky")
        result = suggest(["tests/test_edit.py", "jstring/blue_sky.py"], root=self.root)
        self.assertEqual(list(result), ["tests.test_blue_sky", "tests.test_cloud",
                                        "tests.test_edit", "tests.test_fact"])

    def test_quality_one_hop(self):
        self.write("evaluation/quality/core.py")
        self.write("evaluation/quality/edge.py", "from . import (other, core as base)")
        self.write("evaluation/quality/distant.py", "from .edge import sample")
        self.write("evaluation/quality/results/archive.py", "invalid core")
        self.write("tests/test_edge.py")
        self.write("tests/test_probe.py", "from evaluation.quality import edge as probe")
        self.write("tests/test_first.py", "import evaluation.quality.core")
        self.write("tests/test_distant.py", "import evaluation.quality.distant")
        result = suggest(["jstring/core.py"], root=self.root)
        self.assertEqual(list(result), ["tests.test_edge", "tests.test_first", "tests.test_probe"])
        self.assertIn("evaluation.quality.edge imports evaluation.quality.core",
                      result["tests.test_probe"])

    def test_cli(self):
        self.write("tests/test_z.py")
        self.write("tests/test_a.py")
        paths = ["jstring/z.py", "tests/test_a.py", "jstring/z.py"]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(paths, root=self.root), 0)
        self.assertEqual(output.getvalue(), "tests.test_a tests.test_z\n")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(paths + ["--explain"], root=self.root), 0)
        self.assertEqual(json.loads(output.getvalue()), suggest(paths, root=self.root))
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["jstring/unknown.py"], root=self.root), 1)
        self.assertEqual(output.getvalue(), "")

    def test_scope(self):
        for path in ("/tests/test_a.py", "../tests/test_a.py", "jstring/../tests/test_a.py",
                     "vendor/a.py", "evaluation/results/a.py", "tests/a.json", r"C:\tests\a.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                suggest([path], root=self.root)

    def test_symlink(self):
        self.write("vendor/archive.py", "invalid core")
        (self.root / "tests").mkdir()
        try:
            (self.root / "tests/test_core.py").symlink_to(self.root / "vendor/archive.py")
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            suggest(["tests/test_core.py"], root=self.root)
        self.assertEqual(suggest(["jstring/core.py"], root=self.root), {})

    def test_no_targeted_modules_does_not_discover_everything(self):
        from contextlib import redirect_stderr
        from unittest.mock import patch
        from evaluation import check

        with patch("evaluation.affected.suggest", return_value={}), patch.object(check, "select") as select_suite:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                check.main(["--changed", "jstring/absent.py"])
            self.assertEqual(exc.exception.code, 2)
            select_suite.assert_not_called()
