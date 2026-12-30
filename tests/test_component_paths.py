"""Reachability of an explicitly supplied set of terminal declarations."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.architecture import Architecture
from tests.test_architecture import _at, _document


def arrange(entry, *helpers, targets=("def ink(): pass", "def dot(): pass")):
    if entry.startswith("def"):
        file = "canvas.py"
        source = "\n\n".join((entry, *helpers, *targets)) + "\n"
    else:
        file = "Canvas.java"
        source = "class Canvas {\n" + "\n".join((entry, *helpers, *targets)) + "\n}\n"
    files = {file: source}
    scope = Architecture(Inspector(files))
    return scope, _document(scope, "component-paths", caller=_at(files, file, entry),
                            targets=[_at(files, file, t) for t in reversed(targets)])


class ComponentPaths(unittest.TestCase):
    def unknown(self, result):
        self.assertFalse(result["complete"])
        self.assertTrue(result["reasons"])
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["observed"])
        self.assertNotIn("rows", result)
        self.assertNotIn("members", result)
        self.assertFalse(result["sites"] or result["definitions"])

    def check_rows(self, result, inputs, expected):
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(result["check"], "component-paths")
        self.assertEqual(result["inputs"], inputs)
        self.assertEqual([m["rows"] for m in result["members"]], expected)
        rows = sorted({i for group in expected for i in group})
        self.assertEqual(result["rows"], rows)
        self.assertEqual(result["observed"], len(rows))
        self.assertEqual(result["status"], "deviation" if rows else "conforms")
        self.assertEqual(result["comparison"], "none" if not rows else "all" if len(rows) == inputs else "some")
        for member in result["members"]:
            self.assertEqual(set(member), {"target", "rows"})
            sites = [s for s in result["sites"] if s["target"] == member["target"]]
            self.assertEqual(member["rows"], sorted({row for site in sites for row in site["rows"]}))
        for site in result["sites"]:
            self.assertEqual(set(site), {"file", "line", "byteOffset", "caller", "target", "rows"})
            self.assertTrue(site["rows"])
            self.assertEqual(site["rows"], sorted(set(site["rows"])))

    def test_shared_helper_calls_overlap_and_unreached_member(self):
        entry = "def render(a, b):\n    shade(a)\n    shade(b)\n    if a: ink()"
        helper = "def shade(x):\n    if x: ink()\n    if not x: dot()"
        scope, doc = arrange(entry, helper, targets=("def ink(): pass", "def dot(): pass", "def unused(): pass"))
        result = scope.describe(doc)
        self.check_rows(result, 4, [[1, 2, 3], [0, 1, 2], []])
        self.assertEqual(result["states"], 6)
        self.assertEqual([m["target"]["byteOffset"]["start"] for m in result["members"]],
                         [r[1] for r in sorted(doc["targets"])])
        self.assertEqual({s["line"]: s["rows"] for s in result["sites"]},
                         {4: [1, 3], 7: [1, 2, 3], 8: [0, 1, 2]})
        for name in ("render", "shade", "dot", "unused"):
            self.assertNotIn(name, json.dumps(result))
        original = scope.describe(dict(doc, targets=doc["targets"][::-1]))
        self.assertEqual(result, original)
        result["members"][0]["rows"].clear()
        result["sites"].clear()
        self.assertEqual(scope.describe(doc), original)

    def test_partial_java_coverage_and_single_target_compatibility(self):
        entry = "static void draw(boolean a, boolean b){ if(a) return; flip(b); }"
        helper = "static void flip(boolean x){ if(!x) Canvas.ink(); else dot(); }"
        scope, doc = arrange(entry, helper, targets=("static void ink(){}", "static void dot(){}"))
        self.check_rows(scope.describe(doc), 4, [[0], [2]])
        ink = doc["targets"][1]
        single = scope.describe(dict(doc, targets=[ink]))
        self.check_rows(single, 4, [[0]])
        old = scope.describe(_document(scope, "required-calls", caller=doc["caller"], component=ink))
        self.assertEqual(old["status"], "conforms")
        self.assertEqual(old["requiredRows"], single["rows"])
        self.assertEqual(old["steps"], single["steps"])
        self.assertEqual(old["states"], single["states"])
        self.assertNotIn("members", old)
        self.assertEqual({s["role"] for s in old["sites"]}, {"helper", "component"})

    def test_finite_recursion_and_terminal_bodies(self):
        entry = "def paint(a):\n    if a: paint(not a)\n    else: ink()"
        scope, doc = arrange(entry, targets=("def ink(): dot()", "def dot(): absent()"))
        self.check_rows(scope.describe(doc), 2, [[0, 1], []])
        scope, doc = arrange("def paint():\n    if False: absent()\n    return")
        self.check_rows(scope.describe(doc), 1, [[], []])

    def test_refuse_partial_evidence(self):
        for statement in ("absent()", "paint(a)", "while a: dot()", "return dot()", "dot(*a)"):
            with self.subTest(statement=statement):
                scope, doc = arrange("def paint(a):\n    ink()\n    " + statement)
                self.unknown(scope.describe(doc))
        scope, doc = arrange("def paint(a): ink()", targets=("def ink(): pass", "def dot(x: int): pass"))
        self.unknown(scope.describe(doc))

    def test_contract_and_budget(self):
        scope, doc = arrange("def paint(a): stroke(a)", "def stroke(x):\n    if x: ink()")
        for targets in ([], [doc["caller"]], doc["targets"] * 2, [["canvas.py", True, 5]]):
            self.unknown(scope.describe(dict(doc, targets=targets)))
        self.unknown(scope.describe(dict(doc, snapshot="stale")))
        for name in ("_WORK", "_DEPTH", "_FRAMES"):
            with self.subTest(name=name), patch("jstring.required_calls." + name, 0):
                self.unknown(scope.describe(doc))
