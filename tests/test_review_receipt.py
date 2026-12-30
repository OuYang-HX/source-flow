"""Producer and consumer checks for the optional review receipt."""
import json
import unittest
from hashlib import sha256

from jstring.git_snapshot import GitPair
from jstring.review_receipt import completed_side, validate


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.pair = GitPair("a" * 40, "b" * 40, {"old.py": b""},
                            {"draw.py": 'draw("圆")\r\n'.encode(), "blank.py": b""})
        self.raw = b'{"file":"draw.py"}\n'
        self.inputs = dict(before=b"[]", before_rows=[], after=self.raw,
                           after_rows=[json.loads(self.raw)])
        self.rules = "c" * 64
        self.receipt = {
            "schemaVersion": 1,
            "before": completed_side(self.pair.base_id, self.pair.before, b"[]", self.rules),
            "after": completed_side(self.pair.head_id, self.pair.after, self.raw, self.rules),
        }

    def check(self, data=None):
        if data is None:
            data = json.dumps(self.receipt).encode()
        return validate(data, self.pair, **self.inputs)

    def test_exact_bytes_and_selected_files_including_unmatched(self):
        side = self.receipt["after"]
        self.assertEqual(side["files"], {p: sha256(b).hexdigest() for p, b in self.pair.after.items()})
        self.assertEqual(side["recordsSha256"], sha256(self.raw).hexdigest())
        self.assertEqual(self.check(), {"schemaVersion": 1, "status": "consistent", "sides": 2})
        self.inputs["after"] = self.raw.rstrip()
        self.assertRaises(ValueError, self.check)
        self.inputs["after"] = self.raw
        self.pair.after["draw.py"] = self.pair.after["draw.py"].replace(b"\r\n", b"\n")
        self.assertRaises(ValueError, self.check)

    def test_zero_hits_and_no_baseline_records(self):
        self.inputs.update(before=None, before_rows=None, after=b"", after_rows=[])
        self.receipt["after"] = completed_side(self.pair.head_id, self.pair.after, b"", self.rules)
        self.assertRaises(ValueError, self.check)
        self.receipt["before"] = None
        self.assertEqual(self.check()["sides"], 1)
        self.inputs.update(before=b"[]", before_rows=[])
        self.assertRaises(ValueError, self.check)

    def test_strict_schema(self):
        raw = json.dumps(self.receipt).encode()
        for data in (b"[]", b"\xff", raw + raw, raw.replace(b'"schemaVersion": 1', b'"schemaVersion": true'),
                     raw.replace(b'"files":', b'"files": {}, "files":'),
                     raw.replace(b'"draw.py":', b'"draw.py": "", "draw.py":'),
                     raw.replace(b'"before":', b'"extra": null, "before":')):
            with self.subTest(data=data):
                self.assertRaises(ValueError, self.check, data)
        side = self.receipt["after"]
        files = side["files"]
        for change in ({"records": True}, {"records": 1.0}, {"records": 0}, {"extra": None},
                       {"commit": "a" * 40}, {"rulesSha256": "d" * 64}, {"rulesSha256": []},
                       {"status": "partial"}, {"files": {"draw.py": files["draw.py"]}},
                       {"files": dict(files, other=self.rules)}, {"files": []}):
            with self.subTest(change=change):
                self.receipt["after"] = side | change
                self.assertRaises(ValueError, self.check)
        self.receipt["after"] = None
        self.assertRaises(ValueError, self.check)

    def test_invalid_inputs_are_not_echoed(self):
        for path in ("./draw.py", "ghost.py", "../draw.py", None, []):
            self.inputs["after_rows"] = [{"file": path}]
            self.assertRaises(ValueError, self.check)
        for args in (("short", {}, b"", self.rules), ("a" * 64, {}, b"", "C" * 64),
                     ("a" * 64, {"./draw.py": b""}, b"", self.rules),
                     ("a" * 64, {"draw.py": b"private\xff"}, b"", self.rules),
                     ("a" * 64, {}, b'{"file":"private"}', self.rules),
                     ("a" * 64, {}, b'{"private":1,"private":2}', self.rules)):
            with self.assertRaises(ValueError) as caught:
                completed_side(*args)
            self.assertNotIn("private", str(caught.exception))
