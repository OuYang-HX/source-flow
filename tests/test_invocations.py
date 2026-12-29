"""Source-only call counting. No classroom fragment is imported or run."""
import json
import operator
import unittest

from evaluation.quality.invocations import cases, inventory, run, score
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.invocations import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, start, end):
    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    assert node and not ev.source_error(file), (start, end, ev.source_error(file))
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


def _marked(source, ext):
    before, site, after = source.split("@")
    file = "Panel." + ext
    start = len(before.encode())
    return _select(Inspector({file: before + site + after}), file, start, start + len(site.encode()))


def _py(body, params="draw, wide, tall"):
    return _marked(f"def place({params}):\n    " + body.replace("\n", "\n    ") + "\n", "py")


def _java(body):
    return _marked("class Art { void draw(int n) {} void place(boolean wide, boolean tall) { "
                   + body + " } }", "java")


class InvocationTests(unittest.TestCase):
    def bounds(self, args, lo, hi=None):
        hi = lo if hi is None else hi
        response = describe(*args)
        self.assertTrue(response["complete"], response)
        self.assertEqual(response["reasons"], [])
        self.assertEqual(response["scope"], "per-function-entry")
        self.assertEqual((response["minCount"], response["maxCount"]), (str(lo), str(hi)))
        if lo == hi:
            self.assertEqual((response["status"], response["count"]), ("exact", str(lo)))
        else:
            self.assertEqual(response["status"], "range")
            self.assertNotIn("count", response)
        self.assertIn("return normally", " ".join(response["assumptions"]))
        self.assertIn("no side effects", " ".join(response["assumptions"]))
        self.assertEqual(response["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        self.assertEqual(response["evidence"][0]["byteOffset"], response["byteOffset"])
        self.assertNotIn("budget", response)
        self.assertNotIn("verdict", response)
        return response

    def unknown(self, args, *, limited=False):
        response = describe(*args)
        self.assertFalse(response["complete"], response)
        self.assertTrue(response["reasons"])
        self.assertEqual(response["status"], "unknown")
        if limited:
            self.assertIn("limit", response["reasons"][0])
        self.assertFalse({"count", "minCount", "maxCount"}.intersection(response))
        self.assertEqual(response["evidence"], [])

    def test_frozen_contract(self):
        items = cases()
        self.assertEqual(inventory(items)["sha256"],
                         "5c3f7eef1e9aa56175e6e5689f473455b6e99023210243985e28f8b850adbfbe")
        self.assertEqual(len({(r["source"], r["start"], r["end"]) for r in items}), 76)
        report = run("candidate")
        self.assertEqual(report["results"], {"matched": 54, "abstained": 22})
        expected = {"ordinary": 4, "over": 20, "within": 26, "unknown": 22, "crosses": 4}
        self.assertEqual(report["byPolicy"], {k: {k: v} for k, v in expected.items()})
        first = report["rows"][0]["fact"]
        self.assertEqual(score(items[0], dict(first, byteOffset={"start": 0, "end": 1}))[0], "invalid")
        self.assertEqual(score(items[0], dict(first, assumptions=[]))[0], "invalid")
        self.assertEqual(score(items[0], dict(first, count="01"))[0], "invalid")

    def test_partition_both_directions_and_boundaries(self):
        # The two coordinate lists and their exclusive endpoints are hand paired.
        for coords, stop, step in (((-8, -3, 2, 7, 12), 13, 5), ((13, 9, 5, 1, -3), -4, -4)):
            for op, compare in (("<", operator.lt), (">", operator.gt), ("<=", operator.le),
                                (">=", operator.ge), ("==", operator.eq), ("!=", operator.ne)):
                for bound in (coords[2], coords[2] + 1, coords[-1]):
                    count = sum(compare(bound, coordinate) for coordinate in coords)
                    start = coords[0]
                    with self.subTest(op=op, step=step, boundary=bound):
                        guard = f"{bound} {op} i"
                        self.bounds(_py(f"for i in range({start},{stop},{step}):\n    if {guard}: @draw(i)@"), count)
                        test = "<" if step > 0 else ">"
                        self.bounds(_java(f"for(int i={start};i{test}{stop};i+={step})"
                                          f" if({guard}) @this.draw(i)@;"), count)

    def test_transfers_and_independent_inner_counters(self):
        args = _py("for i in range(8):\n"
                   "    if i<=2: continue\n"
                   "    for j in range(9):\n"
                   "        if j==3: break\n"
                   "        if j!=2: @draw(i)@\n"
                   "    if i==4: return")
        proof = self.bounds(args, 4)
        self.assertEqual([e["role"] for e in proof["evidence"]].count("loop"), 2)
        self.assertIn("standard Python builtins", proof["assumptions"])
        self.bounds(_java("int i=2; while(i<12) {"
                          " for(int j=1;j<=3;++j) { if(j==2) continue; @draw(i)@; }"
                          " if(i>5) break; i=2+i; }"), 6)
        self.bounds(_py("i=1\nwhile i<8:\n    if i>=5: return\n    @draw(i)@\n    i=i+2"), 2)

    def test_condition_correlation_and_early_exit(self):
        result = self.bounds(_py("if not wide: return\nfor i in range(7):\n"
                                 "    if wide and i>=1: @draw(i)@\n"
                                 "    if tall and i>2: break"), 0, 6)
        self.assertIn("branch parameters are plain booleans", result["assumptions"])
        self.bounds(_java("if(tall || !wide) return;"
                          " for(int i=0;i<20;i++) if(!wide || tall) @draw(i)@;"), 0)
        self.bounds(_java("for(int i=0;i<20;i++) { if(i==5 && tall) return; @draw(i)@; }"), 5, 20)

    def test_counter_overflow_and_exact_large_products(self):
        self.bounds(_java("for(int i=-2147483648;i<2147483647;i++) @draw(i)@;"), 4294967295)
        self.unknown(_java("for(int i=2147483646;i<2147483647;i+=2) @draw(i)@;"))
        self.unknown(_java("for(int i=1;i!=6;i+=2) @draw(i)@;"))
        self.bounds(_py(f"for i in range({10**38}):\n    for j in range({10**39}): @draw(j)@"), 10**77)
        self.unknown(_py(f"for i in range({10**39}):\n    for j in range({10**39}): @draw(j)@"), limited=True)

    def test_aliases_gaps_and_exceptional_transfers(self):
        for body in (
            "for i in range(5):\n    @draw(i)@\n    i+=1",
            "for i in range(5):\n    for i in range(2): @draw(i)@",
            "for i in range(5):\n    for j in range(i): @draw(j)@",
            "for i in range(5): @draw(i)@\nelse: pass",
            "for i in range(5):\n    if i<2: continue\n    @draw(i//0)@",
            "for i in range(5):\n    if wide.value: @draw(i)@",
            "i=0\nwhile i<3:\n    if wide: continue\n    @draw(i)@\n    i+=1",
            "for i in range(6): @draw(i)@\nfor range in range(2): pass",
            "if wide: @wide(2)@",
            "for i in range(3): @place(draw, wide, tall)@",
            "try:\n    @draw(3)@\nexcept: pass",
            "if wide: @draw(3)@\nelif tall: pass\nelse: pass",
            "if tall: raise ValueError()\n@draw(0)@",
        ):
            with self.subTest(body=body):
                self.unknown(_py(body))
        self.unknown(_py("@paint(4)@\nfor paint in range(3): pass"))
        self.unknown(_py("for x in range(7): @draw(x)@", "draw, ｒａｎｇｅ"))
        for body in (
            "for(int i=1,j=0;i<8;i++) @draw(i)@;",
            "for(int i=1;i<8;i++,i++) @draw(i)@;",
            "for(int i=1;i<8;i++) @draw(i++)@;",
            "for(int i=1;i<8;i++) { if(wide) throw new Error(); @draw(i)@; }",
            "for(int i=1;i<8;i++) { @draw(i)@; i++; }",
            "rows: for(int i=1;i<8;i++) { if(tall) break rows; @draw(i)@; }",
            "for(int i=1;i<8;i++) @canvas.draw(i)@;",
        ):
            with self.subTest(body=body):
                self.unknown(_java(body))

    def test_selection_and_limits(self):
        self.unknown(_py("for x in @range(9)@: draw(x)"))
        self.unknown(_py("for x in range(2): draw(@x@)"))
        self.unknown(_py("for x in range(2): draw(@draw(x)@)"))
        self.unknown(_marked("function layout() { @draw(1)@; }", "js"))
        self.unknown(_py("if a and b and c and d and e: @draw(1)@", "draw,a,b,c,d,e"), limited=True)
        self.unknown(_py("draw(0)\n" * 70 + "@draw(5)@"), limited=True)
        body = "@draw(1)@"
        for k in range(7):
            body = f"for c{k} in range(6):\n    " + body.replace("\n", "\n    ")
        self.unknown(_py(body), limited=True)
        # Four independently partitioned axes exceed the analysis budget even
        # though the syntax, loop nesting and actual result would all fit.
        body = "@draw(0)@"
        for k in range(4):
            cuts = "".join(f"if c{k}=={i}: pass\n" for i in (1, 3, 5, 7))
            body = f"for c{k} in range(9):\n    " + (cuts + body).replace("\n", "\n    ")
        self.assertEqual(describe(*_py(body))["reasons"], ["invocation work limit exceeded"])

    def test_snapshot_identity_and_redaction(self):
        file = "Private.py"
        source = "def banner(hidden):\n    # 画布\n    for pixel in range(7139713,7139717): hidden(pixel)\n"
        start = source.encode().index(b"hidden(pixel)")
        end = start + len("hidden(pixel)")
        view = Inspector({file: source})
        args = _select(view, file, start, end)
        result = self.bounds(args, 4)
        text = json.dumps(result)
        for token in ("7139713", "7139717", "hidden", "pixel", "banner", file):
            self.assertNotIn(token, text)
        result["evidence"].clear()
        result["assumptions"].clear()
        other = _select(view.updated({file: source.replace("7139717", "7139719")}), file, start, end)
        self.bounds(other, 6)
        self.unknown((other[0], *args[1:]))
        self.assertEqual(describe(*args), json.loads(text))


if __name__ == "__main__":
    unittest.main()
