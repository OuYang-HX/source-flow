"""Synthetic scorer and registration checks. No analyzer import is needed."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.quality import local_predicates as study
from evaluation.quality.local_predicate_cases import DOMAINS, SAFE, freeze


class MeasurementTest(TestCase):
    def setUp(self):
        self.q = dict(id="A",file="Item.java",source="// 画\nheight\n",
                      site=dict(line=2,byteOffset={"start":7,"end":13}))
        self.y = dict(id="A",family="mock",track="mock",storage="int",
                      inputType="int",mode="narrow",transport=False,runs=[[1,1],[5,5]])

    def score(self, *, complete=True, wrong_site=False, **fields):
        q = self.q
        pos = dict(file=q["file"],**q["site"])
        fact = dict(complete=complete,reasons=[] if complete else ["insufficient"],
                    basis="finite" if complete else "unknown",kind="integer",storageType="int",
                    evidence=[dict(role="definition",**pos)] if complete else [])
        fact.update(fields)
        reply = dict(**pos,language="java",facts={study.FACT:fact})
        if wrong_site:
            reply["byteOffset"] = dict(start=7,end=9)
        return study.judge(q,self.y,reply)

    def test_commitment_and_utf8(self):
        info = study.manifest()
        self.assertEqual(info["mode"], {"empty":22,"full":52,"full-hull":18,"narrow":250})
        self.assertEqual(info["audit"]["count"],342)
        self.assertEqual(info["transport"],8)
        q,y = freeze()
        self.assertEqual(len({i["source"] for i in q}),332)
        self.assertEqual(sum(i["site"]["byteOffset"]["start"] !=
                             len(i["source"].encode()[:i["site"]["byteOffset"]["start"]].decode())
                             for i in q),342)
        for item in y:
            self.assertEqual(sum(b-a+1 for a,b in item["runs"]),int(item["size"]))

    def test_freeze_is_single_use(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"sealed"
            study.register(root)
            with self.assertRaises(FileExistsError):
                study.register(root)
            self.assertEqual(study._check_lock(root),freeze())
            (root/"questions.json").write_text("[]\n")
            with self.assertRaises(ValueError):
                study._check_lock(root)

    def test_reachable_precision(self):
        hull = dict(lower=1,upper=5)
        exact = self.score(values=[5,1],interval=hull)
        self.assertTrue(exact["strictSuccess"])
        self.assertEqual(exact["metric"],"exact-set")
        tight = self.score(interval=hull,basis="narrower")
        self.assertEqual(tight["metric"],"tight-hull")
        self.assertTrue(tight["tightSupported"])
        self.assertFalse(tight["strictSuccess"])
        extra = self.score(values=[1,3,5],interval=hull)
        self.assertEqual(extra["metric"],"extra-values")
        self.assertTrue(extra["extremaTight"])
        self.assertEqual(self.score(interval=dict(lower=-1,upper=6),basis="narrower")["metric"],"wide")
        self.y["runs"] = [[1,5]]
        self.assertEqual(self.score(interval=hull,basis="narrower")["metric"],"exact-interval")
        self.assertEqual(self.score(values=[1,2,3,5],interval=hull)["metric"],"excluded")

    def test_simultaneous_constraints(self):
        dropped = self.score(values=[1],interval=dict(lower=1,upper=5))
        self.assertEqual(dropped["metric"],"excluded")
        self.assertTrue(dropped["valuesExclude"])
        self.assertFalse(dropped["intervalExcludes"])
        conflict = self.score(values=[1,5],interval=dict(lower=1,upper=4))
        self.assertEqual(conflict["metric"],"excluded")
        self.assertIn("inconsistent-pair",conflict["problems"])
        self.assertTrue(conflict["intervalExcludes"])
        self.assertFalse(conflict["valuesExclude"])
        self.assertEqual(conflict["intersection"],[[1,1]])
        self.assertFalse(self.score(values=[1,5,6],interval=dict(lower=1,upper=5))["strictSuccess"])

    def test_guard_controls(self):
        self.assertEqual(self.score(complete=False)["metric"],"unknown")
        self.y.update(mode="empty",runs=[])
        self.assertTrue(self.score(complete=False)["strictSuccess"])
        self.assertEqual(self.score(values=[1])["metric"],"vacuous")
        self.y.update(mode="full",runs=[list(DOMAINS["int"])])
        self.assertEqual(self.score(complete=False)["metric"],"protected")
        self.assertEqual(self.score(values=[1,2])["metric"],"excluded")
        self.assertFalse(self.score(complete=False,values=[1])["strictSuccess"])
        self.assertEqual(self.score(interval=dict(lower=None,upper=DOMAINS["int"][1]))["metric"],"full-claim")
        lo,hi = DOMAINS["int"]
        self.y.update(mode="full-hull",runs=[[lo,lo],[hi,hi]])
        self.assertEqual(self.score(complete=False)["metric"],"unknown")

    def test_large_signed_endpoints(self):
        lo,hi = DOMAINS["long"]
        self.y.update(storage="long",runs=[[lo,SAFE]])
        result = self.score(storageType="long",basis="narrower",interval=dict(lower=None,upper=SAFE))
        self.assertEqual(result["intersection"],[[lo,SAFE]])
        self.assertTrue(result["strictSuccess"])
        unconfirmed = self.score(interval=dict(lower=None,upper=SAFE))
        self.assertEqual(unconfirmed["metric"],"malformed")
        self.assertIn("unconfirmed-endpoint",unconfirmed["problems"])
        self.y.update(runs=[[hi-1,hi]])
        result = self.score(storageType="long",values=[hi-1,hi])
        self.assertTrue(result["rawBeyondSafe"] and result["strictSuccess"])

    def test_damaged_evidence_and_responses(self):
        damaged = self.score(values=[1,5],evidence=[dict(role="guard",file="Item.java",
                                                       line=1,byteOffset={"start":4,"end":5})])
        self.assertIn("location",damaged["evidenceProblems"])
        self.assertFalse(damaged["strictSuccess"])
        self.assertIn("target",self.score(values=[1,5],wrong_site=True)["evidenceProblems"])
        self.assertFalse(self.score(values=[1,5],evidence=[])["strictSuccess"])
        self.assertFalse(self.score(values=[True,5])["valid"])
        self.assertFalse(self.score(values=[1,5],storageType=None)["valid"])
        self.assertFalse(self.score(interval={"lower":None,"upper":None})["valid"])
        self.assertFalse(study.judge(self.q,self.y,{"error":"no reply"})["valid"])

    def test_projection_does_not_hide_instability(self):
        calls = []
        class Dummy:
            def __init__(self, files):
                self.old = {}
                calls.append(list(files))

            def at(self, file, start, end, *, facts):
                self.old.update(file=file,byteOffset=dict(start=start,end=end),request=facts)
                return self.old

        q,y = freeze()
        first,t = study._pass(q,Dummy)
        back,_ = study._pass(q,Dummy,True)
        self.assertEqual(len(calls),664)
        self.assertEqual([i["reply"]["byteOffset"] for i in first],[i["site"]["byteOffset"] for i in q])
        self.assertEqual(sum(i["fresh"] for i in t["queries"]),332)
        self.assertEqual(first,back[::-1])
        back[-1]["reply"] = {"error":"mock"}
        replay = study._project(q,y,first,back)
        self.assertEqual(replay["changedAnswers"],[q[0]["id"]])
        with self.assertRaises(ValueError):
            study.grade(q,y,first[:-1])

