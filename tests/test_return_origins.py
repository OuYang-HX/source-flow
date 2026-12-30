"""Only parse the small, inert Java sources below."""
from copy import deepcopy
import unittest

from evaluation.quality import return_origins as oracle
from jstring import Inspector
from jstring.return_origins import describe
from jstring.structure import enclosing


FILE = "Layout.java"
MAIN = "class Layout {static int width(int x,int y){return Scale.measure(x,y);}}"
HELPER = "class Scale {static int measure(int a,int b){return a;}}"
CALL = "Scale.measure(x,y)"


def _query(view, code, expression, start=0):
    pos = code.encode().index(expression.encode(), start)
    node = view.evaluator.exact_node(FILE, pos, pos + len(expression.encode()))
    return describe(view._ensure_flow(), FILE, node, view._unit(enclosing(node), "java"))


def _report(code=MAIN, expression=CALL, **files):
    return _query(Inspector({FILE: code, **files}), code, expression)


class TestReturnOrigins(unittest.TestCase):
    def unknown(self, report):
        self.assertEqual(report["status"], "unknown")
        self.assertIs(report["complete"], False)
        self.assertIsNone(report["origin"])
        self.assertTrue(report["reasons"])
        for part in ("candidates", "calls", "evidence"):
            self.assertEqual(report[part], [])

    def unique(self, report, code, name):
        self.assertEqual(report["status"], "unique", report["reasons"])
        self.assertIs(report["complete"], True)
        self.assertEqual(report["reasons"], [])
        start = code.encode().index(("int " + name).encode()) + 4
        self.assertEqual(report["origin"], dict(kind="parameter", file=FILE, line=1,
                                                byteOffset=dict(start=start, end=start + len(name))))
        self.assertEqual(report["candidates"], [report["origin"]])

    def test_frozen_origins_and_edits(self):
        result = oracle.measure()
        self.assertEqual(result["totals"], dict(unique=26, alternatives=8, protected=17))
        self.assertEqual(result["historyGrades"], dict(unique=5, alternatives=1, protected=2))
        self.assertEqual((result["equivalent"], result["unchanged"]), (7, 8))

    def test_contract_disallows_detached_or_partial_evidence(self):
        row = oracle.cases()[0]
        result = oracle._query(Inspector(row["sources"]), row, False)
        for field, replace, grade in (
                ("calls", [], "wrong-edge"), ("candidates", [], "wrong-set"),
                ("evidence", [], "missing-evidence"), ("byteOffset", {}, "misaligned"),
                ("status", "unknown", "invalid-unknown")):
            self.assertEqual(oracle.classify(row, {**result, field: replace}), grade)

    def test_access_and_missing_syntax(self):
        self.unknown(_report(**{"Scale.java": HELPER.replace("static", "private static")}))
        self.unknown(_report(**{"Scale.java": HELPER, "Other.java": "class Scale {"}))
        self.unknown(_report(**{"Scale.java": HELPER, "Other.java": r"// \u000a class Scale {}"}))
        imported = "package view; import static paint.Scale.measure; " + MAIN.replace("Scale.", "")
        public = "package paint; public " + HELPER.replace("static", "public static")
        edge = "measure(x,y)"
        for src in (public.replace("public static", "static"), public.replace("public class", "class")):
            self.unknown(_report(imported, edge, **{"Scale.java": src}))
        self.unique(_report(imported, edge, **{"Scale.java": public}), imported, "x")

    def test_void_caller_and_normal_local_read(self):
        code = ("class Layout {static void draw(int x,int y){int size=Scale.measure(x,y); "
                "int width=size; return;}}")
        view = Inspector({FILE: code, "Scale.java": HELPER})
        self.unique(_query(view, code, "size", code.index("width")), code, "x")
        self.unknown(_query(view, code, "size"))

    def test_context_substitution_and_detached_reports(self):
        code = ("class Layout {static int show(int west,int east){int a=Scale.measure(east,west); "
                "int b=Scale.measure(west,east); return Scale.measure(a,b);}}")
        view = Inspector({FILE: code, "Scale.java": HELPER})
        first = _query(view, code, "Scale.measure(a,b)")
        self.unique(first, code, "east")
        self.assertEqual(len(first["calls"]), 2)
        self.unique(_query(view, code, "Scale.measure(west,east)"), code, "west")
        clean = deepcopy(first)
        first["origin"]["byteOffset"].clear()
        first["calls"][0]["bindings"][0]["index"] = 99
        first["evidence"].clear()
        self.assertEqual(_query(view, code, "Scale.measure(a,b)"), clean)
        self.assertEqual(len(view._ensure_flow()._return_origin_cache.methods), 2)

    def test_snapshot_isolation_and_invalid_selector(self):
        old = Inspector({FILE: MAIN, "Scale.java": HELPER})
        self.unique(_query(old, MAIN, CALL), MAIN, "x")
        new = old.updated({FILE: MAIN, "Scale.java": HELPER.replace("return a", "return b")})
        self.unique(_query(new, MAIN, CALL), MAIN, "y")
        self.assertIsNot(old._ensure_flow()._return_origin_cache, new._ensure_flow()._return_origin_cache)
        self.unique(_query(old, MAIN, CALL), MAIN, "x")
        start = MAIN.index(CALL)
        site = old.evaluator.exact_node(FILE, start, start + len(CALL))
        unit = old._unit(enclosing(site), "java")
        other = Inspector({FILE: MAIN, "Scale.java": HELPER})
        self.unknown(describe(other._ensure_flow(), FILE, site, unit))
        self.unknown(describe(old._ensure_flow(), "Scale.java", site, unit))
        self.unknown(describe(old._ensure_flow(), FILE, site, None))

    def test_guards_do_not_justify_discarding_origins(self):
        code = MAIN.replace(CALL, "Scale.measure(5,9)")
        helper = HELPER.replace("return a;", "if (a > 0) return a; return b;")
        result = _report(code, "Scale.measure(5,9)", **{"Scale.java": helper})
        self.assertEqual(result["status"], "alternatives")
        self.assertIsNone(result["origin"])
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["candidates"]), 2)
        self.assertTrue(result["assumptions"])

    def test_unproven_branches_or_effects_do_not_yield_partial_results(self):
        for body in ("if(a>0) return a; return b/2;", "int n=a; n+=b; return n;",
                     "if (a>0) return a; return measure(a,b);", "int k; if(b>0) k=a; return k;",
                     "return a == b ? a : (int)b;", "return a == b ? a : -b;"):
            with self.subTest(body=body):
                self.unknown(_report(**{"Scale.java": HELPER.replace("return a;", body)}))

    def test_bounded_distinct_candidates(self):
        def choose(count):
            arms = "".join(f"if(a=={i}) return {i};" for i in range(1, count)) + "return 0;"
            return _report(**{"Scale.java": HELPER.replace("return a;", arms)})
        self.assertEqual(len(choose(8)["candidates"]), 8)
        self.unknown(choose(9))

    def test_call_depth_and_site_limits(self):
        def chain(n):
            body = "".join(f"static int step{i}(int x){{return step{i+1}(x);}}" for i in range(n))
            code = "class Layout {" + body + f"static int step{n}(int x){{return x;}}}}"
            return _report(code, "step1(x)")

        def calls(n):
            return _report(MAIN.replace("return ", (CALL + ";") * (n - 1) + "return "),
                           **{"Scale.java": HELPER})
        self.assertEqual(len(chain(6)["calls"]), 6)
        self.unknown(chain(7))
        self.unique(calls(24), MAIN, "x")
        self.unknown(calls(25))

    def test_snapshot_cache_caps(self):
        methods = [f"static int w{i}(int size){{return size;}}" for i in range(135)]
        code = "class Layout {" + "".join(methods) + "}"
        view = Inspector({FILE: code})
        for method in methods:
            start = code.index(method) + method.index("return")
            self.assertTrue(_query(view, code, "size", start)["complete"])
        cache = view._ensure_flow()._return_origin_cache
        self.assertLessEqual(len(cache.methods), 64)
        self.assertLessEqual(len(cache.reports), 128)
        self.assertLessEqual(cache.nodes, 16384)
        self.assertLessEqual(cache.weight, 4096)
