"""Boolean dependence of a designated terminal on normal entry inputs."""
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.architecture import Architecture
from tests.test_architecture import _at, _document

MARK = "def mark(): pass"
GATE = "def shade(flag):\n    if flag:\n        mark()"


def arrange(entry, *more, terminal=MARK, limits=None):
    if entry.startswith("def"):
        path = "paint.py"
        text = "\n\n".join((entry, *more, terminal))+"\n"
    else:
        path = "Paint.java"
        text = "class Paint {\n"+"\n".join((entry, *more, terminal))+"\n}\n"
    files = {path: text}
    scope = Architecture(Inspector(files), **(limits or {}))
    return scope, _document(scope, "required-calls", caller=_at(files, path, entry),
                            component=_at(files, path, terminal))


class RequiredCalls(unittest.TestCase):
    def check_result(self, result, expected, n):
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(result["check"], "required-calls")
        self.assertEqual(result["requiredRows"], expected)
        self.assertEqual(result["observed"], len(expected))
        self.assertEqual(result["inputs"], n)
        comparison = "none" if not expected else "all" if len(expected) == n else "some"
        self.assertEqual(result["comparison"], comparison)
        self.assertEqual(result["status"], "deviation" if comparison == "all" else "conforms")
        rows = {v for s in result["sites"] if s["role"] == "component" for v in s["rows"]}
        self.assertEqual(sorted(rows), expected)
        self.assertTrue(result["assumptions"])
        self.assertLessEqual(result["steps"], 32768)

    def unknown(self, result):
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["observed"])
        self.assertNotIn("requiredRows", result)
        self.assertFalse(result["definitions"] or result["sites"])
        self.assertTrue(result["reasons"])

    def test_complementary_arguments_cover_the_input_domain(self):
        entry = "def paint(x):\n    shade(x)\n    shade(not x)"
        scope, request = arrange(entry, GATE)
        answer = scope.describe(request)
        self.check_result(answer, [0, 1], 2)
        self.assertEqual(answer["states"], 4)
        self.assertEqual([s["rows"] for s in answer["sites"]], [[0, 1], [0, 1], [0, 1]])
        self.assertFalse(scope.describe(dict(request, caller=request["component"]))["complete"])

    def test_actuals_change_which_rows_call_the_component(self):
        a = "def paint(a,b,c):\n    if a: return\n    shade(c and not b)"
        scope, doc = arrange(a, GATE)
        self.check_result(scope.describe(doc), [4], 8)
        b = "def paint(a,b,c):\n    if b and c: return\n    shade(c and b)"
        scope, doc = arrange(b, GATE)
        self.check_result(scope.describe(doc), [], 8)

    def test_nested_java_calls_with_qualified_class(self):
        entry = "static void paint(boolean a, boolean b) { if(a) return; flip(b); }"
        flip = "static void flip(boolean x){ if (!x) Paint.mark(); }"
        scope, doc = arrange(entry, flip, terminal="static void mark(){}")
        self.check_result(scope.describe(doc), [0], 4)

    def test_same_site_in_different_inputs_and_evidence_detachment(self):
        entry = "static void draw(boolean a) { mark(a); }"
        scope, doc = arrange(entry, terminal="static void mark(boolean b){}")
        answer = scope.describe(doc)
        self.check_result(answer, [0, 1], 2)
        answer["sites"][0]["rows"].clear()
        answer["definitions"].clear()
        answer["requiredRows"].clear()
        self.check_result(scope.describe(doc), [0, 1], 2)
        self.unknown(scope.describe(dict(doc, snapshot="not-a-snapshot")))
        self.unknown(scope.describe(dict(doc, unexpected=True)))
        self.unknown(scope.describe(dict(doc, component=[doc["component"][0], True, 7])))

    def test_only_reached_unresolved_calls_prevent_answers(self):
        scope, doc = arrange("def paint(x):\n    if x and not x: absent()\n    mark()",
                             "def unused(): other()")
        self.check_result(scope.describe(doc), [0, 1], 2)
        for entry in ("def paint(x):\n    mark()\n    if x: absent()",
                      "def paint(x):\n    if x: paint(x)",
                      "def paint(x):\n    while x: mark()",
                      "def paint(x):\n    return mark()",
                      "def paint(x):\n    if source(): mark()",
                      "def paint(x):\n    if x: mark(*x)"):
            with self.subTest(entry=entry):
                scope, doc = arrange(entry)
                self.unknown(scope.describe(doc))

    def test_inter_module_reference(self):
        entry = "def draw(x):\n    stroke(not x)"
        sources = {"page.py": "from brush import shade as stroke\n"+entry+"\n",
                   "brush.py": GATE+"\n\n"+MARK+"\n"}
        graph = Architecture(Inspector(sources))
        doc = _document(graph, "required-calls", caller=_at(sources, "page.py", entry),
                        component=_at(sources, "brush.py", MARK))
        self.check_result(graph.describe(doc), [0], 2)

    def test_non_boolean_terminal_and_unsupported_parameter(self):
        for entry, terminal in (("static void draw(boolean x){ mark(x); }", "static void mark(int x){}"),
                                ("static void draw(int x){ mark(); }", "static void mark(){}"),
                                ("def draw(x): mark(x)", "def mark(x: int): pass")):
            with self.subTest(entry=entry):
                graph, doc = arrange(entry, terminal=terminal)
                self.unknown(graph.describe(doc))

    def test_cached_chain_depth_and_work_remain_bounded(self):
        entry = "def paint(x):\n    shade(x)\n    forward(x)"
        forward = "def forward(x): shade(x)"
        graph, doc = arrange(entry, forward, GATE)
        self.check_result(graph.describe(doc), [1], 2)
        for key, budget in (("_DEPTH", 1), ("_WORK", 2), ("_FRAMES", 2)):
            with self.subTest(key=key), patch("jstring.required_calls."+key, budget):
                self.unknown(graph.describe(doc))
        other, doc = arrange(entry, forward, GATE, limits={"max_calls": 1})
        self.unknown(other.describe(doc))

    def test_all_inputs_and_no_argument_entry(self):
        entry = "def paint(a,b,c,d,e,f,g,h):\n    shade(a and h)"
        scope, doc = arrange(entry, GATE)
        self.check_result(scope.describe(doc), list(range(129, 256, 2)), 256)
        self.assertEqual(scope.describe(doc)["states"], 258)
        scope, doc = arrange("def paint(): mark()")
        self.check_result(scope.describe(doc), [0], 1)
