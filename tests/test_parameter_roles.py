import json
import unittest

from jstring.direct_calls import DirectCalls
from jstring.engine import Evaluator
from jstring.parameter_roles import ParameterRoles
from jstring.structure import FUNCTIONS, position, units


def analysis(files, **limits):
    evaluator = Evaluator(files)
    return evaluator, ParameterRoles(evaluator, DirectCalls(evaluator), **limits)


def functions(ev, file):
    root = ev.root_of(file)
    assert root and not root.has_error, root
    return [n for n in units(root) if n.type in FUNCTIONS]


class ParameterRoleTests(unittest.TestCase):
    def known(self, result, count, values, conditions, unused, calls=()):
        expected = dict(complete=True, reasons=[], parameterCount=count,
                        valueParameters=values, conditionParameters=conditions, unusedParameters=unused,
                        calls=[dict(file=file, **position(unit)) for file, unit in calls])
        self.assertEqual(json.loads(json.dumps(result)), expected)

    def unknown(self, result):
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        self.assertEqual(set(result), {"complete", "reasons", "calls"})

    def test_branch_roles_across_grammars(self):
        files = {
            "p.py": ("def area(rows: int, cols: int, compact: bool, unused: int) -> int:\n"
                     "    total = rows * cols\n    if compact:\n        return rows\n    return total\n"),
            "P.java": ("class P { static int area(int rows, int cols, boolean compact, int unused) {"
                       " if (compact) return rows; return rows * cols; } }"),
            "p.js": "function area(rows, cols, compact, unused) { return compact ? rows : rows * cols; }",
            "p.go": ("package ui\nfunc area(rows,cols int, compact bool, unused int) int {"
                     " total := rows * cols; if compact { return rows }; return total }\n"),
            "p.rs": ("fn area(rows: i32, cols: i32, compact: bool, unused: i32) -> i32 {"
                     " if compact { rows } else { rows * cols } }"),
            "p.c": "int area(int rows,int cols,int compact,int unused){ if(compact) return rows; return rows*cols; }",
            "p.cpp": "int area(int rows,int cols,bool compact,int unused){ return compact ? rows : rows*cols; }",
        }
        for ext in ("ts", "tsx", "ets"):
            files["p." + ext] = ("const area = (rows:number, cols:number, compact:boolean, unused:number)"
                                 ": number => compact ? rows : rows * cols;")
        ev, roles = analysis(files)
        for file in files:
            with self.subTest(file=file):
                unit, = functions(ev, file)
                self.known(roles.describe(file, unit), 4, [0, 1], [2], [3])
                self.known(roles.describe(file, unit.child_by_field_name("body")), 4, [0, 1], [2], [3])

    def test_reordered_and_ignored_arguments_across_files(self):
        files = {
            "panel.py": ("from layout import move\ndef width(x, rows, compact, gap, spare):\n"
                         "    scaled = rows * 2\n    return move(gap, compact, scaled, x)\n"),
            "layout.py": ("from sizes import area\ndef move(gap, compact, scaled, x):\n"
                          "    return area(scaled, gap, compact, x)\n"),
            "sizes.py": "def area(rows, cols, compact, extra):\n    return rows if compact else rows * cols\n",
        }
        ev, roles = analysis(files)
        unit, = functions(ev, "panel.py")
        move, = functions(ev, "layout.py")
        area, = functions(ev, "sizes.py")
        calls = [("layout.py", move), ("sizes.py", area)]
        first = roles.describe("panel.py", unit)
        self.known(first, 5, [1, 3], [2], [4], calls)
        first["calls"].clear()
        self.known(roles.describe("panel.py", unit), 5, [1, 3], [2], [4], calls)
        self.known(roles.describe("sizes.py", area), 4, [0, 1], [2], [3])

        changed = files.copy()
        changed["sizes.py"] = files["sizes.py"].replace("rows if compact else rows * cols",
                                                       "extra if compact else cols")
        fresh = ev.updated(changed)
        new = ParameterRoles(fresh, DirectCalls(fresh))
        updated, = functions(fresh, "sizes.py")
        self.known(new.describe("panel.py", unit), 5, [0, 3], [2], [4],
                   [("layout.py", move), ("sizes.py", updated)])
        self.unknown(new.describe("sizes.py", area))
        with self.assertRaises(ValueError):
            ParameterRoles(fresh, DirectCalls(ev))

    def test_composition_ignores_arguments_without_marking_reads_unused(self):
        files = {
            "p.ts": ("function keep(width:number, gap:number){return width;} "
                     "function pad(a:number,b:number,c:number){return keep(b,a);}"),
            "P.java": ("class P { static int keep(int width, int gap){return width;} "
                       "static int pad(int a,int b,int c){return keep(b,a);} }"),
            "p.go": ("package ui\nfunc keep(width, gap int) int {return width}\n"
                     "func pad(a,b,c int) int {return keep(b,a)}\n"),
            "p.cpp": "int keep(int width, int gap){return width;} int pad(int a,int b,int c){return keep(b,a);}",
            "p.rs": "fn keep(width:i32, gap:i32)->i32 {width} fn pad(a:i32,b:i32,c:i32)->i32 {keep(b,a)}",
        }
        ev, roles = analysis(files)
        for file in files:
            with self.subTest(file=file):
                keep, pad = functions(ev, file)
                self.known(roles.describe(file, pad), 3, [1], [], [2], [(file, keep)])
                self.known(roles.describe(file, keep), 2, [0], [], [1])

    def test_callable_predicate_and_overlapping_roles(self):
        src = ("def wide(w): return w > 4\n"
               "def layout(w, gap, compact, spare, extra):\n"
               "    previous = spare\n    if not compact and wide(w):\n        return w + gap\n"
               "    elif gap > 0:\n        return gap\n    else:\n        return 1\n")
        ev, roles = analysis({"p.py": src})
        wide, layout = functions(ev, "p.py")
        self.known(roles.describe("p.py", wide), 1, [0], [], [])
        self.known(roles.describe("p.py", layout), 5, [0, 1], [0, 1, 2], [4], [("p.py", wide)])

    def test_branch_local_names_do_not_reach_sibling_arms(self):
        src = ("def area(rows, cols, compact):\n"
               "    if compact:\n        size = rows * 2\n        return size\n    return cols\n")
        ev, roles = analysis({"p.py": src, "q.py": src.replace("return cols", "return size")})
        self.known(roles.describe("p.py", functions(ev, "p.py")[0]), 3, [0, 1], [2], [])
        self.unknown(roles.describe("q.py", functions(ev, "q.py")[0]))

    def test_repeated_helper_has_one_evidence_range_and_two_calls(self):
        text = ("def gap(n): return n + 1\n"
                "def total(x, y): return gap(x) + gap(y)\n"
                "def margin(x): return total(x, 2)\n")
        ev, roles = analysis({"p.py": text}, max_calls=2)
        gap, total, margin = functions(ev, "p.py")
        self.known(roles.describe("p.py", total), 2, [0, 1], [], [], [("p.py", gap)])
        self.unknown(roles.describe("p.py", margin))

    def test_no_partial_roles_for_unknown_code(self):
        for file, text in [
            ("p.py", "def area(n=2): return n\n"),
            ("p.py", "def area(n): return n + missing\n"),
            ("p.py", "def area(n):\n    if n: return 2\n"),
            ("p.py", "def area(n):\n    n = n + 1\n    return n\n"),
            ("p.py", "def area(n): return area(n-1)\n"),
            ("p.py", "def area(n):\n    redraw(n)\n    return n\n"),
            ("p.py", "def area(n): return (n, 1)\n"),
            ("p.py", "def area(n):\n    if n: value = 1\n    return value\n"),
            ("p.js", "function area(row){ row.width=2; return row.width; }"),
            ("p.js", "function area(row){ return row.setWidth(2); }"),
            ("p.ts", "function area(row: Row){ return row; }"),
            ("p.cpp", "int area(int *w){return *w;}"),
            ("P.java", "class P { static int area(int n){ return unknown(n); } }"),
        ]:
            with self.subTest(file=file, code=text):
                ev, roles = analysis({file: text})
                unit, = functions(ev, file)
                self.unknown(roles.describe(file, unit))

    def test_call_and_depth_limits_charge_cached_subtrees(self):
        text = ("def inc(n): return n + 1\ndef pad(n): return inc(n)\n"
                "def margin(n): return pad(n)\n")
        for limits in ({"max_calls": 1}, {"max_depth": 1}):
            ev, roles = analysis({"p.py": text}, **limits)
            inc, pad, margin = functions(ev, "p.py")
            self.known(roles.describe("p.py", pad), 1, [0], [], [], [("p.py", inc)])
            failed = roles.describe("p.py", margin)
            self.unknown(failed)
            self.assertIn("limit exceeded", failed["reasons"][0])
            cold = ParameterRoles(ev, DirectCalls(ev), **limits)
            self.assertEqual(cold.describe("p.py", margin), failed)


if __name__ == "__main__":
    unittest.main()
