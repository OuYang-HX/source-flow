"""Observations at a point in an explicit, uncompiled snapshot."""
import json
import unittest

from jstring import Inspector
from jstring.contexts import Contexts
from jstring.review import review
from jstring.review_context import context_pages
from jstring.structure import enclosing
from tests.test_state_review import record


def by_text(source, ext="py"):
    a, body, b = source.split("§")
    path = "P." + ext
    view = Inspector({path: a + body + b})
    start = len(a.encode())
    key = path, start, start + len(body.encode())
    return view, key


def inspect(source, ext="py"):
    view, key = by_text(source, ext)
    return view.at(*key, facts="contexts")["facts"]["contexts"]


class ContextTests(unittest.TestCase):
    def test_uses_the_whole_actual_tuple_from_a_single_call(self):
        r = inspect("def pick(a,b): return §a-b§\ndef first(): return pick(2,5)\n"
                    "def second(): return pick(19,22)\n")
        self.assertTrue(r["complete"], r)
        self.assertEqual(r["scope"], "snapshot-direct")
        self.assertEqual([q["value"] for q in r["contexts"]], [-3, -3])
        self.assertEqual(len({q["calls"][0]["line"] for q in r["contexts"]}), 2)
        self.assertEqual(sum(x["role"] == "argument" for x in r["evidence"]), 4)

    def test_guarded_two_hop_permutation(self):
        r = inspect("def pick(a,b):\n    if a<0:return 0\n    return §a-b§\n"
                    "def move(x,y):return pick(y,x)\ndef red():return move(8,-3)\n"
                    "def blue():return move(5,20)")
        self.assertTrue(r["complete"], r)
        first, second = r["contexts"]
        self.assertIs(first["mayReach"], False)
        self.assertNotIn("value", first)
        self.assertEqual(second["value"], 15)
        self.assertEqual([s["line"] for s in second["calls"]], [4, 6])

    def test_short_circuit_and_conditional_arm(self):
        r = inspect("def pick(a):return §a+1§\n"
                    "def a(): return False and pick(3)\n"
                    "def b(): return 9 if True else pick(2)\n"
                    "def c(): return False or pick(7)")
        self.assertTrue(r["complete"], r)
        self.assertEqual([(c["mayReach"], c.get("value")) for c in r["contexts"]],
                         [(False, None), (False, None), (True, 8)])
        self.assertEqual(sum(e["role"] == "skipped operand" for e in r["evidence"]), 2)

    def test_plain_integer_leaves(self):
        for ext, src, value in [
            ("java", "class P {static int sum(int q, int w){return §w+q§;}"
                     " static int top(){return sum(3,7);}}", 10),
            ("ts", "function pick(a:number,b:number){return §a-b§;}function again(){return pick(2,9);}", -7),
            ("rs", "fn pick(a: i32, b: i32)->i32 { §a-b§ } fn x()->i32 {pick(4,5)}", -1),
            ("go", "package p\nfunc pick(a,b int)int{return §a-b§}\nfunc again()int{return pick(2,9)}", -7),
            ("c", "int pick(int a,int b){return §a-b§;}int again(void){return pick(2,9);}", -7),
        ]:
            with self.subTest(extension=ext):
                result = inspect(src, ext)
                self.assertTrue(result["complete"], result)
                self.assertEqual([c["value"] for c in result["contexts"]], [value])

    def test_unknown_outer_inputs_do_not_discard_known_callers(self):
        r = inspect("def pick(a):return §a+2§\ndef known():return pick(4)\n"
                    "def open_input(n):return pick(n)")
        self.assertFalse(r["complete"])
        self.assertIn("open caller parameters", r["reasons"])
        self.assertEqual([c.get("value") for c in r["contexts"]], [6, None])
        self.assertIsNone(r["contexts"][1]["mayReach"])

    def test_open_recursion_and_absent_bodies(self):
        for suffix in ("", "\ndef fill():return pick(unknown)", "\ndef fill():return pick('blue')"):
            result = inspect("def pick(a):return §a+2§" + suffix)
            self.assertFalse(result["complete"], result)
            self.assertTrue(result["reasons"])
            self.assertFalse(any("value" in c for c in result["contexts"]))
        recursive = inspect("def choose(a):\n    if a>0: return choose(a-1)\n    return §a+1§\n"
                            "def run():return choose(4)")
        self.assertFalse(recursive["complete"], recursive)
        self.assertIn("recursive caller chain", recursive["reasons"])

    def test_limits_are_independent_of_cached_answer(self):
        view, key = by_text("def pick(a):return §a+1§\ndef one():return pick(2)\ndef two():return pick(4)")
        original = view.at(*key, facts="contexts")
        obj = view._contexts
        node = view.evaluator.exact_node(*key)
        unit = view._unit(enclosing(node), "python")
        for field in ("max_paths", "max_depth", "max_steps", "max_expansions"):
            with self.subTest(field=field):
                limited = Contexts(obj.flow, obj.callers, **{field: 0}).describe(key[0], node, unit)
                self.assertFalse(limited["complete"], limited)
                self.assertTrue(any("limit" in reason for reason in limited["reasons"]))
                self.assertFalse(any("value" in r for r in limited["contexts"]))
                for invalid in (-1, True, 10**9):
                    with self.assertRaises(ValueError):
                        Contexts(obj.flow, obj.callers, **{field: invalid})
        self.assertEqual(original, view.at(*key, facts="contexts"))

    def test_bound_to_one_snapshot_and_detached_results(self):
        initial = {"grid.py": b"def width(n):\n    return n+2\n",
                   "page.py": b"from grid import width\ndef show():return width(1)"}
        view = Inspector(initial)
        pos = initial["grid.py"].index(b"n+2")
        key = "grid.py", pos, pos + 3
        view.at(*key, facts="all")
        self.assertIsNone(view._contexts)
        result = view.at(*key, facts="contexts")["facts"]["contexts"]
        result["contexts"][0]["calls"].clear()
        result["contexts"].clear()
        current = view.updated({**initial, "page.py": initial["page.py"].replace(b"(1)", b"(8)")})
        self.assertIsNone(current._contexts)
        for v, expected in [(current, 10), (view, 3)]:
            row, = v.at(*key, facts="contexts")["facts"]["contexts"]["contexts"]
            self.assertEqual(row["value"], expected)
            self.assertEqual(row["calls"][0]["file"], "page.py")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            Contexts(current._dataflow, view._callers)

    def test_review_compares_callers_and_redacts_nested_values(self):
        initial = {"grid.py": b"def width(n):\n    return n+2\n",
                   "page.py": b"from grid import width\ndef show():return width(912361)"}
        for new, changed in [(b"\n" + initial["page.py"], False),
                             (initial["page.py"].replace(b"912361", b"812361"), True)]:
            for show in (False, True):
                result = review(initial, {**initial, "page.py": new},
                                [record(initial["grid.py"], b"n+2", "grid.py")],
                                captures="WIDTH", facts="contexts", include_values=show)
                item, = result["items"]
                self.assertEqual(item["needsReview"], changed, item)
                self.assertEqual("912363" in json.dumps(item), show)
                page = next(context_pages(result))
                self.assertNotIn(b"912363", page)
                self.assertNotIn(b"812363", page)
                if changed:
                    summary = json.loads(page)["items"][0]["after"]["facts"]["contexts"]
                    self.assertEqual((summary["contexts"], summary["unresolved"], summary["depth"]), (1, 0, 1))
