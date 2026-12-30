"""Offline checks of the scoring protocol without any parser or analyzer."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import receiver_transfer as rt


def fake(q):
    ok = q["policy"] in rt.KNOWN
    fact = dict(complete=ok, evidence=[], reasons=[] if ok else ["unresolved"])
    if ok:
        fact.update(storageType="int", interval=dict(lower=q["value"], upper=q["value"]), values=[q["value"]])
        for loc, role in (("selection", "call"), ("declaration","callee"), ("result", "return")):
            fact["evidence"].append(dict(role=role, **deepcopy(q[loc])))
    return dict(scope=q["scope"][:], facts={"inferred_constraints": fact}, **deepcopy(q["selection"]))


class ReceiverTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rt.panel()
        cls.items = [q for r in cls.rows for q in r["queries"]]

    def test_positions_and_counts(self):
        self.assertEqual(len({q["id"] for q in self.items}), 186)
        self.assertEqual(dict(Counter(q["policy"] for q in self.items)),
                         {"direct":118, "extended":29, "ill-formed":22, "missing":7, "open":8, "no-normal":2})
        self.assertEqual(sum(len(r["files"]) > 1 for r in self.rows), 163)
        for row in self.rows:
            for q in row["queries"]:
                for field in ("receiver", "selection", "binder", "result", "declaration"):
                    loc = q[field]
                    if loc is None:
                        continue
                    src = row["files"][loc["file"]].encode()
                    start, end = loc["byteOffset"]["start"], loc["byteOffset"]["end"]
                    self.assertTrue(0 <= start < end <= len(src))
                    self.assertEqual(1+src[:start].count(b"\n"),loc["line"])
                    self.assertTrue(src[start:end].decode())
                for outer, inner in (("selection","receiver"),("declaration","result")):
                    if q[outer] is not None:
                        a,b=q[outer]["byteOffset"],q[inner]["byteOffset"]
                        self.assertTrue(a["start"]<=b["start"]<b["end"]<=a["end"])
                        self.assertEqual(q[outer]["file"],q[inner]["file"])

    def test_ideal_and_missing(self):
        answers={q["id"]:fake(q) for q in self.items}
        report=rt.score(self.rows, answers)
        self.assertEqual(report["totals"]["strict"],147)
        self.assertEqual(report["totals"]["withheld"],39)
        self.assertEqual(rt.score(self.rows,{})["totals"]["queryError"],186)

    def test_same_value_distinct_declaration(self):
        left,right=next(r["queries"] for r in self.rows if r["family"]=="coincident")
        self.assertEqual(left["value"],right["value"])
        answer=fake(left)
        fact=answer["facts"]["inferred_constraints"]
        fact["evidence"][1].update(right["declaration"])
        fact["evidence"][2].update(right["result"])
        score=rt.grade(left,answer)
        self.assertEqual(score["counts"]["exactValue"],1)
        self.assertEqual(score["outcome"],"different")
        self.assertEqual(score["issues"],["wrong-target","wrong-return"])

    def test_explicit_binding_separate(self):
        q=self.items[0]
        answer=fake(q)
        fact=answer["facts"]["inferred_constraints"]
        self.assertEqual(rt.grade(q,answer)["matches"]["binder"],[])
        fact["evidence"].append(dict(role="receiver binding",**q["binder"]))
        self.assertEqual(rt.grade(q,answer)["matches"]["binder"],["receiver binding"])
        answer["scope"][-1]="other"
        answer["byteOffset"]["end"]+=1
        self.assertEqual(rt.grade(q,answer)["issues"],["selection","scope"])

    def test_residue_and_union(self):
        q=next(q for q in self.items if q["policy"]=="open")
        response=fake(q)
        fact=response["facts"]["inferred_constraints"]
        fact["values"]=[1]
        self.assertEqual(rt.grade(q,response)["outcome"],"invalidUnknown")
        fact.update(complete=True,reasons=[],interval=dict(lower=1,upper=1))
        self.assertEqual(rt.grade(q,response)["outcome"],"overclaim")
        fact.update(values=[1,2],interval=dict(lower=1,upper=2))
        self.assertEqual(rt.grade(q,response)["outcome"],"reviewUnion")

    def test_interval_coverage(self):
        q=self.items[0]
        answer=fake(q)
        fact=answer["facts"]["inferred_constraints"]
        fact["values"]=[q["value"]+1]
        self.assertIn("excluded-value",rt.grade(q,answer)["issues"])
        fact["values"].append(q["value"])
        self.assertIn("imprecise-value",rt.grade(q,answer)["issues"])


if __name__=="__main__":
    unittest.main()
