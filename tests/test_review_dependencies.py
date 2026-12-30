"""Small checks of the review exercise, its control and independent labels."""
from __future__ import annotations

import copy
from importlib import import_module
import unittest

from evaluation.quality import review_dependencies as panel


class CrossFileReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = panel.freeze()
        cls.cases = {q["id"]: (q, y) for q, y in zip(cls.inputs, cls.labels, strict=True)}

    def test_frozen_panels_and_location_checks(self):
        self.assertEqual(len(self.cases), 603)
        self.assertEqual(len({k.rsplit("/", 1)[0] for k in self.cases}), 93)
        self.assertEqual(panel.digest(self.inputs), "a083a4008bb6f8125b6c2aca7634c7a2042a15a8946d15c8112e537cc4ed96dd")
        self.assertEqual(panel.digest(self.labels), "a56c83d64dfc3f02e2656a461f19a02669530b3d672a9826b9c93a216800717f")
        self.assertNotIn("java/lost-view/mapped", self.cases)
        for q, y in self.cases.values():
            for side in ("before", "after"):
                expected = y[side]
                if not expected:
                    continue
                for p in (expected, expected["literal"], *expected["calls"],
                          *(e["site"] for e in expected["calls"])):
                    if p is None:
                        continue
                    file, line, start, end = panel._point(p)
                    data = q[side][file].encode()
                    self.assertTrue(0 <= start < end <= len(data))
                    self.assertEqual(line, 1 + data.count(b"\n", 0, start))
                    self.assertTrue(data[start:end].decode())
        q, y = self.cases["python/text/text-pair"]
        self.assertEqual(y["after"]["line"], 3)  # Not the matching import name.
        self.assertEqual(y["after"]["value"], "Sand")

    def compare(self, key, outcome):
        module = import_module("jstring.review")
        methods = module._evaluate, module._evaluate_pair, module.Evaluator.updated
        q, y = self.cases[key]
        prepared = panel._prepare(q)
        full, _ = panel._run(module, prepared, control=True)
        inc, _ = panel._run(module, prepared, control=False, trace=True)
        self.assertEqual((module._evaluate, module._evaluate_pair, module.Evaluator.updated), methods)
        self.assertEqual(panel._encode(full["report"]), panel._encode(inc["report"]))
        self.assertEqual(panel._focus(inc["report"], y, q["profile"])[0], outcome)
        return dict(full=full, incremental=inc), y

    def test_complete_sides_and_fallbacks(self):
        for key, decision in (("java/chain/direct", "exact"), ("ts-js/guard/mapped", "exact"),
                              ("python/text/text-pair", "exact"), ("java/new-view/paired", "exact"),
                              ("python/lost-view/paired", "exact"), ("python/lost-target/combined", "deferred"),
                              ("ts-js/move-target/scalar", "exact"), ("java/same-name/structure", "structure")):
            with self.subTest(key=key):
                row, label = self.compare(key, decision)
                mode, refreshed = panel._work(row, label)
                self.assertNotEqual(mode, "count-error")
                if label["policy"] == "all":
                    self.assertEqual(mode, "full")
                if label["policy"] == "focus":
                    self.assertTrue(refreshed)

    def test_equal_reports_do_not_set_the_semantic_label(self):
        row, label = self.compare("python/chain-equal/direct", "exact")
        for mutation, expected in (("value", "wrong-value"), ("callee", "wrong-evidence"),
                                   ("site", "wrong-evidence"), ("status", "silent")):
            with self.subTest(mutation=mutation):
                report = copy.deepcopy(row["full"]["report"])
                item, = [r for r in report["items"] if r["file"] == label["after"]["file"]]
                fact = item["after"]["facts"]["interproc"]
                if mutation == "value":
                    fact["value"] = [True]
                elif mutation == "callee":
                    fact["calls"][-1]["file"] = "insets.py"
                elif mutation == "site":
                    fact["calls"][0]["site"]["byteOffset"]["start"] += 1
                else:
                    item.update(status="unchanged", needsReview=False)
                self.assertEqual(panel._focus(report, label, "direct")[0], expected)
        row["incremental"]["pending"].clear()
        self.assertEqual(panel._work(row, label)[0], "count-error")

    def test_reject_drift_and_incomplete_timing(self):
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            panel.observe(self.inputs[:-1])
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            panel.score(self.labels, dict(inputs=panel.digest(self.inputs), rows=[]))
        with self.assertRaisesRegex(ValueError, "even rounds"):
            panel.observe(self.inputs, 3)
        with self.assertRaisesRegex(ValueError, "missing timing"):
            panel.timing(dict(rounds=2, samples=[dict(incremental=[], full=[])]))


if __name__ == "__main__":
    unittest.main()
