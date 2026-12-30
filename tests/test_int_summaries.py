"""Source-only checks for static int measurements on classroom methods."""
from dataclasses import FrozenInstanceError, replace
import json
import unittest

from evaluation.quality import int_summaries as protocol
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.int_summaries import IntSummaryContract, describe
from jstring.typed_calls import TypedCalls


def _select(method, helpers="", extra=None, *, owner="Page"):
    file = "Page.java"
    start = "// 画布\nclass " + owner + " {\n    "
    source = start + method + "\n" + helpers + "\n}\n"
    view = Inspector({file: source, **(extra or {})})
    ev = view.evaluator
    node = ev.exact_node(file, len(start.encode()), len((start + method).encode()))
    if node is None:
        raise AssertionError("expected an exact Java declaration")
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, view._unit(node, "java")


def _query(method, intervals, helpers=""):
    args = _select(method, helpers)
    return describe(*args, contract=IntSummaryContract(args[1], args[2], intervals))


def _sites(answer, kind):
    return [item for item in answer["sites"] if item["kind"] == kind]


class IntSummaryTests(unittest.TestCase):
    def unknown(self, answer):
        self.assertFalse(answer["complete"], answer)
        self.assertEqual(answer["status"], "unknown")
        self.assertTrue(answer["reasons"])
        self.assertIsNone(answer["inputs"])
        for field in ("parameters", "sites", "values", "assumptions"):
            self.assertEqual(answer[field], [])

    def test_exact_holes_and_source_positions(self):
        decl = "static int paint(int width) { return width * width; }"
        args = _select(decl)
        req = IntSummaryContract(args[1], args[2], ((-3, 3),))
        answer = describe(*args, contract=req)
        self.assertTrue(answer["complete"], answer)
        self.assertEqual((answer["inputs"], answer["values"]), (7, [0, 1, 4, 9]))
        step, = _sites(answer, "arithmetic")
        self.assertEqual((step["op"], step["visits"], step["preservation"]), ("*", 7, "all"))
        self.assertEqual(step["result"], dict(lower=0, upper=9))
        self.assertEqual(step["line"], 3)
        self.assertEqual(args[0].ev.exact_node(args[1], **step["byteOffset"]).text, b"width * width")
        self.assertEqual(args[0].ev.exact_node(args[1], **answer["parameters"][0]["byteOffset"]).text,
                         b"width")
        self.assertNotIn("width", json.dumps(answer))
        self.assertNotIn("paint", repr(req))

    def test_intermediate_wrapping_then_cancellation(self):
        decl = "static int paint(int x) { int v = x + 2; return v - x; }"
        answer = _query(decl, ((2147483645, 2147483647),))
        self.assertEqual(answer["values"], [2])
        plus, minus = _sites(answer, "arithmetic")
        self.assertEqual(plus["math"], dict(lower=2147483647, upper=2147483649))
        self.assertEqual(plus["result"], dict(lower=-2147483648, upper=2147483647))
        self.assertEqual(minus["math"], dict(lower=-4294967294, upper=2))
        self.assertEqual(minus["result"], dict(lower=2, upper=2))
        self.assertEqual([s["changed"] for s in (plus, minus)], [2, 2])
        self.assertEqual(minus["preservation"], "some")
        square = _query("static int paint(int x){return x*x;}", ((-2147483648, -2147483648),))
        self.assertEqual(square["values"], [0])
        self.assertEqual(_sites(square, "arithmetic")[0]["math"]["upper"], "4611686018427387904")

    def test_signed_and_unsigned_narrowing_then_int_promotion(self):
        decl = "static int paint(int x){return (byte)((char)x + (short)x);}"
        answer = _query(decl, ((-2, 1),))
        self.assertEqual(answer["values"], [-4, -2, 0, 2])
        casts = {s["op"]: s for s in _sites(answer, "cast")}
        self.assertEqual(casts["char"]["result"], dict(lower=0, upper=65535))
        self.assertEqual(casts["short"]["preservation"], "all")
        self.assertEqual(casts["byte"]["changed"], 2)
        self.assertEqual(casts["byte"]["math"], dict(lower=0, upper=65534))
        minimum = _query("static int paint(){return -2147483648;}", ())
        self.assertEqual((minimum["inputs"], minimum["values"]), (1, [-2147483648]))

    def test_replay_preserves_repeated_helper_visits_and_identity(self):
        method = "static int paint(int x){ return step(x) - step(x); }"
        helper = "private static int step(int length){return length * 3;}"
        args = _select(method, helper)
        req = IntSummaryContract(args[1], args[2], ((1, 4),))
        result = describe(*args, contract=req)
        self.assertEqual(result["values"], [0])
        left, right = _sites(result, "call")
        self.assertEqual(left["target"], right["target"])
        self.assertNotEqual(left["byteOffset"], right["byteOffset"])
        self.assertEqual(args[0].ev.exact_node(args[1], **left["target"]["byteOffset"]).text, b"step")
        self.assertEqual([s["visits"] for s in _sites(result, "return")], [4, 8])
        self.assertEqual(_sites(result, "arithmetic")[1]["result"], dict(lower=3, upper=12))
        result["sites"].clear()
        changed = describe(*args, contract=replace(req, intervals=((7, 7),)))
        self.assertEqual(_sites(changed, "call")[1]["result"], dict(lower=21, upper=21))
        self.assertEqual(_sites(describe(*args, contract=req), "return")[1]["visits"], 8)

    def test_branch_uses_converted_values_and_counts_unreachable_sites(self):
        method = ("static int paint(int x){if (x + 1 < 0) return 7; "
                  "if (x != x) return hidden(x); return 9;}")
        answer = _query(method, ((2147483646, 2147483647),), "static int hidden(int t){return t*2;}")
        self.assertEqual(answer["values"], [7, 9])
        branch, never = _sites(answer, "branch")
        self.assertEqual((branch["true"], branch["false"]), (1, 1))
        self.assertEqual((never["true"], never["false"]), (0, 1))
        unused = _sites(answer, "arithmetic")[-1]
        self.assertEqual((unused["visits"], unused["math"], unused["result"]), (0, None, None))
        self.assertEqual(unused["preservation"], "unreachable")
        self.unknown(_query(method, ((1, 2),)))

    def test_contract_and_snapshot_bounds(self):
        decl = "static int paint(int x){return x;}"
        args = _select(decl)
        other = _select(decl)
        request = IntSummaryContract(args[1], args[2], ((0, 127),))
        self.assertEqual(len(describe(*args, contract=request)["values"]), 128)
        with self.assertRaises(FrozenInstanceError):
            request.intervals = ()
        self.unknown(describe(*args, contract=replace(request, node=other[2])))
        self.unknown(describe(*args[:3], other[3], contract=request))
        for intervals in ((), ((1, 0),), ((0, 128),), ((-2147483649, 0),), ((0, 2147483648),),
                          ((False, 1),), [(0, 1)], ([0, 1],), ((1, 1.0),)):
            self.unknown(describe(*args, contract=replace(request, intervals=intervals)))
        self.unknown(describe(*args))
        self.unknown(describe(*args, contract={"intervals": [[0, 1]]}))
        extra = _select(decl, extra={"Stage.java": "class Stage {}"})
        self.unknown(describe(*extra, contract=replace(request, node=extra[2])))

    def test_unsupported_bindings_and_control(self):
        method = "static int paint(int x){return step(x);}"
        for helpers in ("int step(int y){return y;}", "static int step(int y){return step(y);}",
                        "static int step(int y){return y;} static int step(int y,int z){return z;}",
                        "static int step(int y){return y;} int side;"):
            self.unknown(_query(method, ((0, 0),), helpers))
        for body in ("return x/2;", "while (x < 1) {return 2;} return x;", "return (int)(x + 1L);",
                     "return x++;", "if(x > 0) {int x = 2; return x;} return 1;",
                     "int shade = shade + x; return shade;", "return x < 0 ? 0 : x;"):
            self.unknown(_query("static int paint(int x){" + body + "}", ((0, 1),)))

    def test_declared_subset_needs_more_than_parse_success(self):
        for method in ("private public static int f(int x){return x;}",
                       "static int f(int x){if(x<2) int b=x; return x;}",
                       "static int f(int true){return 2;}"):
            self.unknown(_query(method, ((1, 2),)))
        self.unknown(_query("static int f(int x){return yield(x);}", ((1, 2),),
                            "static int yield(int y){return y+1;}"))
        self.unknown(_query("static int f(int x){return g(x);}", ((1, 2),),
                            "private protected static int g(int x){return x;}"))
        args = _select("static int f(int x){return x;}", owner="record")
        self.unknown(describe(*args, contract=IntSummaryContract(args[1], args[2], ((1, 2),))))
        for method, values in (("static int f(int x){if(x<2) {int b=x; return b;} return x;}", [1, 2]),
                               ("protected static final int f(final int x){return 1;}", [1])):
            self.assertEqual(_query(method, ((1, 2),))["values"], values)

    def test_shallow_cache_hit_cannot_waive_depth_or_target_binding(self):
        method = "static int draw(int x){return shared(x)+part0(x);}"
        helper = "static int shared(int y){return y+1;}"

        def layers(n):
            suffix = "shared"
            methods = helper
            for i in reversed(range(n)):
                methods += f" static int part{i}(int y){{return {suffix}(y);}}"
                suffix = f"part{i}"
            return methods

        self.assertEqual(_query(method, ((0, 1),), layers(5))["values"], [2, 4])
        self.unknown(_query(method, ((0, 1),), layers(6)))
        args = _select(method, layers(5))
        other = _select(helper)
        args[0].unit_for = lambda node, language: other[3]
        self.unknown(describe(*args, contract=IntSummaryContract(args[1], args[2], ((0, 1),))))

    def test_registered_formulas_and_strict_score(self):
        inputs, labels = protocol.freeze()
        self.assertEqual((protocol.digest(inputs), protocol.digest(labels)), (protocol.INPUTS, protocol.LABELS))
        self.assertEqual((len(inputs), sum(x.get("inputs", 0) for x in labels)), (169, 989))
        label = next(y for y in labels if "sites" in y)
        fact = json.loads(protocol.encode(dict(label, kind="int-summaries", complete=True, status="exact", reasons=[])))
        row = dict(fact=fact, repeat=fact)
        self.assertEqual(protocol._check(label, row), "correct")
        fact["sites"][0]["visits"] += 1
        self.assertEqual(protocol._check(label, row), "wrong-sites")


if __name__ == "__main__":
    unittest.main()
