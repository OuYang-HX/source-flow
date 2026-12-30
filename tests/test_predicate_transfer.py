"""Pure scoring tests. No parser, database, runtime for source snippets or engine import."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import predicate_transfer as pt


def reply(scene,ctx):
    sql=scene["lang"]=="sql"
    contents=ctx["expected"]
    trace=dict(kind="sql-predicate" if sql else "predicate-table")
    if contents is None:
        trace.update(complete=False,status="unknown",verdict="unknown",inputs=None,counts=None,reasons=["open"])
        trace["columns" if sql else "parameters"]=[]
    else:
        trace.update(complete=True,status="exact",reasons=[],**contents)
    return deepcopy(dict(file=scene["file"],**scene["selection"],facts={pt._key(scene):trace}))


class PredicateTransferScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portable=pt.panel("portable")
        cls.sql=pt.panel("sql")

    def test_panels_and_independent_table_invariants(self):
        for group,scenes,spec in (("portable",self.portable,(148,414,308,5516)),("sql",self.sql,(37,78,62,650))):
            seen=set()
            exact=checks=points=0
            for scene in scenes:
                data=scene["source"].encode()
                sql=group=="sql"
                labels=pt._labels(sql)
                for ctx in scene["contexts"]:
                    self.assertNotIn(ctx["id"],seen)
                    seen.add(ctx["id"])
                    checks+=1
                    ideal=reply(scene,ctx)
                    grade=pt.grade(scene,ctx,ideal)
                    self.assertEqual(grade["outcome"],"strict" if ctx["expected"] else "withheld")
                    goal=ctx["expected"]
                    if not goal:
                        continue
                    exact+=1
                    vectors=pt._points(ctx,sql)
                    size=len(vectors)
                    self.assertEqual(size,goal["inputs"])
                    self.assertTrue(1<=size<=256)
                    points+=size
                    table=pt._bits(goal,labels,size)
                    self.assertTrue(all(len(x)==1 for x in table))
                    self.assertEqual(dict(Counter(t[0] for t in table)),{k:v for k,v in goal["counts"].items() if v})
                    for name in labels:
                        first=next((list(p) for p,t in zip(vectors,table) if t==[name]),None)
                        self.assertEqual(goal[name+"Witness"],first)
                    for axis in goal["columns" if sql else "parameters"]:
                        where=axis["reference" if sql else "declaration"]
                        a,b=where["byteOffset"]["start"],where["byteOffset"]["end"]
                        self.assertTrue(data[a:b].decode())
                        self.assertEqual(data[:a].count(b"\n")+1,where["line"])
            self.assertEqual((len(scenes),checks,exact,points),spec)

    def test_minimal_disagreement(self):
        scene=self.portable[0]
        ctx=scene["contexts"][0]
        ans=reply(scene,ctx)
        trace=ans["facts"][pt._key(scene)]
        for name in ("trueBits","falseBits"):
            bits=list(trace[name])
            for i in (5,3):
                bits[i]="0" if bits[i]=="1" else "1"
            trace[name]="".join(bits)
        grade=pt.grade(scene,ctx,ans)
        self.assertEqual(grade["firstMismatch"]["index"],3)
        self.assertEqual(grade["firstMismatch"]["point"],list(pt._points(ctx,False)[3]))
        self.assertEqual(grade["counts"]["incorrectPoints"],2)
        self.assertIn("wrong-bit",grade["issues"])

    def test_unknown_is_a_result(self):
        scene,ctx=next((s,c) for s in self.sql for c in s["contexts"]
                       if c["expected"] and c["expected"]["verdict"]=="always-unknown")
        ans=reply(scene,ctx)
        trace=ans["facts"]["sql_predicate"]
        self.assertIsNotNone(trace["unknownWitness"])
        self.assertIsNone(trace["falseWitness"])
        trace["falseBits"]=trace["unknownBits"]
        self.assertIn("not-one-hot",pt.grade(scene,ctx,ans)["issues"])
        self.assertEqual(pt.grade(scene,ctx,ans)["firstMismatch"]["index"],0)
        trace["unknownBits"]="0"
        trace["complete"]=False
        self.assertIn("residual",pt.grade(scene,ctx,ans)["issues"])

    def test_first_witness_and_projection(self):
        scene,ctx=next((s,c) for s in self.sql for c in s["contexts"] if c["expected"]
                       and c["expected"]["counts"]["true"]>1 and c["expected"]["passed"] is None)
        ans=reply(scene,ctx)
        trace=ans["facts"]["sql_predicate"]
        trace["passed"]=trace["counts"]["true"]
        vector=pt._points(ctx,True)
        trace["trueWitness"]=list(vector[trace["trueBits"].rfind("1")])
        result=pt.grade(scene,ctx,ans)
        self.assertIn("trueWitness",result["issues"])
        self.assertIn("passed",result["issues"])
        self.assertIsNone(result["firstMismatch"])

    def test_scope_and_type_sensitive_comparison(self):
        scene=self.sql[0]
        ctx=scene["contexts"][0]
        ans=reply(scene,ctx)
        fact=ans["facts"]["sql_predicate"]
        fact["columns"][0]["reference"]["byteOffset"]["start"]+=1
        self.assertIn("axis-evidence",pt.grade(scene,ctx,ans)["issues"])
        fact["columns"]=ctx["expected"]["columns"]
        fact["columns"]=deepcopy(fact["columns"])
        values=fact["columns"][0]["values"]
        values[values.index(0)]=False
        self.assertIn("axis-evidence",pt.grade(scene,ctx,ans)["issues"])
        ans["line"]+=1
        self.assertIn("unaligned",pt.grade(scene,ctx,ans)["issues"])
        self.assertEqual(pt.grade(scene,ctx,ans)["counts"]["unobservedPoints"],ctx["expected"]["inputs"])

    def test_protected_and_rejected(self):
        for scene in self.portable+self.sql:
            for ctx in scene["contexts"]:
                if ctx["expected"] is not None:
                    continue
                ans=reply(scene,ctx)
                trace=ans["facts"][pt._key(scene)]
                trace["inputs"]=2
                self.assertEqual(pt.grade(scene,ctx,ans)["outcome"],"invalidUnknown")
                trace.update(complete=True,reasons=[])
                self.assertEqual(pt.grade(scene,ctx,ans)["outcome"],"overclaim")
                expected="requestRejected" if ctx["policy"]=="invalid-request" else "queryError"
                self.assertEqual(pt.grade(scene,ctx,dict(error="ValueError",validator=True))["outcome"],expected)


if __name__=="__main__":
    unittest.main()
