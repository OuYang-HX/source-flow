"""Public opt-in partition state. No Java sample is compiled or executed."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.dataflow import _Budget
from jstring.inspection import select_facts
from jstring.review_context import _fact_summary
from tests.test_route_queries import observe, span


FILE = "Canvas.java"
BOTH = "partition_state,partition_constraints"


def query(source, pattern, *, facts=BOTH, files=None, view=None):
    inspector = view or Inspector({FILE: source, **(files or {})})
    return inspector.at(FILE, **span(source, pattern), facts=facts)["facts"]


def method(body, result, params="boolean dark", declarations=""):
    return ("// 画布\nclass Canvas {" + declarations +
            " static int layers(" + params + "){" + body + " return " + result + ";}}")


class PartitionTests(unittest.TestCase):
    def exact(self, expected, *args, **kwargs):
        result = query(*args, **kwargs)
        state, constraint = result["partition_state"], result["partition_constraints"]
        self.assertTrue(state["complete"], state)
        self.assertEqual(state["value"], expected)
        bounds = expected if type(expected) is list else [expected]
        self.assertEqual(constraint["interval"], dict(lower=min(bounds), upper=max(bounds)))
        return result

    def test_input_correlation_reuses_the_same_declaration(self):
        source = method("int x=0; if(dark)x=2; else x=5; if(!dark)x-=3;", "x")
        view = Inspector({FILE: source})
        original = query(source, "x", facts="integer_state", view=view)
        self.assertIsNone(view._partition_flow)
        out = self.exact(2, source, "x", view=view)
        self.assertIn("input", {r["role"] for r in out["partition_state"]["evidence"]})
        self.assertEqual(out["partition_state"]["partitionCount"], 2)
        self.assertFalse(out["partition_constraints"]["partitionFallback"])
        self.assertEqual(original, query(source, "x", facts="integer_state", view=view))
        self.assertFalse(set(BOTH.split(",")) & set(select_facts("all")))
        self.assertTrue(set(BOTH.split(",")) <= set(select_facts("full")))
        self.assertGreater(len(original["integer_state"]["value"]), 1)

    def test_input_value_may_be_overwritten_and_shadowed(self):
        source = method("int a=dark?10:20; dark=!dark; if(dark)a+=7; else a+=3;", "a")
        self.exact([13, 27], source, "a")
        source = method("int k; if(dark){int x=2;k=x;}else{int x=7;k=x;}", "dark ? k : k-5")
        self.exact(2, source, "dark ? k : k-5")

    def test_unreached_partition_and_unknown_operand(self):
        source = method("int x=dark?4:9; if(dark)return -3;", "x")
        self.exact(9, source, "x")
        self.exact([-3, 9], source, source[source.index("static"):-1])
        self.assertFalse(query(method("", "dark ? 2 : amount", "boolean dark, int amount"),
                               "dark ? 2 : amount")["partition_state"]["complete"])
        source = method("int a=1; if(dark)return 3; if(!dark)return 4;", "a")
        self.assertFalse(query(source, "a")["partition_state"]["complete"])

    def test_argument_order_width_and_dispatch(self):
        decl = ("static int shade(byte a,byte b){return a-b;}"
                "static int shade(int a,int b){return 1000;}")
        source = method("byte n=127; int w=shade(n++,n);", "w+n", "", decl)
        self.exact(127, source, "w+n")
        self.exact(127, source, "n++")
        self.exact(255, source, "shade(n++,n)")
        source = method("int n=3; int a=shade((n+=4),n++);", "a+n", "", decl)
        self.exact(1008, source, "a+n")
        source = method("int n=1; shade(n=9,n++);", "n", "", decl)
        self.exact(10, source, "n")

    def test_nested_direct_calls_and_order_of_compound_updates(self):
        decl = "static int mix(int a,int b){return a*10+b;}"
        source = method("int c=dark?2:5; int m=mix(mix(c++,++c),c);", "m+c", declarations=decl)
        self.exact([248, 584], source, "m+c")
        source = method("int c=2; c+=mix(c++,++c);", "c", "", decl)
        self.exact(26, source, "c")

    def test_contract_does_not_override_unknown_receiver_or_ambiguous_overload(self):
        source = method("int k=6;", "brush().tone(k++)", "")
        self.assertFalse(query(source, "brush().tone(k++)")["partition_state"]["complete"])
        decl = ("static int t(int a,long b){return 1;}"
                "static int t(long a,int b){return 2;}")
        source = method("int n=2;", "t(n++,n)", "", decl)
        self.assertFalse(query(source, "t(n++,n)")["partition_state"]["complete"])
        source = method("int n=2;", "drawer.draw(n++)", "Canvas drawer")
        self.assertTrue(query(source, "drawer.draw(n++)")["partition_state"]["unresolvedCall"])
        data = query(source, source[source.index("static"):-1])["partition_constraints"]
        self.assertTrue(data["unresolvedCall"])
        self.assertEqual(data["interval"], dict(lower=-(1 << 31), upper=(1 << 31)-1))

    def test_order_independence_even_with_shared_work_caps(self):
        body = ("int x=dark?5:8; int z=0; if(dark)z=x-1;else z=x+2; "
                "int y=dark?x-3:x-6;")
        source = method(body, "y+z")
        def batch(names):
            view = Inspector({FILE: source})
            return {n: query(source, n, view=view) for n in names}
        names = ["x-1", "y+z", "x+2", "x-6"]
        self.assertEqual(batch(names), batch(names[::-1]))
        setup = _Budget.__init__
        def reduced(obj):
            setup(obj)
            obj.remaining = 42
        with patch.object(_Budget, "__init__", reduced):
            self.assertEqual(batch(names), batch(names[::-1]))
            self.assertTrue(batch(["y+z"])["y+z"]["partition_state"]["partitionFallback"])

    def test_full_domain_opaque_or_unbounded_is_not_a_finite_value(self):
        source = method("", "amount", "int amount")
        data = query(source, "amount")
        self.assertFalse(data["partition_state"]["complete"])
        self.assertEqual(data["partition_constraints"]["interval"], dict(lower=-(1 << 31), upper=(1 << 31)-1))
        source = method("", "dark ? 0L : 9007199254740993L").replace("int layers", "long layers")
        self.assertFalse(query(source, "dark ? 0L : 9007199254740993L")["partition_state"]["complete"])

    def test_snapshot_copy_non_java_and_hidden_review(self):
        source = method("int n=dark?6:1;", "n+1")
        view = Inspector({FILE: source})
        first = self.exact([2, 7], source, "n+1", view=view)
        saved = deepcopy(first)
        first["partition_state"]["value"].clear()
        first["partition_constraints"]["interval"]["upper"] = 55
        self.assertEqual(query(source, "n+1", view=view), saved)
        result = observe({FILE: source}, FILE, "n+1", BOTH)
        self.assertNotIn("value", result["after"]["facts"]["partition_state"])
        self.assertNotIn("interval", result["after"]["facts"]["partition_constraints"])
        self.assertNotIn("value", _fact_summary(dict(result["after"], facts=saved))["facts"]["partition_state"])
        self.assertFalse(Inspector({"a.py": "x=4"}).at("a.py", 2, 3, facts=BOTH)
                         ["facts"]["partition_state"]["complete"])
