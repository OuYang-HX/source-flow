"""Small context projections may share work, never final assertions or budgets."""
import unittest

from jstring import Inspector
from jstring.allocation_contexts import AllocationContexts
from jstring.structure import enclosing
from tests.test_allocation_contexts import FILE, GAUGE, snapshot


def select(view, site):
    return view.at(*site, facts="allocation_contexts")["facts"]["allocation_contexts"]


class AllocationReuse(unittest.TestCase):
    def test_same_statement_distinct_results_and_independent_mutation(self):
        v, key = snapshot("return new Gauge().read(5);")
        f,a,b = key
        v.at(*key,facts="all")
        self.assertIsNone(v._allocation_contexts)
        first = select(v,key)
        self.assertEqual(first["contexts"][0]["value"],7)
        cached = dict(v._allocation_contexts._views)
        self.assertTrue(cached)
        first["contexts"][0].clear()
        first["evidence"].clear()
        self.assertEqual(select(v,(f,a,a+1))["contexts"][0]["value"],5)
        self.assertEqual(select(v,(f,b-1,b))["contexts"][0]["value"],2)
        self.assertEqual(cached,v._allocation_contexts._views)
        for k in (key,(f,a,a+1),(f,b-1,b)):
            self.assertEqual(select(v,k),select(snapshot("return new Gauge().read(5);")[0],k))

    def test_each_argument_tuple_and_snapshot_have_distinct_views(self):
        v,key = snapshot("return new Gauge().read(5);", methods="int g(){return new Gauge().read(11);}")
        f,a,b = key
        r = select(v,(f,a,a+1))
        self.assertEqual(sorted(c["value"] for c in r["contexts"]),[5,11])
        self.assertEqual(sorted(c["value"] for c in select(v,key)["contexts"]),[7,13])
        self.assertEqual(len(v._allocation_contexts._views),2)
        changed = {FILE:GAUGE,"p/Use.java":"package p; class Use{int f(){return new Gauge().read(2);}}"}
        updated = v.updated(changed)
        self.assertIsNone(updated._allocation_contexts)
        self.assertEqual(select(updated,key),select(Inspector(changed),key))
        self.assertEqual(select(updated,key)["contexts"][0]["value"],4)

    def test_charged_on_hits_and_capped(self):
        v,key = snapshot("return new Gauge().read(3);")
        f,a,b = key
        select(v,key)
        node = v.evaluator.exact_node(f,a,a+1)
        unit = v._unit(enclosing(node),"java")
        for field in ("max_expansions","max_steps"):
            for limit in (0,1,12,64):
                opt = {field:limit}
                owner = AllocationContexts(v.evaluator,v._unit,**opt)
                cold = AllocationContexts(v.evaluator,v._unit,**opt)
                # This observer has a cached kernel from the same snapshot.
                owner._views.update(v._allocation_contexts._views)
                self.assertEqual(owner.describe(f,node,unit),cold.describe(f,node,unit))
        # Use one class with distinct entry points to exercise the cap.
        source = "class Pad { "+" ".join(
            f"static int row{k}(int x){{return x+{k};}} static int input{k}(){{return row{k}(2);}}"
            for k in range(38))+"}"
        view = Inspector({"Pad.java":source})
        for k in range(38):
            i = source.index(f"x+{k};")
            q = select(view,("Pad.java",i,i+len(f"x+{k}")))
            self.assertTrue(q["complete"],q)
            self.assertEqual(q["contexts"][0]["value"],k+2)
            self.assertLessEqual(len(view._allocation_contexts._views),32)
        self.assertEqual(len(view._allocation_contexts._views),32)
        dynamic = source.replace("static ","")
        at = dynamic.index("x+0;")
        rejected = select(Inspector({"Pad.java":dynamic}), ("Pad.java",at,at+3))
        self.assertFalse(rejected["complete"])
        self.assertIn("unresolved direct caller candidate",rejected["reasons"])
