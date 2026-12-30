"""Evidence and domain boundaries for finite parameter influence."""
from itertools import product
import unittest

from evaluation.quality import finite_influence as oracle
from jstring import finite_influence
from jstring.inspection import Inspector
from jstring.int_summaries import IntSummaryContract


_FILE = "Board.java"


def _method(body, params="int a, int b", helpers=""):
    header = "// 画板\nclass Board {\n  "
    method = f"static int plot({params}) {{ {body} }}"
    source = header + method + "\n" + helpers + "\n}"
    view = Inspector({_FILE: source})
    node = view.evaluator.exact_node(_FILE, len(header.encode()), len((header + method).encode()))
    return view, node


def _request(view, node, contract):
    return finite_influence.describe(view._ensure_flow(), _FILE, node, view._unit(node, "java"),
                                     contract=contract)


def _ask(view, node, *pairs):
    return _request(view, node, IntSummaryContract(_FILE, node, pairs))


class FiniteInfluenceTest(unittest.TestCase):
    def assertUnknown(self, response):
        self.assertIs(response["complete"], False)
        self.assertEqual(response["status"], "unknown")
        self.assertTrue(response["reasons"])
        self.assertIsNone(response["inputs"])
        self.assertEqual(response["parameters"], [])

    def test_exhaustive_small_tables(self):
        dimensions = (range(-1, 2), range(2))
        args = list(product(*dimensions))
        # Every map from this six-point rectangle to three ordered return values.
        for outputs in product((-9, 0, 7), repeat=len(args)):
            points = list(zip(args, outputs, strict=True))
            # Insertion order must not choose a different witness.
            table = dict(reversed(points))
            for i, axis in enumerate(dimensions):
                expected = oracle._directions(points, i, [axis[0], axis[-1]], {})
                self.assertEqual(finite_influence._axis(table, dimensions, i, {}), expected)

    def test_fixed_and_constant_differ(self):
        view, node = _method("int t = a * a; return t - t + b;")
        report = _ask(view, node, (-3, 4), (1, 1))
        self.assertEqual(report["inputs"], 8)
        a, b = report["parameters"]
        self.assertEqual((a["status"], a["equal"], a["comparisons"]), ("invariant", 7, 7))
        self.assertEqual((b["status"], b["monotonicity"], b["comparisons"]), ("fixed", "fixed", 0))
        self.assertEqual(a["declaration"]["line"], 3)
        self.assertLess(a["declaration"]["byteOffset"]["start"], b["declaration"]["byteOffset"]["start"])

    def test_slice_witness_and_independence(self):
        view, node = _method("return a * b;")
        report = _ask(view, node, (-2, 2), (-1, 1))
        row = report["parameters"][0]
        self.assertEqual(row["monotonicity"], "nonmonotone")
        self.assertEqual((row["increasing"], row["decreasing"], row["equal"]), (4, 4, 4))
        self.assertEqual(row["increaseWitness"], dict(fromInputs=[-2, 1], toInputs=[-1, 1], fromValue=-2, toValue=-1))
        self.assertEqual(row["decreaseWitness"], dict(fromInputs=[-2, -1], toInputs=[-1, -1], fromValue=2, toValue=1))
        row["increaseWitness"]["fromInputs"].clear()
        row["declaration"].clear()
        self.assertEqual(_ask(view, node, (-2, 2), (0, 0))["parameters"][0]["status"], "invariant")
        again = _ask(view, node, (-2, 2), (-1, 1))["parameters"][0]
        self.assertEqual(again["increaseWitness"]["fromInputs"], [-2, 1])
        self.assertEqual(again["declaration"]["file"], _FILE)

    def test_callee_scope_and_repetition(self):
        helper = "static int height(int a, int b) { if (a > 0) return b; return b; }"
        view, node = _method("return height(b, a) + height(b, a);", helpers=helper)
        a, b = _ask(view, node, (-1, 1), (-1, 1))["parameters"]
        self.assertEqual((a["monotonicity"], b["status"]), ("strictly-increasing", "invariant"))
        self.assertEqual(a["increaseWitness"]["fromValue"], -2)
        self.assertEqual(a["increaseWitness"]["toValue"], 0)

    def test_wrap_comparison_uses_signed_return_order(self):
        view, node = _method("return a + 1;", params="int a")
        row, = _ask(view, node, (2147483646, 2147483647))["parameters"]
        self.assertEqual(row["monotonicity"], "strictly-decreasing")
        self.assertEqual(row["decreaseWitness"]["toValue"], -2147483648)
        self.assertIsNone(row["increaseWitness"])

    def test_exact_contract_identity(self):
        view, node = _method("return a;", params="int a")
        peer, other = _method("return a;", params="int a")
        self.assertEqual(node.byte_range, other.byte_range)
        self.assertNotEqual(node, other)
        for contract in (None, IntSummaryContract("Else.java", node, ((1, 3),)),
                         IntSummaryContract(_FILE, other, ((1, 3),))):
            self.assertUnknown(_request(view, node, contract))
        self.assertUnknown(_request(peer, other, IntSummaryContract(_FILE, node, ((1, 3),))))
        self.assertEqual(_ask(view, node, (1, 3))["parameters"][0]["status"], "changes")

    def test_no_implicit_or_invalid_domain(self):
        view, node = _method("return a;", params="int a")
        for pairs in ((), ((3, 2),), ((False, 1),), ((0, 1.0),), ((0, 1), (0, 1)), ((0,),),
                      ((-2147483649, 0),), ((2147483648, 2147483648),), ([0, 1],), [(0, 1)]):
            self.assertUnknown(_request(view, node, IntSummaryContract(_FILE, node, pairs)))
        view, node = _method("return 8;", params="")
        result = _ask(view, node)
        self.assertEqual((result["complete"], result["inputs"], result["parameters"]), (True, 1, []))
        self.assertUnknown(_request(view, node, None))

    def test_budget_and_preflight(self):
        view, node = _method("return a - b;")
        self.assertEqual(_ask(view, node, (0, 7), (0, 15))["inputs"], 128)
        self.assertUnknown(_ask(view, node, (0, 7), (0, 16)))
        view, node = _method("if (a < 0) return 0; return b / a;")
        self.assertUnknown(_ask(view, node, (-3, -1), (0, 3)))

    def test_full_observation_limit_even_with_reused_calls(self):
        helpers = " ".join(
            f"static int layer{i}(int x) {{ return layer{i + 1}(x) + layer{i + 1}(x); }}"
            for i in range(4)
        ) + " static int layer4(int x) { return x + 1; }"
        view, node = _method("return layer0(0) + a;", "int a", helpers)
        self.assertEqual(_ask(view, node, (0, 7))["parameters"][0]["status"], "changes")
        result = _ask(view, node, (0, 127))
        self.assertUnknown(result)
        self.assertIn("integer observation limit exceeded", result["reasons"])
        self.assertEqual(_ask(view, node, (0, 7))["inputs"], 8)

    def test_changed_helper_changes_result(self):
        pair = "static int shade(int a, int b) { return a; }"
        view, node = _method("return shade(a, b);", helpers=pair)
        left = _ask(view, node, (0, 1), (0, 1))
        pos = node.byte_range
        updated = view.updated({_FILE: view.evaluator.root_of(_FILE).text.replace(b"return a;", b"return b;")})
        changed = updated.evaluator.exact_node(_FILE, *pos)
        right = _ask(updated, changed, (0, 1), (0, 1))
        self.assertEqual([r["status"] for r in left["parameters"]], ["changes", "invariant"])
        self.assertEqual([r["status"] for r in right["parameters"]], ["invariant", "changes"])
        self.assertEqual(left, _ask(view, node, (0, 1), (0, 1)))

    def test_registered_oracle(self):
        data = oracle.register()
        self.assertEqual(data["inventory"]["parameters"], 82)
        result = oracle.replay(data, "typed")
        self.assertEqual(result["counts"], dict(caseExact=46, guardExact=18,
                                                changesExact=52, invariantExact=24, fixedExact=6))
        self.assertEqual(result, oracle.replay(data, "typed", reverse=True))


if __name__ == "__main__":
    unittest.main()
