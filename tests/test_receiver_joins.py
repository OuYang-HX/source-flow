"""Offline cross-checks on finite receiver witnesses and invented responses."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import receiver_joins as panel


def invented(q):
    fact = dict(complete=False, reasons=["unresolved"], evidence=[])
    if q["policy"] == "finite":
        fact.update(complete=True, reasons=[], storageType="int", values=q["values"][:],
                    interval=dict(lower=min(q["values"]),upper=max(q["values"])))
        evidence = fact["evidence"]
        evidence.extend([dict(role="call", **q["selection"]),dict(role="receiver", **q["receiver"])])
        for target in q["targets"]:
            evidence.append(dict(role="callee", **target["method"]))
            evidence.append(dict(role="return", **target["result"]))
    return deepcopy(dict(**q["selection"], facts=dict(inferred_constraints=fact)))


class ReceiverJoinChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = panel.panel()
        cls.queries = [q for r in cls.rows for q in r["queries"]]

    def test_registration(self):
        self.assertEqual((len(self.rows),len({q["id"] for q in self.queries})),(59,82))
        self.assertEqual(Counter(panel.category(q) for q in self.queries),
                         {"open":7,"incomplete":3,"one-target":19,"two-targets-one-value":8,
                          "two-targets-two-values":29,"more-targets":16})
        self.assertEqual(Counter(len(q["values"]) for q in self.queries), {0:10,1:27,2:41,3:4})

    def test_read_positions_and_return_values(self):
        for row in self.rows:
            def text(where):
                buf = row["files"][where["file"]].encode()
                first, last = where["byteOffset"]["start"], where["byteOffset"]["end"]
                self.assertTrue(0 <= first < last <= len(buf))
                self.assertEqual(buf[:first].count(b"\n")+1,where["line"])
                return buf[first:last].decode()
            for q in row["queries"]:
                selected = text(q["selection"])
                self.assertTrue(selected.startswith(text(q["receiver"])+"."))
                decl = text(q["declaration"])
                name = "mark" if ".mark(" in selected else "tint"
                self.assertIn("int "+name+"(",decl)
                for t in q["targets"]:
                    method, ret = text(t["method"]),text(t["result"])
                    self.assertEqual(decl.split("(")[-1].split(")")[0],method.split("(")[-1].split(")")[0])
                    self.assertIn("return "+ret+";",method)
                    self.assertEqual(int(ret),t["value"])
                    self.assertEqual(t["method"]["file"],t["result"]["file"])
                    self.assertLess(t["method"]["byteOffset"]["start"],t["result"]["byteOffset"]["start"])
                    self.assertLess(t["result"]["byteOffset"]["end"],t["method"]["byteOffset"]["end"])

    def test_independent_dispatch_table(self):
        # Normalised owner names and literal values keyed by the receiver,
        # deliberately independent of the generator's method lookup table.
        signed = {"A":("Amber",12),"B":("Indigo",36),"C":("Cream",12),
                  "P":("Shade",3),"F":("Shade",3),"D":("Shade",3)}
        wide = {"A":("Amber",17),"B":("Shade",71),"C":("Cream",27),
                "P":("Shade",71),"F":("Shade",71),"D":("Shade",71)}
        for row in self.rows:
            self.assertEqual({(w["a"],w["b"]) for w in row["witnesses"]},
                             {(False,False),(False,True),(True,False),(True,True)})
            for i,q in enumerate(row["queries"]):
                loc = q["selection"]
                span = loc["byteOffset"]
                expr = row["files"][loc["file"]].encode()[span["start"]:span["end"]].decode()
                inputs = {w["receivers"][i] for w in row["witnesses"]} - {"-"}
                if ".mark(" in expr:
                    methods = {("Shade",90)}
                elif "X" in inputs or "?" in inputs:
                    self.assertEqual(q["policy"],"open" if "X" in inputs else "incomplete")
                    continue
                else:
                    table = wide if "L" in expr else signed
                    methods = {table[c] for c in inputs - {"N"}}
                self.assertEqual(q["policy"],"finite")
                expected = {("swatches/"+name+".java",value) for name,value in methods}
                self.assertEqual({(t["method"]["file"],t["value"]) for t in q["targets"]},expected)

    def test_ideal_and_missing(self):
        report = panel.score(self.rows,{q["id"]:invented(q) for q in self.queries})
        self.assertEqual(report["totals"]["withRuntimePositions"],72)
        self.assertEqual(report["totals"]["unresolved"],10)
        self.assertEqual(panel.score(self.rows,{})["totals"]["error"],82)

    def test_extra_and_missing_values(self):
        q = next(item for item in self.queries if panel.category(item)=="two-targets-two-values")
        reply = invented(q)
        fact = reply["facts"]["inferred_constraints"]
        del fact["values"]
        self.assertEqual(panel.metric.grade(q,reply)["status"],"wider")
        fact["values"] = q["values"][:1]
        self.assertEqual(panel.metric.grade(q,reply)["status"],"excluded")
        fact["interval"] = {"lower":None,"upper":None}
        del fact["values"]
        self.assertEqual(panel.metric.grade(q,reply)["status"],"type-only")

    def test_different_methods_one_value(self):
        q = next(item for item in self.queries if panel.category(item)=="two-targets-one-value")
        reply = invented(q)
        del reply["facts"]["inferred_constraints"]["evidence"][-2:]
        grade = panel.metric.grade(q,reply)
        self.assertEqual(grade["status"],"exact")
        self.assertEqual(grade["evidence"]["method"],"partial")
        self.assertEqual(grade["evidence"]["result"],"partial")
        self.assertFalse(grade["withRuntimePositions"])

    def test_open_and_partial_controls(self):
        for kind, expected in (("open","excluded-open"),("incomplete","unsupported-assertion")):
            q = next(item for item in self.queries if item["policy"]==kind)
            reply = invented(q)
            fact = reply["facts"]["inferred_constraints"]
            fact.update(values=[1,2])
            self.assertEqual(panel.metric.grade(q,reply)["status"],"residual")
            fact.update(complete=True,reasons=[])
            self.assertEqual(panel.metric.grade(q,reply)["status"],expected)


if __name__ == "__main__":
    unittest.main()
