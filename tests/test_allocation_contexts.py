"""Closed receiver evidence and caller-side evaluation order without execution."""
import unittest

from jstring import Inspector
from jstring.inspection import STANDARD
from jstring.review import _Site

FILE = "p/Gauge.java"
GAUGE = "package p; public class Gauge { public int read(int n){return n+2;} }"


def snapshot(body, *, methods="", extends="", imports="", more=None, target=GAUGE):
    data = {FILE: target, "p/Use.java": f"package p; {imports} class Use {extends} {{ {methods} int f(){{{body}}} }}",
            **(more or {})}
    start = target.index("n+2")
    return Inspector(data), (FILE, start, start+3)


def answer(body, **opts):
    v, site = snapshot(body, **opts)
    return v.at(*site, facts="allocation_contexts")["facts"]["allocation_contexts"]


class AllocationContextTests(unittest.TestCase):
    def test_exact_receiver_survives_other_overrides_in_the_snapshot(self):
        r = answer("return new Gauge().read(9);",
                   more={"p/Other.java": "package p; class Other extends Gauge { public int read(int n){return 0;} }"})
        self.assertTrue(r["complete"], r)
        self.assertEqual([x["value"] for x in r["contexts"]], [11])
        self.assertIn("allocation", [p["role"] for p in r["evidence"]])
        self.assertNotIn("assumptions", r)

    def test_alias_chain_to_a_fresh_allocation(self):
        r = answer("Gauge p = new Gauge(); Gauge q = p; return q.read(6);")
        self.assertTrue(r["complete"], r)
        self.assertEqual([x["role"] for x in r["evidence"]].count("receiver alias"), 2)
        self.assertEqual(r["contexts"][0]["value"], 8)

    def test_single_factory_return_and_role_positions(self):
        r = answer("return make().read(4);", methods="static Gauge make(){ return new Gauge(); }")
        self.assertTrue(r["complete"], r)
        self.assertEqual(r["contexts"][0]["value"], 6)
        self.assertEqual({(x["role"], x["file"]) for x in r["evidence"]
                          if x["role"] in {"factory call","allocation","exact receiver type"}},
                         {("factory call","p/Use.java"), ("allocation","p/Use.java"), ("exact receiver type",FILE)})

    def test_incomplete_origin_never_confirms_an_instance(self):
        for body in ("Gauge q=null; return q.read(4);",
                     "Gauge p = new Gauge(); p=null; return p.read(1);",
                     "return make().read(5);", "return getValue().read(2);"):
            r = answer(body, methods="static Gauge make(){return null;}")
            self.assertFalse(r["complete"], body)
            self.assertTrue(r["reasons"])
            self.assertFalse(any(x.get("complete") for x in r.get("contexts", [])))

    def test_constructor_and_class_initializers_are_outside_the_model(self):
        for extra in ("Gauge(){}", "int mark = 2;", "static { int c=1; }"):
            target = GAUGE.replace("public int", extra+" public int")
            self.assertFalse(answer("return new Gauge().read(1);", target=target)["complete"])

    def test_exception_in_prior_operand_prevents_reachability_claim(self):
        r = answer("return 1/0 + new Gauge().read(4);")
        self.assertFalse(r["complete"], r)
        self.assertTrue(all(not x["complete"] and x["mayReach"] is None for x in r["contexts"]))
        self.assertFalse(answer("return other() + new Gauge().read(4);")["complete"])

    def test_unknown_candidate_does_not_erase_known_subset(self):
        r = answer("return new Gauge().read(1);", methods="int g(Gauge p){return p.read(2);}")
        self.assertFalse(r["complete"], r)
        self.assertEqual([x.get("value") for x in r["contexts"] if x["complete"]], [3])

    def test_wildcard_requires_an_explicit_assumption_and_unique_ancestry(self):
        args = dict(extends="extends Frame", imports="import q.*;",
                    more={"q/Frame.java": "package q; public class Frame {}"})
        v, site = snapshot("return new Gauge().read(3);", **args)
        self.assertFalse(v.at(*site, facts="allocation_contexts")["facts"]["allocation_contexts"]["complete"])
        def closed(view):
            return view.assess(*site, fact="allocation_contexts",
                               contract={"closedParentImports": True})["facts"]["allocation_contexts"]
        r = closed(v)
        self.assertTrue(r["complete"], r)
        self.assertTrue(r["assumptions"])
        self.assertIn("caller superclass", [e["role"] for e in r["evidence"]])
        self.assertFalse(v.at(*site, facts="allocation_contexts")["facts"]["allocation_contexts"]["complete"])
        args["more"]["r/Frame.java"] = "package r; public class Frame {}"
        args["imports"] += " import r.*;"
        self.assertFalse(closed(snapshot("return new Gauge().read(3);", **args)[0])["complete"])
        for invalid in ({}, {"closedParentImports": False}, {"closedParentImports": 1},
                        {"closedParentImports": True, "extra": 1}):
            with self.assertRaises(ValueError):
                v.assess(*site, fact="allocation_contexts", contract=invalid)

    def test_changed_superclass_invalidates_receiver_proof(self):
        args = dict(extends="extends Frame", imports="import q.Frame;",
                    more={"q/Frame.java": "package q; public class Frame {}"})
        v, site = snapshot("return new Gauge().read(3);", **args)
        def get(view):
            return view.at(*site, facts="allocation_contexts")["facts"]["allocation_contexts"]
        self.assertTrue(get(v)["complete"])
        data = {FILE: GAUGE,
                "p/Use.java": "package p; import q.Frame; class Use extends Frame { int f(){return new Gauge().read(3);} }",
                "q/Frame.java": "package q; public class Frame { public static class Gauge {} }"}
        self.assertEqual(get(v.updated(data)), get(Inspector(data)))
        self.assertFalse(get(v.updated(data))["complete"])

    def test_review_default_redacts_call_value_and_is_independent_of_public_mutation(self):
        v, (f,a,b) = snapshot("return new Gauge().read(3);")
        def facts():
            return v.at(f,a,b,facts="allocation_contexts")["facts"]
        r = facts()
        entry = _Site(f, None, "expr", (a,b), (a,b), facts=r)
        self.assertNotIn("value", entry.render(False)["facts"]["allocation_contexts"]["contexts"][0])
        r["allocation_contexts"]["contexts"][0]["value"] = "mutated"
        self.assertEqual(facts()["allocation_contexts"]["contexts"][0]["value"], 5)
        self.assertNotIn("allocation_contexts", STANDARD)
