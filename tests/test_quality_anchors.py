"""Transport, population and decision checks independent of the scanner binary."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from evaluation.quality import anchors as suite
from evaluation.quality import slice_trial


class AnchorTests(unittest.TestCase):
    def test_frozen_inputs_and_rule_denominators(self):
        self.assertEqual(sha256(Path(suite.anchor_rules.__file__).read_text(encoding="utf-8").encode()).hexdigest(),
                         suite._RULES_HASH)
        for fact, expected in [("initialization", (22, 43, 7)), ("conversions", (1020, 2740, 11))]:
            cases = list(suite._population(fact))
            self.assertEqual(suite._digest(cases), suite.INPUTS[fact])
            self.assertEqual(tuple(sum(r[-1] is b for r in cases) for b in (True, False, None)), expected)
            self.assertEqual(len({r[:4] for r in cases}), sum(expected))
            for ext, text, lo, hi, _ in cases:
                self.assertTrue(0 <= lo < hi <= len(text.encode()))
                self.assertIn(ext, suite.anchor_rules.LANGUAGES)

    def test_transport_markers_keep_misses_and_reject_missing_or_duplicate_records(self):
        sources = {"X.py": b"def f(n): return n"}
        marker = dict(file="./X.py", text="def f(n): return n", ruleId="function-py", language="Python",
                      severity="info", range={"byteOffset": {"start": 0, "end": 18}})
        hit = dict(marker, ruleId="initialization-py", text="n",
                   range={"byteOffset": {"start": 17, "end": 18}})
        def read(*rows):
            return suite._hits("initialization", sources, b"\n".join(json.dumps(r).encode() for r in rows))
        self.assertEqual(read(marker), {"X.py": []})
        self.assertEqual(read(hit, marker), {"X.py": [(17, 18)]})
        for bad in ([], [hit], [marker, marker], [marker, hit, hit],
                    [marker, dict(hit, text="m")], [marker, dict(hit, language="Java")]):
            with self.assertRaises(ValueError):
                read(*bad)

    def test_unknown_keeps_review_and_added_miss_is_distinct(self):
        self.assertEqual(suite._score(True, "remove")["addedMiss"], 1)
        self.assertEqual(suite._score(True, "miss")["syntaxMiss"], 1)
        self.assertEqual(suite._score(True, "unknown")["positiveReview"], 1)
        self.assertEqual(suite._score(False, "unknown")["negativeReview"], 1)
        self.assertEqual(suite._score(None, "keep")["positiveReview"], 0)
        for fact in suite.FACTS:
            self.assertEqual(suite._decision(fact, dict(complete=False, preservation="all")), "unknown")
        with self.assertRaises(ValueError):
            suite._aggregate([("rs", "one", True, "keep", 0), ("rs", "one", False, "keep", 0)])

    def test_new_reads_only_come_from_the_slice(self):
        raw = b"def f(w):\n    ignored=w+2\n    x=x+1\n    y=x\n    return y"
        pos = raw.rindex(b"y")
        direct, expanded, failed = slice_trial._analyse(raw, "a.py", [(pos, pos + 1)])
        self.assertEqual(failed, 0)
        self.assertEqual(len(direct), 1)
        self.assertEqual(len(expanded), 3)
        initial = raw.index(b"x+1")
        self.assertEqual(expanded[initial, initial + 1], "keep")
        ignored = raw.index(b"w+2")
        self.assertNotIn((ignored, ignored + 1), expanded)
        self.assertEqual(slice_trial._analyse(raw, "a.py", []), ({}, {}, 0))
