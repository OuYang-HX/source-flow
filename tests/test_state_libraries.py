"""End-to-end checks for closed container operations and Java call boundaries."""
import unittest

from jstring import Inspector


def inspect_state(sources, expressions):
    file = next(iter(sources))
    src = sources[file].encode()
    spans = []
    for expression in expressions:
        token = expression.encode()
        start = src.rindex(token)
        spans.append((start, start + len(token)))
    rows = Inspector(sources).at_many(file, spans, facts="state")
    return [row["facts"]["state"] for row in rows]


def java(body, *, imports="", args="", methods="", extra=None, result="int"):
    src = f"{imports} class Page {{ {methods} {result} draw({args}){{{body}}} }}"
    return {"Page.java": src, **(extra or {})}


class StateLibrariesTests(unittest.TestCase):
    def known(self, sources, **expected):
        facts = inspect_state(sources, expected)
        for (expr, value), fact in zip(expected.items(), facts, strict=True):
            self.assertTrue(fact["complete"], (expr, fact))
            self.assertEqual(fact["value"], value, (expr, fact))
            self.assertEqual(fact["reasons"], [])
            self.assertTrue(fact["evidence"])
        return facts

    def unknown(self, sources, expr):
        fact, = inspect_state(sources, [expr])
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertNotIn("value", fact)

    def test_java_list_returns_previous_element_and_updates_alias(self):
        sources = java("var xs=new ArrayList<Integer>();xs.add(5);var ys=xs;"
                       "int prev=ys.set(0,7);return prev+xs.get(0)+xs.size();",
                       imports="import java.util.ArrayList;")
        self.known(sources, **{"ys.set(0,7)": 5, "xs.get(0)": 7, "xs.size()": 1,
                               "prev+xs.get(0)+xs.size()": 13})
        sources = java("var xs=new java.util.ArrayList<Integer>();xs.add(5);"
                       "var ys=xs;ys.clear();return xs.size();")
        self.known(sources, **{"xs.size()": 0})

    def test_java_map_update_insert_and_clear(self):
        src = java("var xs=new java.util.HashMap<Integer,Integer>();xs.put(1,3);"
                   "var ys=xs;int prev=ys.put(1,7);ys.put(2,9);int count=xs.size();"
                   "int width=xs.get(1);ys.clear();return prev+count+width+ys.size();")
        self.known(src, **{"ys.put(1,7)": 3, "xs.size()": 2, "xs.get(1)": 7,
                           "ys.size()": 0, "prev+count+width+ys.size()": 12})

    def test_uncertain_key_or_escape_forgets_contents(self):
        prefix = "var xs=new java.util.HashMap<Integer,Integer>();xs.put(1,3);var ys=xs;"
        for change in ["paint(ys);", "ys.put(index,7);", "ys.remove(1);"]:
            with self.subTest(change=change):
                self.unknown(java(prefix + change + "return xs.get(1);", args="int index"), "xs.get(1)")
        self.unknown({"page.py": "def draw():\n    xs=[1]\n    ys=xs\n    paint(ys)\n    return len(xs)"}, "len(xs)")
        self.unknown({"page.js": "function draw(){const xs=[1];paint(xs);return xs.length;}"}, "xs.length")

    def test_join_preserves_only_shared_facts(self):
        prefix = "var xs=new java.util.ArrayList<Integer>();xs.add(3);"
        src = java(prefix + "if(compact)xs.set(0,5);return xs.get(0);", args="boolean compact")
        fact, = self.known(src, **{"xs.get(0)": [3, 5]})
        self.assertEqual(fact["kind"], "finite")
        self.unknown(java(prefix + "if(compact)xs.clear();return xs.size();", args="boolean compact"), "xs.size()")
        # Both arms have one entry, but a subsequent put may insert or replace.
        prefix = "var xs=new java.util.HashMap<Integer,Integer>();if(compact)xs.put(1,7);else xs.put(2,9);"
        self.known(java(prefix + "return xs.size();", args="boolean compact"), **{"xs.size()": 1})
        self.unknown(java(prefix + "xs.put(1,5);return xs.size();", args="boolean compact"), "xs.size()")

    def test_user_defined_collection_is_not_a_library(self):
        body = "var xs=new ArrayList<Integer>();xs.add(2);return xs.size();"
        for imports in ["", "import layout.ArrayList;", "import java.util.*;"]:
            with self.subTest(imports=imports):
                self.unknown(java(body, imports=imports), "xs.size()")
        src = java(body, imports="import java.util.ArrayList;", extra={"ArrayList.java": "class ArrayList<T>{}"})
        self.unknown(src, "xs.size()")

    def test_python_list_and_map(self):
        src = {"p.py": ("def draw():\n    xs=[2]\n    ys=xs\n    ys.append(3)\n"
                        "    count=len(xs)\n    width=xs[1]\n    ys.clear()\n    return count+width+len(ys)")}
        self.known(src, **{"len(xs)": 2, "xs[1]": 3, "len(ys)": 0, "count+width+len(ys)": 5})
        src = {"p.py": "def draw():\n    xs={1:3}\n    xs[2]=7\n    return len(xs)+xs.get(1)+xs.get(3,4)"}
        self.known(src, **{"len(xs)": 2, "xs.get(1)": 3, "xs.get(3,4)": 4})

    def test_len_respects_user_functions_and_unknown_bindings(self):
        draw = "def draw():\n    xs=[1,2]\n    return len(xs)"
        self.known({"page.py": "def len(xs):return 8\n" + draw}, **{"len(xs)": 8})
        self.unknown({"page.py": draw.replace("draw()", "draw(len)")}, "len(xs)")
        self.unknown({"page.py": "from metrics import *\n" + draw}, "len(xs)")
        go = "package ui\nfunc draw() int {xs:=[]int{1,2};return len(xs)}"
        self.known({"page.go": go}, **{"len(xs)": 2})
        self.known({"page.go": go, "metric.go": "package ui\nfunc len(xs []int)int{return 9}"}, **{"len(xs)": 9})

    def test_updated_argument_reaches_only_exact_java_overload(self):
        body = "int w=2;w=4;return pad(w);"
        src = java(body, methods="static int pad(int x){return 2*x;}static int pad(boolean b){return 3;}")
        fact, = self.known(src, **{"pad(w)": 8})
        self.assertIn("callee", {step["role"] for step in fact["evidence"]})
        self.unknown(java(body, methods="static double pad(int x){return x;}", result="double"), "pad(w)")
        for methods in ["static int pad(double x){return 7;}static int pad(boolean b){return 3;}",
                        "static int pad(int x){return 1;}static int pad(int y){return 2;}"]:
            with self.subTest(methods=methods):
                self.unknown(java(body, methods=methods), "pad(w)")

    def test_closed_instance_across_files(self):
        body = "var tile=new Tile();int w=3;w=5;return tile.pad(w);"
        for header, modifier in [("final", ""), ("", "final"), ("", "")]:
            with self.subTest(header=header, modifier=modifier):
                src = java(body, extra={"Tile.java": f"{header} class Tile {{{modifier} int pad(int x){{return x*2;}}}}"})
                if not header and not modifier:
                    self.unknown(src, "tile.pad(w)")
                else:
                    fact, = self.known(src, **{"tile.pad(w)": 10})
                    self.assertIn("Tile.java", {step["file"] for step in fact["evidence"]})
