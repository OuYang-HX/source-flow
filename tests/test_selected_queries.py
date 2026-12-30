"""Exact ranges, snapshot ownership and public summaries for opt-in facts."""
from copy import deepcopy
import json
import unittest

from jstring import Inspector
from jstring.inspection import select_facts
from jstring.review_context import _fact_summary


def _case(file, code):
    prefix, part, suffix = code.split("§")
    return Inspector({file: prefix+part+suffix}), (file, len(prefix.encode()), len((prefix+part).encode()))


def _containers(tree):
    if type(tree) in {list, dict}:
        yield id(tree)
        for item in tree.values() if type(tree) is dict else tree:
            yield from _containers(item)


class QueryTests(unittest.TestCase):
    def query(self, file, code, key):
        view, args = _case(file, code)
        self.assertIn(key, select_facts("full"))
        self.assertNotIn(key, select_facts("all"))
        result, other = view.at_many(file, [args[1:]]*2, facts=key)
        self.assertEqual(result, other)
        self.assertEqual(result, json.loads(json.dumps(result)))
        self.assertTrue(set(_containers(result)).isdisjoint(_containers(other)))
        answer = result["facts"][key]
        summary = _fact_summary(result)["facts"][key]
        self.assertEqual(summary["complete"], answer["complete"])
        self.assertEqual(summary["assumptions"], answer["assumptions"])
        saved = deepcopy(result)
        answer["assumptions"].clear()
        answer.clear()
        self.assertEqual(other, saved)
        self.assertEqual(view.at(*args, facts=key), saved)
        return view, args, saved["facts"][key], summary

    def test_java_return(self):
        code = ("// 画布\nclass A{static int size(int width,int height){return width;}"
                "static int start(int x,int y){return §A.size(y,x)§;}}")
        view, args, fact, summary = self.query("A.java", code, "return_origins")
        self.assertEqual((summary["status"], summary["candidates"], summary["callCount"]), ("unique", 1, 1))
        self.assertEqual(fact["origin"]["byteOffset"]["start"], code.encode().index(b"y){"))
        fact["calls"][0].clear()
        self.assertTrue(view.at(*args, facts="return_origins")["facts"]["return_origins"]["calls"][0])
        _, _, _, ambiguity = self.query("A.java", code.replace("return width", "return width>0?width:height"),
                                       "return_origins")
        self.assertEqual(ambiguity["status"], "alternatives")
        self.assertEqual(ambiguity["candidates"], 2)
        self.assertFalse(ambiguity["complete"])

    def test_python_arguments(self):
        code = "# 颜色\ndef paint(x, /, *, tint): return 1\n§paint(7, tint=9, **{'x': 3})§"
        view, args, fact, summary = self.query("m.py", code, "call_binding")
        self.assertIsNone(view._dataflow)
        self.assertEqual((summary["contract"], summary["stage"]), ("incompatible", "binding"))
        self.assertEqual((summary["arguments"], summary["parameters"]), (3, 2))
        self.assertTrue(summary["issues"])
        fact["parameters"][0]["arguments"].clear()
        current = view.at(*args, facts="call_binding")["facts"]["call_binding"]
        self.assertEqual(current["parameters"][0]["arguments"], [0])

    def test_size_contract_does_not_leak_across_queries(self):
        for suffix in ("c", "cpp"):
            code = "int tiles(int cols[6]){ return §sizeof(cols)§; }"
            view, args, fact, summary = self.query("m."+suffix, code, "size_measure")
            self.assertEqual(summary["objectKind"], "pointer")
            self.assertEqual(summary["origin"], "adjusted-parameter")
            self.assertEqual(fact["values"], [])
            profiles = ["ILP32", "LP64", "LLP64"]
            for models, expected in ((profiles, [4, 8, 8]), (profiles[1:2], [8]), (profiles[:1], [4])):
                row = view.assess(*args, fact="size_measure", contract={"models": models})
                values = row["facts"]["size_measure"]["values"]
                self.assertEqual([item["bytes"] for item in values], expected)
                self.assertEqual(_fact_summary(row)["facts"]["size_measure"]["models"], len(expected))
                values[0]["bytes"] = -1
            self.assertEqual(view.at(*args, facts="size_measure")["facts"]["size_measure"], fact)
            for bad in (["x"], profiles*2, "LP64", [False], [{}]):
                with self.assertRaises(ValueError):
                    view.assess(*args, fact="size_measure", contract={"models": bad})
            for bad in ([], ["LP64"]*2):
                row = view.assess(*args, fact="size_measure", contract={"models": bad})
                self.assertFalse(row["facts"]["size_measure"]["complete"])

    def test_cross_language_queries_do_not_invent_values(self):
        for fact in ("call_binding", "return_origins", "size_measure"):
            _, _, answer, summary = self.query("a.go", "package a\nfunc count() int {return §1§}", fact)
            self.assertFalse(answer["complete"])
            self.assertTrue(summary["reasons"])

    def test_whole_array_is_a_separate_explicit_requirement(self):
        for suffix in ("c", "cpp"):
            for decl, expected in [("int tiles(int cols[2]){", "pointer"),
                                   ("int tiles(void){int cols[2];", "array"),
                                   ("int tiles(void){int cols;", "scalar")]:
                view, args = _case("m."+suffix, decl+"return §sizeof(cols)§;}")
                key = "size_measure"
                result = view.assess(*args, fact=key, contract={"required": "whole-array"})
                answer = result["facts"][key]
                self.assertEqual(answer["values"], [])
                self.assertEqual(answer["comparison"], dict(required="whole-array",
                                                            measured=expected, matches=expected == "array"))
                self.assertEqual(_fact_summary(result)["facts"][key]["comparison"], answer["comparison"])
                self.assertNotIn("comparison", view.at(*args, facts=key)["facts"][key])
                for bad in (dict(required="unknown"), dict(required=True),
                            dict(required="whole-array", models=["LP64"])):
                    with self.assertRaises(ValueError):
                        view.assess(*args, fact=key, contract=bad)

    def test_unit_walk_preserves_budget_scope_and_order(self):
        from jstring.structure import FUNCTIONS, _walk, units

        for file, text in (
                ("a.py", "# test\ndef a():\n def b(): return 1\n return b()\ndef c(): return a()"),
                ("b.tsx", "const card = (n:number) => <p>{[n].map(x=>x+1)}</p>;"),
                ("c.java", "class C{int f(){return g();} /* here */ int g(){return 1;}}"),
                ("d.c", "int x; /* comment */ int y;"), ("m.sql", "select 1;")):
            root = Inspector({file: text}).evaluator.root_of(file)
            entries = list(_walk(root, 1000))
            for limit in range(1, len(entries)+2):
                expected = []
                try:
                    for node, scope in _walk(root, limit):
                        if node.type in FUNCTIONS:
                            self.assertEqual(node, scope)
                            expected.append(node)
                except ValueError:
                    with self.assertRaises(ValueError):
                        list(units(root, max_nodes=limit))
                else:
                    self.assertEqual(list(units(root, max_nodes=limit)), expected or [root])

    def test_all_flow_containers_stay_independent(self):
        for file, code in [
            ("a.py", "def pick(c):\n x=8\n if c: x=2\n return §x§"),
            ("a.py", "def pick():\n if False:\n  return §3§\n return 9"),
            ("Point.java", "class Point{static int size(int width){return §width§;}}"),
            ("Point.java", "class Point{static int size(){return 1; return §9§;}}"),
            ("a.sql", "SELECT §2+3§;"),
        ]:
            view, args = _case(file, code)
            names = ("state", "constraints", "reachability", "value")
            result, duplicate = view.at_many(file, [args[1:]]*2, facts=names)
            node = view.evaluator.exact_node(*args)
            internal, = view.facts_for(file, [node], names)
            self.assertEqual(result["facts"], internal)
            self.assertEqual(duplicate, result)
            references = list(_containers(result))
            self.assertEqual(len(set(references)), len(references))
            self.assertTrue(set(references).isdisjoint(_containers(internal)))
            self.assertTrue(set(references).isdisjoint(_containers(duplicate)))
            for answer in result["facts"].values():
                for evidence in answer.get("evidence", []):
                    evidence["byteOffset"].clear()
                for value in answer.values():
                    if type(value) in (list, dict):
                        value.clear()
            self.assertEqual(view.at(*args, facts=names), duplicate)
            self.assertEqual(view.at(file, 0, 0, facts=names)["facts"]["state"]["complete"], False)
