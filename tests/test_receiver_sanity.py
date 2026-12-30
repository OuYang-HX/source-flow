"""The receiver stress panel is checked with invented answers only."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import receiver_sanity as panel


def fake(q):
    data = dict(complete=False, reasons=["unresolved"], evidence=[])
    if q["policy"] == "finite":
        data.update(complete=True, storageType="int", reasons=[], values=q["values"][:],
                    interval=dict(lower=min(q["values"]), upper=max(q["values"])))
        data["evidence"].append(dict(role="call", **q["selection"]))
        for t in q["targets"]:
            data["evidence"].append(dict(role="callee", **t["method"]))
            data["evidence"].append(dict(role="return", **t["result"]))
    return deepcopy(dict(**q["selection"], facts=dict(inferred_constraints=data)))


class ReceiverSanityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = panel.panel()
        cls.queries = [q for r in cls.rows for q in r["queries"]]

    def test_positions(self):
        self.assertEqual(len(self.rows),94)
        self.assertEqual(len({q["id"] for q in self.queries}),113)
        self.assertEqual(Counter(q["policy"] for q in self.queries),dict(finite=101,open=3,invalid=6,incomplete=3))
        for scene in self.rows:
            def text(where):
                raw = scene["files"][where["file"]].encode()
                a,b = where["byteOffset"]["start"],where["byteOffset"]["end"]
                self.assertTrue(0 <= a < b <= len(raw))
                self.assertEqual(where["line"], raw[:a].count(b"\n")+1)
                return raw[a:b].decode()
            for q in scene["queries"]:
                self.assertTrue(text(q["selection"]).startswith(text(q["receiver"])+".cells("))
                if q["declaration"]:
                    self.assertIn("int cells(",text(q["declaration"]))
                for t in q["targets"]:
                    self.assertEqual(str(t["value"]),text(t["result"]))
                    self.assertIn("return "+str(t["value"])+";", text(t["method"]))

    def test_perfect_and_missing(self):
        report = panel.score(self.rows, {q["id"]:fake(q) for q in self.queries})["totals"]
        self.assertEqual((report["withRuntimePositions"],report["unresolved"]),(101,12))
        self.assertEqual(panel.score(self.rows,{})["totals"]["error"],113)

    def test_singleton_interval_and_set(self):
        q = next(q for q in self.queries if len(q["values"]) == 1)
        a = fake(q)
        fact = a["facts"]["inferred_constraints"]
        del fact["values"]
        self.assertEqual(panel.grade(q,a)["status"],"exact")
        fact.update(values=q["values"])
        del fact["interval"]
        self.assertEqual(panel.grade(q,a)["status"],"exact")
        fact.update(interval=dict(lower=0,upper=1))
        self.assertEqual(panel.grade(q,a)["status"],"excluded")

    def test_unions(self):
        q = next(q for q in self.queries if len(q["values"]) > 1)
        a = fake(q)
        fact = a["facts"]["inferred_constraints"]
        del fact["values"]
        self.assertEqual(panel.grade(q,a)["status"],"wider")
        fact["values"] = q["values"][1:]
        self.assertEqual(panel.grade(q,a)["status"],"excluded")
        fact.update(interval=dict(lower=None,upper=None), values=None)
        self.assertEqual(panel.grade(q,a)["status"],"type-only")

    def test_same_value_two_implementations(self):
        q = next(q for q in self.queries if len(q["targets"]) == 2 and len(q["values"]) == 1)
        a = fake(q)
        del a["facts"]["inferred_constraints"]["evidence"][-2:]
        details = panel.grade(q,a)
        self.assertEqual(details["status"],"exact")
        self.assertEqual(details["evidence"]["method"],"partial")
        self.assertFalse(details["withRuntimePositions"])

    def test_source_declaration_and_controls(self):
        q = next(q for q in self.queries if len(q["targets"]) == 1 and q["targets"][0]["method"] != q["declaration"])
        a = fake(q)
        a["facts"]["inferred_constraints"]["evidence"][1].update(q["declaration"])
        self.assertEqual(panel.grade(q,a)["evidence"]["method"],"declaration")
        for kind, expected in (("open","excluded-open"),("invalid","invalid-assertion"),
                               ("incomplete","unsupported-assertion")):
            q = next(q for q in self.queries if q["policy"] == kind)
            a = fake(q)
            fact = a["facts"]["inferred_constraints"]
            fact.update(values=[91])
            self.assertEqual(panel.grade(q,a)["status"],"residual")
            fact.update(complete=True, reasons=[])
            self.assertEqual(panel.grade(q,a)["status"], expected)


if __name__ == "__main__":
    unittest.main()
