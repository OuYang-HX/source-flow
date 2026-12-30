"""A policy is separate from its measured truth table and from reviewer summaries."""
from copy import deepcopy
from itertools import product
import unittest

from evaluation.quality import input_exercises as study
from jstring import Inspector, acceptance
from jstring.review_context import _fact_summary


class Acceptance(unittest.TestCase):
    def test_all_subsets_and_first_witnesses(self):
        points = [(None,), (13,), (-7,), (0,)]
        for contract in product("01",repeat=len(points)):
            for rows in product([0,1],repeat=len(points)):
                mask = sum(v*(2**i) for i,v in enumerate(rows))
                extra = [list(p) for p,x,y in zip(points,rows,contract) if x and y=="0"]
                missing = [list(p) for p,x,y in zip(points,rows,contract) if not x and y=="1"]
                self.assertEqual(acceptance.compare(points,mask,"".join(contract)),
                                 dict(matches=not extra and not missing, extraCount=len(extra),
                                      missingCount=len(missing), extraWitness=extra[0] if extra else None,
                                      missingWitness=missing[0] if missing else None))
        for invalid in (None,False,3,"10","001x","0001 ","０１１０","0"*257):
            with self.assertRaises(ValueError):
                acceptance.compare(points,0,invalid)

    def test_contract_shape_and_domain(self):
        code = "def choose(x:int) -> bool:\n    return x >= 1"
        view = Inspector({"p.py":code})
        def assess(fact="predicate_table",**fields):
            return view.assess("p.py",0,len(code),fact=fact,
                               contract=dict(intervals=[[-1,2]],**fields))
        bare = assess()
        self.assertNotIn("acceptance",bare["facts"]["predicate_table"])
        for invalid in (False,None,1,"001?","1"*257):
            with self.assertRaises(ValueError):
                assess(accepted=invalid)
        with self.assertRaises(ValueError):
            assess("int_summaries",accepted="0011")
        bad = assess(accepted="111")["facts"]["predicate_table"]
        self.assertFalse(bad["complete"])
        self.assertNotIn("acceptance",bad)
        request = assess(accepted="1010")
        fact = request["facts"]["predicate_table"]
        self.assertEqual(fact["acceptance"],dict(matches=False,extraCount=1,missingCount=1,
                                                  extraWitness=[2],missingWitness=[-1]))
        summary = _fact_summary(request)["facts"]["predicate_table"]
        self.assertEqual(summary["acceptance"],dict(matches=False,extraCount=1,missingCount=1))
        self.assertNotIn("trueBits",summary)
        fact["acceptance"]["extraWitness"].clear()
        self.assertEqual(assess(accepted="1010")["facts"]["predicate_table"]["acceptance"]["extraWitness"],[2])
        self.assertTrue(assess(accepted="0011")["facts"]["predicate_table"]["acceptance"]["matches"])
        self.assertEqual(assess(),bare)

    def test_sql_unknown_never_passes(self):
        code = "SELECT * FROM palette WHERE x > 0;"
        view = Inspector({"p.sql":code})
        start = code.index("x")
        def asker(bits):
            contract = dict(columns=[dict(start=start,end=start+1,values=[4,None,0])],accepted=bits)
            return view.assess("p.sql",start,len(code)-1,fact="sql_predicate",contract=contract)
        reply = asker("010")
        item = reply["facts"]["sql_predicate"]
        self.assertEqual((item["trueBits"],item["unknownBits"],item["falseBits"]),("100","010","001"))
        self.assertEqual(item["acceptance"],dict(matches=False,extraCount=1,missingCount=1,
                                                extraWitness=[4],missingWitness=[None]))
        self.assertEqual(item["passed"],1)
        self.assertTrue(asker("100")["facts"]["sql_predicate"]["acceptance"]["matches"])
        self.assertFalse(asker("10")["facts"]["sql_predicate"]["complete"])
        self.assertNotIn("missingWitness",_fact_summary(reply)["facts"]["sql_predicate"]["acceptance"])

    def test_javascript_number_assumption(self):
        q = next(q for q in study.freeze()[0] if q["file"].endswith(".js") and q["fact"]=="byte_order")
        spec = deepcopy(q["contract"])
        view = Inspector({q["file"]:q["source"]})
        def read():
            return view.assess(q["file"],**q["site"]["byteOffset"],fact="byte_order",
                               contract=spec)["facts"]["byte_order"]
        declared = read()
        self.assertTrue(declared["complete"])
        spec.pop("numberInputs")
        self.assertFalse(read()["complete"])
        for bad in (False,None,1,[]):
            spec["numberInputs"] = bad
            with self.assertRaises(ValueError):
                read()
        spec["numberInputs"] = True
        self.assertEqual(read(),declared)
        for form in ("iris=0, moss","iris, ...moss","{iris}, moss","iris, iris"):
            code = q["source"].replace("iris, moss",form)
            expr = q["source"].split("return ")[1].split(";")[0]
            start = code.encode().index(expr.encode())
            marks = [{"start":code.encode().index(k),"end":code.encode().index(k)+len(k)}
                     for k in [b"iris",b"moss"]]
            result = Inspector({"a.js":code}).assess("a.js",start,start+len(expr),fact="byte_order",
                          contract=dict(spec,channels=marks))
            self.assertFalse(result["facts"]["byte_order"]["complete"],form)

    def test_frozen_transfer(self):
        q,y = study.freeze()
        self.assertEqual(study.manifest()["questions"],"d262a18e389e482c67282eb145470559e46c46d43ed8c1f9b016383ec5f22f34")
        self.assertEqual(study.manifest()["labels"],"38007147d6fb97c053c59c12756fa367fb451094e7a5308da02abc38097866bc")
        self.assertEqual(sum(row["changed"] for row in y),130)
        # Alter one witness independently of the truth strings.
        first = q[0]
        reply = study.observe([first])[first["id"]]
        self.assertEqual(study.grade(first,y[0],reply),("conditional",True))
        reply["facts"][first["fact"]]["acceptance"]["extraWitness"] = None
        self.assertEqual(study.grade(first,y[0],reply),("wrong-proof",None))
