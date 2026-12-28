"""The query boundary is a point, not an instruction to walk every helper."""
import gc
import platform
import unittest
import weakref
from unittest.mock import patch

from jstring import Inspector
from jstring.state_expressions import Interpreter


def ranges(source, *tokens):
    out = []
    for token in tokens:
        pos = source.index(token)
        out.append((pos, pos + len(token)))
    return out


class DemandTests(unittest.TestCase):
    def test_a_later_region_does_not_consume_the_point_budget(self):
        src = "def draw():\n    width=3\n    first=width+4\n" + "    paint()\n"*80 + "    return first+2"
        early, late = ranges(src, "width+4", "first+2")
        view = Inspector({"view.py": src})
        with patch("jstring.typed_calls.TypedCalls.resolve", side_effect=AssertionError):
            result = view.at("view.py", *early, facts="state")["facts"]["state"]
        self.assertEqual(result["value"], 7)
        skipped = view.at("view.py", *late, facts="state")["facts"]["state"]
        self.assertFalse(skipped["complete"])
        self.assertIn("data-flow call limit exceeded", skipped["reasons"])
        self.assertEqual(view.at("view.py", *early, facts="state")["facts"]["state"], result)
        reverse = Inspector({"view.py": src}).at_many("view.py", [late, early], facts="state")
        self.assertEqual([item["facts"]["state"] for item in reverse], [skipped, result])

    def test_only_predecessors_run_and_extensions_reuse_the_prefix(self):
        text = """def draw(flag):
    start=3
    if flag:
        width=start+1
    else:
        width=start+2
    return width*2
"""
        view = Inspector({"view.py": text})
        seen = []
        transfer = Interpreter.transfer

        def observe(interpreter, instruction):
            seen.append(instruction.region.start_point.row + 1)
            return transfer(interpreter, instruction)

        with patch.object(Interpreter, "transfer", observe):
            left, right, exit_ = ranges(text, "start+1", "start+2", "width*2")
            self.assertEqual(view.at("view.py", *left, facts="state")["facts"]["state"]["value"], 4)
            self.assertEqual(seen, [2, 3, 4])
            self.assertEqual(view.at("view.py", *right, facts="state")["facts"]["state"]["value"], 5)
            self.assertEqual(seen, [2, 3, 4, 6])
            final = view.at("view.py", *exit_, facts="state,constraints")
            self.assertEqual(seen, [2, 3, 4, 6, 7])
            self.assertEqual(final["facts"]["state"]["value"], [8, 10])
            whole = view.at_position("view.py", 1, 6, unit=True, facts="state")
            self.assertEqual(whole["facts"]["state"]["value"], [8, 10])
            self.assertEqual(seen, [2, 3, 4, 6, 7])
        self.assertEqual(final, Inspector({"view.py": text}).at("view.py", *exit_, facts="state,constraints"))

    def test_demand_order_preserves_the_path_and_loop_fixpoint(self):
        text = """class V {
    int f(int n, boolean small) {
        int start=3;
        if (small) {start=1;} else {start=2;}
        int k=start+4;
        while(k<10) { k+=1; }
        int last=k;
        return last+1;
    }
}"""
        names = "state,constraints"
        tokens = ["start+4", "k<10", "last+1", "n", "small"]
        selections = ranges(text, *tokens)
        param = text.index("n, boolean")
        selections[3] = param, param+1
        cold = [Inspector({"View.java": text}).at("View.java", *r, facts=names) for r in selections]
        for order in ([2, 1, 0, 4, 3], [0, 4, 1, 3, 2], [3, 2, 1, 0, 4]):
            answers = Inspector({"View.java": text}).at_many("View.java", [selections[i] for i in order],
                                                             facts=names)
            self.assertEqual(answers, [cold[i] for i in order])

    def test_failed_callee_in_an_unrelated_branch_is_not_evaluated(self):
        text = "def draw(flag):\n    if flag:\n        paint()\n        return 3\n    return 5+4"
        with patch("jstring.typed_calls.TypedCalls.resolve", side_effect=AssertionError):
            item = Inspector({"view.py": text}).at("view.py", *ranges(text, "5+4")[0], facts="state")
        self.assertEqual(item["facts"]["state"]["value"], 9)

    @unittest.skipUnless(platform.python_implementation() == "CPython", "reference-counting regression")
    def test_discarded_snapshots_do_not_wait_for_cyclic_gc(self):
        src = "class V { static int step(int n){return n+1;} int draw(){int n=2;return step(n);} }"
        before = gc.isenabled()
        gc.disable()
        try:
            for facts in ("value", "aliases", "ir", "state", "types", "all"):
                with self.subTest(facts=facts):
                    view = Inspector({"View.java": src})
                    view.at("View.java", *ranges(src, "step(n)")[0], facts=facts)
                    snapshot = weakref.ref(view.evaluator)
                    units = [weakref.ref(u) for u in view._unit.units.values()]
                    del view
                    self.assertIsNone(snapshot())
                    self.assertTrue(all(ref() is None for ref in units))
        finally:
            if before:
                gc.enable()

    def test_result_budget_and_snapshot_scoping(self):
        source = "".join(f"def show{i}():\n    width={i}\n    return width+1\n" for i in range(540))
        inspector = Inspector({"view.py": source})
        requested = []
        pos = 0
        for _ in range(540):
            pos = source.index("width+1", pos)
            requested.append((pos, pos+7))
            pos += 7
        both = "state,constraints"
        results = inspector.at_many("view.py", requested, facts=both)
        owner = inspector._dataflow
        self.assertLessEqual(len(owner.reports), 1024)
        self.assertLessEqual(owner.report_weight, 8192)
        self.assertLessEqual(owner.unit_weight, 32768)
        self.assertLessEqual(len(owner.cache), 128)
        with patch.object(Interpreter, "transfer", side_effect=AssertionError):
            again = inspector.at("view.py", *requested[200], facts=both)
        self.assertEqual(again, results[200])
        self.assertEqual(inspector.at("view.py", *requested[0], facts=both), results[0])
        results[-1]["facts"]["state"]["evidence"].clear()
        self.assertTrue(inspector.at("view.py", *requested[-1], facts=both)["facts"]["state"]["evidence"])
