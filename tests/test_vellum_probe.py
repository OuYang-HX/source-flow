"""Small, author-written Go inputs only. No registered exercise is needed."""
from copy import deepcopy
import unittest

from evaluation.quality import vellum_probe as p


def ink(variant):
    head = "package sheet\nfunc selectInk(a int,b int) int {return b}\nfunc use(n int) {}\n"
    first = {"short": "a:=13", "typed": "var a int = 13", "inferred": "var a = 13"}[variant]
    source = head + ("func draw(flag bool, other bool) { " + first +
                     "; b:=24; z:=selectInk(a,b); if flag { z=a }; use(z) }")

    def span(text):
        at = source.index(text)
        return [at, at + len(text)]

    return p._adapt(dict(id="sample_" + variant, split="calibration", family="sample",
                         language="go", source=source, variant=variant, group="regular",
                         target=[len(head), len(source)], tickets=[span("13"), span("24")],
                         events=[span("use(z)")], rows=[[0, 2], [0, 2], [2, 0], [2, 0]]))


class VellumProbe(unittest.TestCase):
    def setUp(self):
        self.cases = [ink(v) for v in sorted(p.VARIANTS)]
        self.points = p.base._points(self.cases)
        self.packet = p._capture(self.cases, self.points)

    def test_three_spellings(self):
        for case in self.cases:
            key = case["id"]
            before, after = self.packet["answers"][key]
            self.assertEqual(before["reason"] == "solved", case["variant"] == "short")
            self.assertEqual(after["reason"], "solved")
            observed, edges = p.base._observe(case, after, "after", self.points[key])
            self.assertEqual(edges, 1)
            self.assertEqual(observed, dict(states=[[0, 2], [2, 0]], counts=[2, 2], status="none"))
        self.assertEqual(p.legacy(self.packet), p._capture(self.cases, self.points, True))

    def test_evidence_tampering(self):
        case = self.cases[0]
        row = deepcopy(self.packet["answers"][case["id"]][-1])
        slot = row["answer"]["facts"][p.FACT]["slots"][2]
        slot["writes"][0]["returnLink"]["parameterIndex"] = 0
        with self.assertRaises(ValueError):
            p.base._observe(case, row, "after", self.points[case["id"]])

    def test_wrong_marker_or_range(self):
        for change in ({"events": [[0, 1]]}, {"tickets": [[False, 2]]}, {"target": [0, 10240]}):
            with self.assertRaises(ValueError):
                p._adapt(dict(self.cases[0], **change))

    def test_family_split_is_atomic(self):
        rows = [dict(c, family=str(n)) for n in range(24) for c in self.cases]
        self.assertEqual(len(p._families(rows)), 24)
        for change in ({"split": "holdout"}, {"rows": [[0, 1]] * 4}, {"variant": "short"}):
            with self.assertRaises(ValueError):
                p._families([dict(rows[0], **change), *rows[1:]])

    def test_no_credit_on_different_witness_or_incomplete_family(self):
        self.assertEqual(p.project({"witnessDifferences": ["unexpected"]}), [])
        self.assertEqual(p.project({"witnessDifferences": [],
                                    "parity": {"a": {"after": {"same": True, "exact": False}}}}), [])
