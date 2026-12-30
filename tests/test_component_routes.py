"""Selected entry states, not the union of calls, justify a component route."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from tests.test_component_paths import arrange


class ComponentRoutes(TestCase):
    def verify(self, scope, doc):
        baseline = scope.describe(doc)
        args = dict(doc, kind="component-routes")
        result = scope.describe(args)
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(result, scope.describe(dict(args, targets=list(reversed(args["targets"])))))
        simple = deepcopy(result)
        edges = simple.pop("routeSites")
        size = simple.pop("routeSteps")
        self.assertGreaterEqual(simple["steps"], baseline["steps"])
        simple.update(check=baseline["check"], steps=baseline["steps"])
        total, used = 0, set()
        for target in simple["members"]:
            proof = target.pop("witness")
            if not target["rows"]:
                self.assertIsNone(proof)
                continue
            refs, values = proof["sites"], proof["inputRows"]
            total += len(refs)
            used.update(refs)
            self.assertTrue(refs)
            self.assertEqual(values[0], min(target["rows"]))
            self.assertEqual(len(values), 1 + len(refs))
            caller, = [d for d in result["definitions"] if d["role"] == "caller"]
            owner = {k: value for k, value in caller.items() if k != "role"}
            for index in refs:
                item = edges[index]
                self.assertEqual(owner, item["caller"])
                owner = item["target"]
            self.assertEqual(owner, target["target"])
        self.assertEqual(used, set(range(len(edges))))
        self.assertEqual(size, total)
        self.assertEqual(simple, baseline)
        again = scope.describe(args)
        result["members"].clear()
        result["routeSites"].clear()
        self.assertEqual(scope.describe(args), again)
        return again

    def test_no_splicing_of_shared_helper_states(self):
        scope, doc = arrange("def paint(a):\n    wash(a)\n    wash(not a)",
                             "def wash(t):\n    if t: ink()\n    else: dot()",
                             targets=("def ink(): pass", "def dot(): pass", "def empty(): pass"))
        result = self.verify(scope, doc)
        first, second, missing = result["members"]
        self.assertEqual(first["witness"]["inputRows"], [0, 1, 0])
        self.assertEqual(second["witness"]["inputRows"], [0, 0, 0])
        self.assertIsNone(missing["witness"])
        for m, lines in [(first, [3, 6]), (second, [2, 7])]:
            self.assertEqual([result["routeSites"][i]["line"] for i in m["witness"]["sites"]], lines)
        self.assertNotIn("wash(", json.dumps(result))

    def test_java_parameters_are_low_bit_first(self):
        scope, doc = arrange("static void make(boolean x, boolean y) { if(y) fold(!x,y); }",
                             "static void fold(boolean a,boolean b){if(a) mark(b,!b);}",
                             targets=("static void mark(boolean a,boolean b){}",))
        result = self.verify(scope, doc)
        self.assertEqual(result["members"][0]["witness"]["inputRows"], [2, 3, 1])

    def test_recursion_with_different_boolean_rows_and_unreachable_branch(self):
        scope, doc = arrange("def paint(x):\n    if not x: paint(True)\n    else: ink()")
        result = self.verify(scope, doc)
        self.assertEqual(result["members"][0]["witness"]["inputRows"], [0, 1, 0])
        hidden, spec = arrange("def paint(a):\n    if a and not a: missing()")
        self.assertEqual(self.verify(hidden, spec)["routeSites"], [])

    def test_unresolved_or_truncated_has_no_certificate(self):
        for body in ("paint(t)", "missing(t)"):
            scope, doc = arrange("def paint(t):\n    ink()\n    " + body)
            answer = scope.describe(dict(doc, kind="component-routes"))
            self.assertFalse(answer["complete"])
            self.assertNotIn("members", answer)
        scope, doc = arrange("def paint(t):\n    ink()\n    dot()")
        with patch("jstring.component_routes._MAX_STEPS", 1):
            answer = scope.describe(dict(doc, kind="component-routes"))
            self.assertFalse(answer["complete"])
            self.assertNotIn("routeSites", answer)
            self.assertIn("evidence limit", answer["reasons"][0])
        self.verify(scope, doc)
