"""Synthetic responses only. Do not parse or execute Java snippets."""
from copy import deepcopy
import unittest

from evaluation.quality import return_evidence as protocol


def answer(q, *, extra=False):
    positions = q["locations"]
    evidence = positions["primary"] + positions["inner"]
    if extra:
        evidence += positions["decision"] + positions["eager"] + positions["allowed"]
    if q["boundary"]:
        result = dict(complete=False, reasons=["unknown"], basis="unknown", evidence=evidence)
    else:
        values = q["values"]
        result = dict(complete=True, reasons=[], kind="integer", storageType=q["storageType"],
                      values=values, basis="finite", interval=dict(lower=min(values),upper=max(values)),
                      evidence=evidence)
    return dict(**q["selection"], facts={protocol.FACT:deepcopy(result)})


def score(q, a):
    return protocol.grade(q, a, set())


class TestReturnEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = protocol.manifest()
        cls.queries = [q for r in cls.rows for q in r["queries"]]

    def test_complete_fixture(self):
        self.assertEqual((len(self.rows), len(self.queries)),(45,110))
        for extra in [False,True]:
            answers = {q["id"]:answer(q,extra=extra) for q in self.queries}
            scores = protocol.score(self.rows,answers)
            self.assertEqual(scores["totals"]["strict"],97)
            self.assertEqual(scores["totals"]["withheld"],13)
            self.assertTrue(all(not t["issues"] for t in scores["details"].values()))
            if extra:
                self.assertEqual(scores["totals"]["all-evaluated"],97)
            else:
                self.assertLess(scores["totals"]["all-evaluated"],97)

    def test_remove_one_return_or_change_line(self):
        q = next(q for q in self.queries if len(q["locations"]["primary"]) > 3)
        a = answer(q)
        e = a["facts"][protocol.FACT]["evidence"]
        removed = e.pop(2)
        self.assertIn("missing-primary-return", score(q,a)["issues"])
        self.assertEqual(score(q,a)["numeric"], "exact")
        e.append(removed)
        removed["line"] += 1
        self.assertIn("wrong-return-offset", score(q,a)["issues"])

    def test_nested_and_repeated(self):
        q = next(q for q in self.queries if any(p["role"]=="return" for p in q["locations"]["inner"]))
        a = answer(q)
        e = a["facts"][protocol.FACT]["evidence"]
        e.extend(e[:3])
        self.assertEqual(score(q,a)["metrics"]["strict"],1)
        e.remove(next(p for p in q["locations"]["inner"] if p["role"]=="return"))
        self.assertIn("missing-inner-return",score(q,a)["issues"])
        self.assertNotIn("missing-primary-return",score(q,a)["issues"])

    def test_bounds_and_holes(self):
        q = next(q for q in self.queries if len(q["values"])==2 and q["values"][1]-q["values"][0]>1)
        a = answer(q)
        r = a["facts"][protocol.FACT]
        r["values"].pop()
        self.assertEqual(score(q,a)["numeric"],"omitted")
        del r["values"]
        r["basis"]="narrower"
        self.assertEqual(score(q,a)["numeric"],"wider")
        r["interval"]["upper"] -= 1
        self.assertEqual(score(q,a)["numeric"],"omitted")

    def test_protection_and_metadata(self):
        q = next(q for q in self.queries if q["boundary"]=="missing")
        a = answer(q)
        r = a["facts"][protocol.FACT]
        self.assertEqual(score(q,a)["metrics"]["withheld"],1)
        r["evidence"]=[dict(q["selection"],role="callee")]
        self.assertEqual(score(q,a)["metrics"]["overclaim"],1)
        r["evidence"]=[]
        r["values"]=[4]
        self.assertIn("residual",score(q,a)["issues"])
        r.update(complete=True,reasons=[])
        self.assertIn("false-confirmation",score(q,a)["issues"])
        self.assertIn("unaligned",score(q,None)["issues"])

    def test_change_target_or_source(self):
        q=self.queries[0]
        a=answer(q)
        a["facts"][protocol.FACT]["evidence"][1]["file"]="Other.java"
        self.assertIn("outside-callee",score(q,a)["issues"])
        a=answer(q)
        a["line"] += 1
        self.assertIn("unaligned",score(q,a)["issues"])


if __name__=="__main__":
    unittest.main()
