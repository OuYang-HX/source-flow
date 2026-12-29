"""The slice must never equate lexical spellings across bindings or functions."""
import copy
from unittest.mock import patch
import unittest

from jstring import Inspector
from jstring.slice import Slice


def read(file, src, token, view=None):
    raw = src.encode()
    i = raw.rindex(token.encode())
    return (view or Inspector({file: raw})).at(file, i, i + len(token.encode()), facts="slice")["facts"]["slice"]


def lines(row, key):
    return {entry["line"] for entry in row[key]}


class SliceTests(unittest.TestCase):
    def test_explicit_operands_keep_stable_ids_and_exclude_control_only_reads(self):
        src = """def width(n, flag, unused):
    decoration=unused
    size=n+2
    if flag:
        cell=size+1
    else:
        cell=n
    display(cell)
    return cell"""
        file = "a.py"
        view = Inspector({file: src})
        fact = read(file, src, "cell", view)
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(lines(fact, "definitions"), {1, 3, 5, 7})
        self.assertEqual(lines(fact, "uses"), {3, 5, 7, 9})
        self.assertEqual(len(fact["parameterDefinitions"]), 1)
        self.assertEqual(fact["unassignedUses"], [])
        defs = {d["id"]: d for d in fact["definitions"]}
        uses = {u["id"]: u for u in fact["uses"]}
        self.assertEqual(sum(len(u["definitions"]) for u in uses.values())
                         + sum(len(d["inputUses"]) for d in defs.values()), fact["links"])
        for u, record in uses.items():
            for d in record["definitions"]:
                self.assertIn(u, defs[d]["uses"])
        for d in defs.values():
            self.assertTrue(set(d["uses"] + d["inputUses"]) <= uses.keys())
        self.assertEqual(fact, read(file, src, src, view))
        mut = copy.deepcopy(fact)
        fact["definitions"][0]["inputUses"].append(3999)
        fact["uses"][0]["definitions"].clear()
        with patch.object(Slice, "_walk", side_effect=AssertionError):
            self.assertEqual(read(file, src, "cell", view), mut)

    def test_kill_and_lexical_scope_ignore_irrelevant_writes(self):
        src = """class Panel {
          int f(int a, int b){
            int x = a;
            { int y = a; display(y); }
            x = b;
            int y = x;
            return y;
          }
        }"""
        row = read("Panel.java", src, "y")
        self.assertTrue(row["complete"], row)
        self.assertEqual(lines(row, "definitions"), {2, 5, 6})
        self.assertEqual(lines(row, "uses"), {5, 6, 7})
        self.assertEqual(len(row["parameterDefinitions"]), 1)
        param = next(d for d in row["definitions"] if d["kind"] == "parameter")
        self.assertEqual(src[param["byteOffset"]["start"]:param["byteOffset"]["end"]], "b")

    def test_cycle_terminates_and_compound_update_reads_old_value(self):
        for file, source in [
            ("a.py", "def f(n,run):\n    x=0\n    while run:\n        x+=n\n    return x"),
            ("a.js", "function f(n,run){\n let x=0;\n while(run){\n x+=n;}\n return x; }"),
            ("a.c", "int f(int n, int run){\n int x=0;\n while(run){\n x+=n;}\n return x; }"),
        ]:
            with self.subTest(file=file):
                row = read(file, source, "x")
                self.assertTrue(row["complete"], row)
                self.assertEqual(lines(row, "definitions"), {1, 2, 4})
                self.assertEqual(lines(row, "uses"), {4, 5})
                update, = [d for d in row["definitions"] if d["line"] == 4]
                self.assertEqual(len(update["inputUses"]), 2)
                self.assertTrue(set(update["uses"]) & set(update["inputUses"]))

    def test_incomplete_initialization_is_a_frontier_not_a_constant(self):
        src = "def f(ok):\n    if ok: x=3\n    y=x+2\n    return y"
        row = read("a.py", src, "y")
        self.assertTrue(row["complete"], row)
        missing, = row["unassignedUses"]
        self.assertEqual(next(u["line"] for u in row["uses"] if u["id"] == missing), 3)
        src = "class A {int f(){ int x; int y=x; return y; }}"
        row = read("A.java", src, "y")
        self.assertTrue(row["unassignedUses"])
        self.assertIn("uninitialized", {d["kind"] for d in row["definitions"]})

    def test_chains_do_not_cross_callers_by_name(self):
        src = "def pad(size): return 9\ndef draw(n):\n    x=pad(n)\n    return x"
        row = read("a.py", src, "x")
        self.assertEqual(lines(row, "definitions"), {2, 3})
        self.assertEqual(lines(row, "uses"), {3, 4})
        self.assertEqual(len(row["parameterDefinitions"]), 1)
        self.assertTrue(row["complete"])

    def test_limits_or_unqualified_reads_never_return_partial_graphs(self):
        src = "def render(n):\n    x=n\n    y=x+2\n    return y"
        with patch("jstring.slice._MAX_POINTS", 2):
            row = read("a.py", src, "y")
            self.assertFalse(row["complete"])
            self.assertFalse(row["uses"])
            self.assertFalse(row["definitions"])
        for file, text, token in [("a.py", src, "2"), ("a.sql", "SELECT 1;", "1"),
                                 ("a.py", "def f(n):\n    yield n", "n")]:
            row = read(file, text, token)
            self.assertFalse(row["complete"], row)
            self.assertTrue(row["reasons"])
