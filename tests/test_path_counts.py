"""Structural paths and explicit teaching limits. Fixtures stay as text."""
import json
import unittest

from evaluation.quality.path_counts import cases, run
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.path_counts import PathContract, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _selected(source, ext="js"):
    before, target, after = source.split("@")
    file = "sheet." + ext
    view = Inspector({file: before + target + after})
    ev = view.evaluator
    node = ev.exact_node(file, len(before.encode()), len((before + target).encode()))
    assert node, ev.source_error(file)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


class PathCountTests(unittest.TestCase):
    def check(self, args, returns, falls):
        flow, file, node, unit = args
        before = json.dumps(unit.cfg.describe(node), sort_keys=True)
        result = describe(*args)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["kind"], "structural-path-count")
        self.assertEqual(result["reasons"], [])
        self.assertNotIn("comparison", result)
        self.assertEqual(result["byteOffset"], dict(start=node.start_byte, end=node.end_byte))
        total = returns + falls
        self.assertEqual((result["count"], result["returns"], result["fallthrough"]),
                         (str(total), str(returns), str(falls)))
        for value, label in [(0, "over-limit"), (str(total - 1), "over-limit"),
                             (total, "within-limit"), ("9" * 78, "within-limit")]:
            checked = describe(*args, contract=PathContract(file, node, value))
            self.assertEqual(checked, dict(result, comparison=label))
        self.assertEqual(before, json.dumps(unit.cfg.describe(node), sort_keys=True))

    def unknown(self, args, contract=None):
        result = describe(*args, contract=contract)
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        self.assertFalse({"count", "returns", "fallthrough"} & result.keys())
        if contract is not None:
            self.assertEqual(result["comparison"], "unknown")
        else:
            self.assertNotIn("comparison", result)

    def test_parallel_edges_and_atomic_conditions(self):
        self.check(_selected("// 画布\r\n@function f(a,b) { if (a && b) {} else {} return; }@\n"), 2, 0)
        self.check(_selected("@function f(a) { if (a) {} if (a) {} if (false) {} }@\n"), 0, 8)
        self.check(_selected("class Sheet { @void f(boolean a) { if(a){} if(a) return; }@ }", "java"), 2, 2)

    def test_early_exits_keep_only_structurally_reachable_prefixes(self):
        self.check(_selected("@def f(a,b):\n    if a: return 1\n    if b: return 2\n    return 3@\n", "py"), 3, 0)
        self.check(_selected("@def f(a):\n    return 1\n    if a: return 2@\n", "py"), 1, 0)
        self.check(_selected("@function f(a: boolean) { if(a) return; if(a) { let n=1; } }@\n", "ts"), 1, 2)

    def test_requires_exact_tree_and_explicit_limit(self):
        src = "@function f() {}@\n"
        args = _selected(src)
        other = _selected(src)
        self.check(args, 0, 1)
        for value in [True, -1, 1.0, "", "00", " 1", "2\n", "２", "1" * 79, 10 ** 78, None]:
            self.unknown(args, PathContract(args[1], args[2], value))
        self.unknown(args, PathContract("other.js", args[2], 1))
        self.unknown(args, PathContract(args[1], other[2], 1))
        self.unknown(args, {"maximum": 1})
        self.unknown((other[0], *args[1:]))
        self.unknown((*args[:3], other[3]))
        self.unknown(_selected("function f(a) { @if(a) {}@ }"))
        self.unknown(_selected("@int f(void) { return 0; }@\n", "c"))

    def test_hidden_control_and_nonordinary_units(self):
        for source, ext in (
            ("@function f() { const pick = () => 1; }@\n", "js"),
            ("@async function f() { return 1; }@\n", "js"),
            ("@def f(a):\n    return 1\n    while a: pass@\n", "py"),
            ("abstract class S { @abstract void f();@ }", "java"),
            ("@def f(a):\n    if a: raise ValueError@\n", "py"),
            ("@function f(a) { if(a) throw null; }@\n", "js"),
        ):
            args = _selected(source, ext)
            self.unknown(args)
            self.unknown(args, PathContract(args[1], args[2], 99))

    def test_count_ceiling_and_graph_budget(self):
        def repeated(n):
            return _selected("@function f(a) {" + "if(a){}" * n + "}@\n")
        self.check(repeated(254), 0, 2 ** 254)
        self.unknown(repeated(255))

    def test_fixed_protocol(self):
        report = run("measure", list(cases()))
        self.assertEqual(report["oracleSha256"], "127aceb423d7da3212ef5d670496e7722eec975b8d76b8c08631a68cc6653413")
        self.assertEqual(report["scores"]["known"], {"sites": 112, "correct": 112})
        self.assertEqual(report["scores"]["unknown"], {"sites": 60, "correct": 60})
        self.assertEqual(report["contracts"], {"over-limit": 112, "within-limit": 224,
                                                "unknown": 120, "correct": 456})


if __name__ == "__main__":
    unittest.main()
