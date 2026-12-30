"""Score only fabricated answers. No compiler, Java parser or analysis implementation."""
from copy import deepcopy
import unittest

from evaluation.quality import invocation_applicability as p


def predicted(row, *, extras=False):
    goal = row["expected"]
    locations = goal["locations"]
    evidence = locations["required"] + locations["inner"]
    if extras:
        evidence += locations["optional"] + locations["decision"]
    if goal["boundary"]:
        result = dict(complete=False,reasons=["open"],basis="unknown",evidence=evidence)
    else:
        v = goal["values"]
        result = dict(complete=True,reasons=[],basis="finite",values=v,evidence=evidence,
                      storageType=goal["storageType"],kind="integer",interval=dict(lower=min(v),upper=max(v)))
    return deepcopy(dict(**row["selection"],facts={p.FACT:result}))


class ApplicabilityScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=p.panel()

    def test_registered_labels(self):
        self.assertEqual(len(self.rows),82)
        for extras in (True,False):
            summary=p.score(self.rows,{r["id"]:predicted(r,extras=extras) for r in self.rows})
            self.assertTrue(all(not d["issues"] for d in summary["details"].values()))
            counts=summary["totals"]
            self.assertEqual((counts["strict"],counts["withheld"]),(41,41))
            self.assertEqual(counts["required-return-hit"],43)
            self.assertEqual(counts["inner-return-hit"],10)
            if extras:
                self.assertEqual(counts["all-evaluated"],41)
            else:
                self.assertLess(counts["all-evaluated"],41)

    def test_unsupported_or_invalid_remain_unknown(self):
        for row in self.rows:
            if not row["expected"]["boundary"]:
                continue
            pred = predicted(row)
            f=pred["facts"][p.FACT]
            f.update(complete=True,reasons=[],interval=dict(lower=2,upper=2))
            self.assertIn("false-completion",p.grade(row,pred)["issues"])
            f.update(complete=False,reasons=["unavailable"])
            self.assertEqual(p.grade(row,pred)["counts"]["overclaim"],1)

    def test_declared_but_inapplicable(self):
        row=next(r for r in self.rows if r["applicability"]=="incompatible")
        pred=predicted(row)
        evidence=pred["facts"][p.FACT]["evidence"]
        for role in ("callee","return"):
            evidence[:]=[dict(role=role,**row["selection"])]
            self.assertIn("outside-"+role,p.grade(row,pred)["issues"])

    def test_inner_position_and_repeated_occurrences(self):
        row=next(r for r in self.rows if r["expected"]["locations"]["inner"])
        pred=predicted(row)
        e=pred["facts"][p.FACT]["evidence"]
        e.extend(e[:2])
        self.assertEqual(p.grade(row,pred)["counts"]["strict"],1)
        changed=next(i for i in e if i in row["expected"]["locations"]["inner"] and i["role"]=="return")
        changed["byteOffset"]["start"] += 1
        grade=p.grade(row,pred)
        self.assertIn("missing-inner-return",grade["issues"])
        self.assertNotIn("missing-required-return",grade["issues"])

    def test_holes_and_partial_proofs(self):
        row=next(r for r in self.rows if len(r["expected"]["values"])>1 and
                 r["expected"]["values"][-1]-r["expected"]["values"][0] > len(r["expected"]["values"])-1)
        pred=predicted(row)
        report=pred["facts"][p.FACT]
        report["values"].pop()
        self.assertIn("narrow",p.grade(row,pred)["issues"])
        del report["values"]
        report["basis"]="narrower"
        self.assertIn("wide",p.grade(row,pred)["issues"])
        self.assertIn("unaligned",p.grade(row,None)["issues"])

    def test_storage_type_and_changed_file(self):
        row=self.rows[0]
        pred=predicted(row)
        pred["facts"][p.FACT]["storageType"]=None
        self.assertIn("missing-storage",p.grade(row,pred)["issues"])
        pred=predicted(row)
        pred["facts"][p.FACT]["evidence"][1]["file"]="Other.java"
        self.assertIn("outside-callee",p.grade(row,pred)["issues"])
        self.assertIn("missing-required-callee",p.grade(row,pred)["issues"])


if __name__ == "__main__":
    unittest.main()
