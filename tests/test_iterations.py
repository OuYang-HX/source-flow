"""Bounded arithmetic checks over handwritten layout counters. Source text only."""
import json
import unittest

from jstring import Inspector, loops
from jstring.dataflow import DataFlow
from jstring.iterations import check_budget, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, start, end):
    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    assert node and not ev.source_error(file), (file, start, end, ev.source_error(file))
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, unit


def _marked(source, ext="py"):
    left, target, right = source.split("@")
    file = "layout." + ext
    start = len(left.encode())
    return _select(Inspector({file: left + target + right}), file, start, start + len(target.encode()))


def _python(body, params=""):
    return _marked(f"def layout({params}):\n    " + body.replace("\n", "\n    ") + "\n")


def _java(body):
    return _marked("class Canvas { void layout() { " + body + " } }", "java")


def _range(args):
    return _python(f"@for cell in range({args}): pass@")


class IterationTests(unittest.TestCase):
    def finite(self, args, count):
        result = describe(*args)
        self.assertTrue(result["complete"], result)
        self.assertFalse(result["reasons"])
        self.assertIs(result["bounded"], True)
        self.assertEqual((result["status"], result["count"]), ("finite", str(count)))
        self.assertTrue(result["proof"] and result["evidence"])
        self.assertNotIn("verdict", result)
        self.assertEqual(check_budget(*args, maximum=str(count))["verdict"], "within")
        if count:
            self.assertEqual(check_budget(*args, maximum=count - 1)["verdict"], "exceeded")
        return result

    def unknown(self, args):
        result = describe(*args)
        self.assertFalse(result["complete"], result)
        self.assertIsNone(result["bounded"])
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["reasons"])
        self.assertNotIn("count", result)
        self.assertEqual(result["evidence"], [])
        self.assertEqual(check_budget(*args, maximum=0)["verdict"], "unknown")

    def test_shared_progress_proof_and_exact_hits(self):
        for text, count in (
            ("n=3\n@while n==3: n+=1@", 1), ("n=4\n@while n==3: n-=1@", 0),
            ("n=2\n@while 11!=n: n+=3@", 3), ("n=6\n@while n!=-2: n-=4@", 2),
            ("n=9\n@while 0<=n: n-=3@", 4), ("n=9\n@while 0<n: n-=3@", 3),
            ("n=2\n@while 9>n: n=3+n@", 3), ("@while False: pass@", 0),
        ):
            args = _python(text)
            old = loops.describe(*args)
            result = self.finite(args, count)
            self.assertEqual((result["proof"], result["evidence"]), (old["proof"], old["evidence"]))
            self.assertEqual(loops.describe(*args), old)

    def test_persistent_is_distinct_from_unknown(self):
        for args in (
            _python("n=0\n@while n!=3: n+=2@"), _python("n=7\n@while n>=1: n+=2@"),
            _python("@while True: pass@"), _java("@for(;;){}@"), _java("int n=2; @while(n<5) n+=0;@"),
        ):
            result = describe(*args)
            self.assertTrue(result["complete"], result)
            self.assertEqual(result["status"], "persistent")
            self.assertIs(result["bounded"], False)
            self.assertNotIn("count", result)
            self.assertEqual(check_budget(*args, maximum="9" * 78)["verdict"], "exceeded")
        self.unknown(_java("int n=0; @while(n!=3) n+=2;@"))
        self.unknown(_python("n=0\n@while n<4: n=3-n@"))

    def test_java_last_transition_and_fixed_domain(self):
        self.finite(_java("int n=2147483645; @while(n<2147483646) n+=2;@"), 1)
        self.finite(_java("@for(int n=7;n>=-2;n-=3){}@"), 4)
        self.finite(_java("int n=-2147483647; @while(n<2147483647) n++;@"), 4294967294)
        for text in ("int n=2147483645; @while(n<2147483646) n+=3;@",
                     "int n=2147483647; @while(n==2147483647) n++;@",
                     "int n=-2147483647; @while(n>=-2147483647) n-=2;@",
                     "long n=0; @while(n<4) n++;@", "int n=0; @while(n<4){n++;n--;}@"):
            self.unknown(_java(text))

    def test_large_counts_are_exact_decimal_strings(self):
        a = 9007199254740991
        result = self.finite(_python(f"n=-{a}\n@while n<={a}: n+=1@"), 18014398509481983)
        self.assertEqual(json.loads(json.dumps(result))["count"], "18014398509481983")
        n = 10 ** 76 - 1
        self.finite(_range(f"-{n}, {n}"), 2 * n)
        self.finite(_range(f"{n}, -{n}, -1"), 2 * n)
        self.unknown(_range(str(10 ** 76)))

    def test_range_endpoints_without_iteration(self):
        # Construct the excluded endpoint for an independently chosen length.
        for start in (-17, 0, 23):
            for step in (-7, -1, 1, 4):
                for length in (0, 1, 2, 7, 10 ** 32):
                    stop = start + step * length
                    self.finite(_range(f"{start}, {stop}, {step}"), length)
                    if abs(step) > 1 and length:
                        inner = stop + (1 if step < 0 else -1)
                        self.finite(_range(f"{start}, {inner}, {step}"), length)
        self.finite(_range("7, 3"), 0)
        self.finite(_range("-4"), 0)
        self.finite(_range("3, 7, -1"), 0)

    def test_range_sum_uses_local_integer_bindings(self):
        for op in ("+=", "-="):
            result = self.finite(_python(f"total=-2\n@for i in range(10,1,-2): total{op}i@\nreturn total"), 5)
            self.assertEqual(result["proof"], "builtin-range")
            self.assertEqual([e["role"] for e in result["evidence"]], ["loop", "range", "binding", "body"])
        for body in ("total=wide\n@for i in range(3): total+=i@", "total=0\n@for i in range(3): total*=i@",
                     "total=0\n@for i in range(3): total+=wide@", "i=0\n@for i in range(3): i+=i@",
                     "total=0\n@for i in range(3): total+=i@\nreturn wide"):
            self.unknown(_python(body, "wide"))

    def test_range_shadowing_dynamic_arguments_and_control(self):
        for args in ("", "0,10,0", "0,0,0", "True", "2.0", "limit", "2 + 1", "*items", "1,2,3,4"):
            self.unknown(_range(args))
        for body in ("@for range in range(3): pass@", "range=wide\n@for i in range(3): pass@",
                     "@for i in range(3): pass@\nrange=wide", "@for i in wide.range(3): pass@",
                     "@for i in range(3): pass\nelse: pass@", "@for i in range(3): break@",
                     "@for i in range(3): return@", "@for i in range(3): continue@",
                     "@for i in range(3):\n    if wide: pass@", "return\n@for i in range(3): pass@"):
            self.unknown(_python(body, "wide"))
        self.unknown(_python("@for i in range(5): pass@", "range"))
        self.unknown(_python("@for i in range(5): pass@", "ｒａｎｇｅ"))
        self.unknown(_marked("def range():\n    @for i in range(3): pass@\n"))
        self.unknown(_marked("range=None\ndef layout():\n    @for i in range(3): pass@\n"))

    def test_threshold_is_explicit_inclusive_and_bounded(self):
        args = _range("5")
        with self.assertRaises(TypeError):
            check_budget(*args)
        for limit in (-1, 1.5, True, False, None, "", "05", "5 ", "+5", "٥", "9" * 79, 10 ** 78):
            with self.assertRaises(ValueError):
                check_budget(*args, maximum=limit)
        result = check_budget(*args, maximum="5")
        self.assertEqual(result.pop("verdict"), "within")
        self.assertEqual(result, describe(*args))
        self.assertEqual(check_budget(*args, maximum="4")["verdict"], "exceeded")
        self.assertEqual(check_budget(*args, maximum=10 ** 78 - 1)["verdict"], "within")

    def test_innermost_selection_and_ambiguous_unit(self):
        self.finite(_python("for i in range(3):\n    @while False: pass@"), 0)
        args = _python("for i in range(9): @pass@")
        self.finite(args, 9)
        flow, file, _, unit = args
        self.finite((flow, file, unit.node, unit), 9)
        flow, file, _, unit = _python("while False: pass\n@while True: pass@")
        self.unknown((flow, file, unit.node, unit))
        self.unknown(_python("@seed=3@\nwhile seed<9: seed+=1"))

    def test_snapshot_identity_and_no_extra_literal_text(self):
        file = "grid.py"
        source = "def grid():\n    # 行\n    for hidden in range(7139713): pass\n"
        view = Inspector({file: source})
        start = source.encode().index(b"for ")
        end = len(source.strip().encode())
        args = _select(view, file, start, end)
        result = self.finite(args, 7139713)
        self.assertEqual(result["evidence"][0]["byteOffset"], dict(start=start, end=end))
        redacted = json.dumps({k: v for k, v in result.items() if k != "count"})
        for hidden in ("7139713", "hidden", file):
            self.assertNotIn(hidden, redacted)
        revised = _select(view.updated({file: source.replace("7139713", "7139714")}), file, start, end)
        self.finite(revised, 7139714)
        self.unknown((revised[0], *args[1:]))
        self.finite(args, 7139713)


if __name__ == "__main__":
    unittest.main()
