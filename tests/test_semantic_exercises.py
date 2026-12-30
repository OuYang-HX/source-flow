"""Pure protocol checks. No grammar, source execution or analyzed candidate needed."""
from __future__ import annotations

import copy
import unittest

from evaluation.quality import semantic_exercises as panel
from evaluation.quality.semantic_judge import compare, mechanism


class SemanticExercises(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.q, cls.y = panel.freeze()

    def example(self, code, family):
        for q, y in zip(self.q, self.y, strict=True):
            if y["cwe"] == code and y["family"] == family:
                return q, y
        self.fail("missing case")

    def test_panel(self):
        self.assertEqual(panel.digest(panel.manifest()),
                         "2895676196e2d38419b2df89322a89bcc1c0648b0860e6cbe83e8dfd5cf35a11")
        for q, y in zip(self.q, self.y, strict=True):
            self.assertEqual(y["id"], q["id"])
            self.assertNotIn("changed", q)
            self.assertNotIn("cwe", q)
            raw = q["source"].encode()
            for request in q["requests"]:
                site = request["site"]
                lo, hi = (site["byteOffset"][k] for k in ("start", "end"))
                self.assertLess(lo, hi)
                self.assertEqual(site["line"], raw[:lo].count(b"\n") + 1)
                text = raw[lo:hi].decode()
                self.assertEqual(text, text.strip())
                self.assertTrue(text)
                self.assertIn(request["anchor"], panel.SELECTORS)

    def test_hand_tables(self):
        for q, y in zip(self.q, self.y, strict=True):
            policy, code = q["policy"], y["cwe"]
            if code == 1049:
                facts = {"query": dict(relation=y["table"], joins=len(y["joins"]), nested=len(y["nested"]))}
            elif code == 694:
                facts = {"point": {"sharedByDistinct": [i for i, (a, b, x, z) in enumerate(y["masks"])
                                                         if a != b and x == z]}}
            else:
                facts = {k: v["value"] for k, v in y["values"].items()}
                if None in facts.values():
                    self.assertIsNone(y["changed"])
                    continue
            self.assertIs(compare(policy, facts), y["changed"], (code, y["family"]))

    def test_no_crossing_paths(self):
        q, y = self.example(694, "exclusive")
        self.assertTrue(any(a != b for a, b, x, z in y["masks"]))
        self.assertTrue(any(x == z for a, b, x, z in y["masks"]))
        self.assertFalse(any(a != b and x == z for a, b, x, z in y["masks"]))
        self.assertIs(y["changed"], False)

    def test_refusals_are_retained(self):
        data = panel.population(self.q)
        hits = {name: [] for name in data}
        replies = {q["id"]: {req["key"]: dict(file=q["file"], **req["site"],
                   facts={req["fact"]: dict(complete=False, reasons=["unmodeled"])}) for req in q["requests"]}
                   for q in self.q}
        additions, report = panel.tally(replies, hits)
        self.assertEqual(additions, [])
        self.assertEqual(report["transport"]["totals"]["missed"], 423)
        self.assertEqual(report["grades"], {"missed-anchor": 157, "guard-unresolved": 86})
        for group in report["stats"].values():
            for row in group.values():
                self.assertEqual(row["positive"] + row["negative"], row["unknown"])
                self.assertEqual(row["negative"], row["negativeRetained"])
                self.assertEqual(row["positiveMissed"], 0)

    def test_wrong_position_is_not_an_abstention(self):
        q, y = self.example(232, "low")
        req = q["requests"][0]
        def step(loc, role):
            return dict(file=q["file"], role=role, **loc)
        supplied = dict(kind="integer", value=y["values"]["effect"]["value"], complete=True, reasons=[],
                        evidence=[step(req["site"], "call"), step(y["values"]["effect"]["callee"], "callee")])
        row = dict(file=q["file"], **req["site"], facts={"state": supplied})
        self.assertEqual(mechanism(q, y, req, row)["status"], "exact")
        wrong = copy.deepcopy(row)
        wrong["facts"]["state"]["evidence"][1]["byteOffset"]["start"] += 1
        self.assertEqual(mechanism(q, y, req, wrong)["status"], "incorrect")
        supplied["evidence"].pop()
        self.assertEqual(mechanism(q, y, req, row)["status"], "insufficient")

    def test_sql_requires_nested_ranges(self):
        q, y = self.example(1049, "scalar-boundary")
        site = q["requests"][0]
        statement = dict(kind="select", **site["site"], joins=y["joins"],
                         nested=[dict(**s, kind="select", nested=[]) for s in y["nested"]],
                         relations=[dict(**y["table"], kind="object_reference")])
        query = dict(complete=True, reasons=[], statements=[statement])
        row = dict(file=q["file"], **site["site"], facts={"syntax": dict(complete=True, reasons=[], query=query)})
        self.assertEqual(mechanism(q, y, site, row)["status"], "exact")
        statement["nested"] = []
        self.assertEqual(mechanism(q, y, site, row)["status"], "incorrect")
