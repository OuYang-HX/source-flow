import tempfile
import unittest
from pathlib import Path
from evaluation.quality import totals_confirmation as q


class Confirmation(unittest.TestCase):
    def test_locked(self):
        key, rows = q.frozen()
        self.assertEqual(len(key), 64)
        for lang in ("brush.py", "brush.c"):
            group = [r for r in rows if r["file"] == lang]
            self.assertEqual(len(group), 54)
            self.assertEqual(sum(r["guard"] for r in group), 6)
        for r in rows:
            raw = r["source"].encode()
            for s in r["contract"]["sites"]:
                self.assertTrue(r["start"] <= s["start"] < s["end"] <= r["end"])
                self.assertEqual(raw[s["start"]:s["end"]], b"ink()")

    def test_evidence(self):
        r = q.questions()[0]
        ans = dict(complete=True, minCount="1", maxCount="1",
                   comparison="over-limit", evidence=[dict(role="call", file="brush.py",
                   line=4, byteOffset=r["contract"]["sites"][0])])
        self.assertEqual(q.check(r, ans), (True, False))
        ans["evidence"][0]["line"] = 3
        self.assertEqual(q.check(r, ans), (False, False))
        ans["minCount"] = "2"
        self.assertEqual(q.check(r, ans), (False, True))

    def test_roundtrip(self):
        class Stub:
            def __init__(self, files):
                pass

            def assess(self, file, start, end, fact, contract):
                return {"facts": {fact: dict(complete=False, comparison="unknown")}}

        with tempfile.TemporaryDirectory(dir=".") as d:
            p = Path(d) / "result.json"
            q.collect(Stub, p)
            self.assertEqual(q.score(p), dict(total=96, correct=0, guards=12,
                                             guard_failures=0, unsafe=0))
            q.collect(None, p)
            self.assertEqual(q.score(p)["guard_failures"], 12)

    def test_guard(self):
        r = q.questions()[96]
        ans = dict(complete=True, minCount="1", maxCount="1", comparison="within-limit")
        self.assertEqual(q.check(r, ans), (False, True))
