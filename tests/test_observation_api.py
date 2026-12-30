"""Public supplementary facts stay demand driven, snapshot local, bounded and redacted."""
from copy import deepcopy
import json
import unittest

from jstring import Inspector
from jstring.inspection import STANDARD
from jstring.review_context import _fact_summary


def ask(view, file, code, selection, key):
    offset = code.encode().index(selection.encode())
    return view.at(file,offset,offset+len(selection.encode()),facts=key)


class ObservationApi(unittest.TestCase):
    def test_outer_query_does_not_allocate_flow_or_reuse_old_counts(self):
        text = "SELECT a FROM canvas JOIN brush ON canvas.k = brush.k WHERE a IN (SELECT a FROM spare)"
        view = Inspector({"art.sql":text})
        def snapshot(v,t):
            report = ask(v,"art.sql",t,t,"query_outline")
            result = report["facts"]["query_outline"]
            self.assertTrue(result["complete"])
            small = _fact_summary(report)["facts"]["query_outline"]
            self.assertEqual(small["counts"],result["counts"])
            self.assertNotIn("canvas",json.dumps(small))
            self.assertIsNone(v._dataflow)
            self.assertIsNone(v._resolver)
            self.assertIsNone(v._special)
            return result["counts"]
        self.assertEqual(snapshot(view,text),{"relations":2,"joins":1,"nested":1})
        simple = "SELECT a FROM canvas"
        other = view.updated({"art.sql":simple})
        self.assertEqual(snapshot(other,simple),{"relations":1,"joins":0,"nested":0})
        self.assertEqual(snapshot(view,text)["joins"],1)

    def test_identity_history_is_separate_and_does_not_disclose_names(self):
        source = """class Brush {}
class Canvas {
    static Brush pick(boolean a, boolean b, boolean c, boolean d, boolean e, boolean f) {
        Brush secretInk = new Brush();
        Brush pale = new Brush();
        Brush out = secretInk;
        if (f) out = pale;
        return out;
    }
}"""
        view = Inspector({"Canvas.java":source})
        def read(key):
            return ask(view,"Canvas.java",source,"return out;",key)
        prior = read("object_paths")
        result = read("object_relations")
        original = deepcopy(result)
        fact = result["facts"]["object_relations"]
        self.assertTrue(fact["complete"])
        self.assertEqual((fact["fullCombinations"],fact["projectedCombinations"]),(64,2))
        small = _fact_summary(result)["facts"]["object_relations"]
        self.assertEqual((small["groups"],small["full"],small["projected"]),(2,64,2))
        self.assertNotIn("secretInk",json.dumps(small))
        self.assertNotIn("valuationSet",json.dumps(small))
        fact["groups"][0]["objects"].clear()
        self.assertEqual(original,read("object_relations"))
        self.assertEqual(prior,read("object_paths"))

    def test_branch_writes_are_opt_in_and_heavy_histories_do_not_stay_in_cache(self):
        method = ("static int count(boolean a, boolean b, boolean c, boolean d) { "
                  "int marker = 907; if (a && (++marker > 2)) marker++; "
                  "if (b) marker++; if (c) marker++; if (d) marker++; return marker; }")
        code = "class Canvas { "+method+" }"
        view = Inspector({"Canvas.java":code})
        def read(key):
            return ask(view,"Canvas.java",code,method,key)
        prior = read("inferred_constraints")
        result = read("guard_effects")
        fact = result["facts"]["guard_effects"]
        self.assertTrue(fact["complete"],fact["reasons"])
        self.assertEqual(fact["values"],list(range(907,913)))
        self.assertGreater(sum(len(r["events"]) for r in fact["rows"]),96)
        self.assertFalse(any(key[0]=="guard_effects" for key in view._special))
        small = _fact_summary(result)["facts"]["guard_effects"]
        self.assertEqual((small["normal"],small["abrupt"]),(16,0))
        self.assertTrue({"rows","events","interval","values","parameters"}.isdisjoint(small))
        self.assertNotIn("907",json.dumps(small))
        self.assertEqual(result,read("guard_effects"))
        self.assertEqual(prior,read("inferred_constraints"))

    def test_foreign_grammar_no_overclaim(self):
        features = {"query_outline","guard_effects","object_relations"}
        self.assertTrue(features.isdisjoint(STANDARD))
        text = "def draw():\n    return 4"
        view = Inspector({"p.py":text})
        facts = ask(view,"p.py",text,text,",".join(sorted(features)))["facts"]
        self.assertEqual(facts.keys(),features)
        self.assertTrue(all(not f["complete"] and f["reasons"] for f in facts.values()))
