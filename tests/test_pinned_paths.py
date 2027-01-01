"""Exercise the receipt checker without reading repository experiment files."""

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation import pinned_paths


DIGEST = hashlib.sha256(b"original").hexdigest()


class PinnedPathsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.results = self.root / "evaluation/quality/results"
        self.receipt("legacy", files={"answer.gz": DIGEST})
        self.receipt("one", experiments={"a": DIGEST, "missing": DIGEST})
        (self.root / "a").write_bytes(b"original")

    def receipt(self, name, **data):
        directory = self.results / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "verification.json").write_text(json.dumps(data), encoding="utf-8")

    def invoke(self, status, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(pinned_paths.main(args, root=self.root), status)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        return json.loads(lines[0])

    def test_intersection(self):
        result = self.invoke(0, "a", "./a", "answer.gz", "untracked")
        self.assertEqual(result, {"checked": 1, "failed": 0, "samples": []})
        self.assertEqual(self.invoke(0, "untracked")["checked"], 0)

    def test_shared_path_reports_only_failed_receipts(self):
        self.receipt("two", experiments={"a": "0" * 64})
        result = self.invoke(1, "a")
        self.assertEqual(result["samples"][0]["receipts"], ["two"])
        (self.root / "a").write_bytes(b"private content")
        result = self.invoke(1, "--all")
        self.assertEqual(result["failed"], 2)
        self.assertEqual(result["samples"][0]["receipts"], ["one", "two"])
        self.assertEqual(result["samples"][1]["path"], "missing")
        self.assertNotIn("private content", json.dumps(result))

    def test_sample_limit(self):
        self.receipt("many", experiments={str(i): DIGEST for i in range(7)})
        result = self.invoke(1, "--all")
        self.assertEqual(result["failed"], 8)
        self.assertEqual(len(result["samples"]), 5)

    def test_invalid_input(self):
        for args in [(), ("--all", "a"), ("../a",), (str(self.root / "a"),)]:
            with self.subTest(args=args):
                self.invoke(2, *args)
        for value in [None, [], {"../outside": DIGEST}, {"a": "invalid"}]:
            with self.subTest(value=value):
                self.receipt("bad", experiments=value)
                self.invoke(2, "--all")

    def test_symlink_escape(self):
        outside = self.root.parent / "outside"
        outside.write_bytes(b"original")
        link = self.root / "missing"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Windows can prohibit symlink creation. Exercise the same resolved boundary.
            resolve = Path.resolve
            with patch.object(Path, "resolve", lambda p: resolve(outside) if p == link else resolve(p)):
                result = self.invoke(1, "missing")
        else:
            self.invoke(0, "a")
            result = self.invoke(1, "missing")
        self.assertEqual(result["samples"][0]["reason"], "ValueError")
