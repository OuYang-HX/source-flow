"""Retain inert assertion snippets and exercise the source-only facts."""
from dataclasses import FrozenInstanceError, replace
import json
import unittest

from evaluation.quality import assertion_paths as protocol
from jstring import Inspector
from jstring.assertion_paths import AssertionContract, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(source, statement, ext="py"):
    file = "Studio." + ext
    view = Inspector({file: source})
    ev = view.evaluator
    begin = source.encode().rindex(statement.encode())
    node = ev.exact_node(file, begin, begin + len(statement.encode()))
    if node is None:
        raise AssertionError("expected an exact selection")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, view._unit(enclosing(node), ev.language_of(file))


def _contract(args, inputs):
    return AssertionContract(args[1], args[2], inputs)


class AssertionPathTests(unittest.TestCase):
    def unknown(self, result):
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        self.assertEqual(result["domain"], "unknown")
        self.assertIsNone(result["inputs"])
        self.assertIsNone(result["universe"])
        self.assertEqual(result["parameters"] + result["assumptions"], [])
        for name in ("enabled", "disabled"):
            mode = result[name]
            self.assertEqual(mode["verdict"], "unknown")
            self.assertEqual((mode["rows"], mode["counts"], mode["witnesses"]), ({}, {}, []))
            self.assertIsNone(mode["checked"])
            self.assertIsNone(mode["reached"])

    def test_earlier_failure_and_early_return_are_distinct(self):
        src = ("# 画板\ndef draw(dark: bool, tiny: bool):\n    assert dark\n"
               "    if tiny:\n        return\n    assert tiny == dark, 'shade'\n")
        args = _select(src, "assert tiny == dark, 'shade'")
        result = describe(*args)
        self.assertTrue(result["complete"], result)
        self.assertEqual((result["inputs"], result["universe"], result["line"]), (4, 4, 6))
        self.assertEqual(result["domain"], "all-boolean-inputs")
        self.assertEqual(result["byteOffset"]["start"], src.encode().index(b"assert tiny"))
        enabled, disabled = result["enabled"], result["disabled"]
        self.assertEqual((enabled["verdict"], enabled["checked"]), ("always-stop", 1))
        self.assertEqual(enabled["rows"]["earlierStop"], [0, 2])
        self.assertEqual(enabled["rows"]["returned"], [3])
        self.assertEqual(enabled["rows"]["stopped"], [1])
        self.assertEqual((disabled["checked"], disabled["reached"]), (0, 2))
        self.assertEqual(disabled["rows"]["skipped"], [0, 1])
        self.assertEqual(disabled["rows"]["returned"], [2, 3])
        self.assertIn("all actual arguments are built-in bool values", result["assumptions"])
        stop = enabled["witnesses"][0]
        self.assertEqual(stop["arguments"], [True, False])
        self.assertEqual([(s["kind"], s["value"]) for s in stop["path"]],
                         [("assert", True), ("condition", False), ("assert", False)])
        self.assertTrue(all(s["value"] is None for s in disabled["witnesses"][0]["path"] if s["kind"] == "assert"))
        for text in ("tiny", "dark", "shade"):
            self.assertNotIn(text, json.dumps(result))

    def test_correlated_inputs_and_reassignment(self):
        text = ('class Studio { static void draw(boolean dark, boolean tiny) { '
                'boolean cue = tiny; if (!dark) { cue = !cue; } assert cue == tiny : "tone"; } }')
        args = _select(text, 'assert cue == tiny : "tone";', "java")
        result = describe(*args)
        self.assertEqual(result["enabled"]["verdict"], "mixed")
        self.assertEqual(result["enabled"]["rows"]["passed"], [1, 3])
        self.assertEqual(result["enabled"]["rows"]["stopped"], [0, 2])
        failure = result["enabled"]["witnesses"][1]
        self.assertEqual([(s["kind"], s["value"]) for s in failure["path"]],
                         [("write", False), ("condition", True), ("write", True), ("assert", False)])
        subset = _contract(args, ((True, True), (True, False)))
        narrowed = describe(*args, contract=subset)
        self.assertEqual((narrowed["inputs"], narrowed["universe"]), (2, 4))
        self.assertEqual(narrowed["domain"], "explicit-boolean-inputs")
        self.assertEqual(narrowed["enabled"]["verdict"], "always-pass")
        self.assertEqual(narrowed["enabled"]["witnesses"][0]["arguments"], [True, False])
        self.assertNotIn("tone", json.dumps(result))

    def test_zero_parameters_and_nonarrival(self):
        for src, target, lang in (("def demo():\n    assert False\n", "assert False", "py"),
                                  ("class Art { void demo(){assert false;} }", "assert false;", "java")):
            args = _select(src, target, lang)
            for contract in (None, _contract(args, ((),))):
                result = describe(*args, contract=contract)
                self.assertEqual((result["universe"], result["inputs"]), (1, 1))
                self.assertEqual(result["enabled"]["rows"]["stopped"], [0])
                self.assertEqual(result["disabled"]["witnesses"][0]["arguments"], [])
            self.unknown(describe(*args, contract=_contract(args, ())))
        args = _select("def draw(a):\n    if a and not a:\n        assert a\n", "assert a")
        fact = describe(*args)
        for key in ("enabled", "disabled"):
            self.assertEqual(fact[key]["verdict"], "unreachable")
            self.assertEqual(fact[key]["rows"]["bypassed"], [0, 1])

    def test_nonrectangular_preconditions_and_eight_parameter_limit(self):
        args = _select("def draw(a, b, c, d, e, f, g, h):\n    assert a == h\n", "assert a == h")
        fact = describe(*args)
        self.assertEqual(fact["enabled"]["counts"]["passed"], 128)
        rows = ((True,) * 8, (False,) * 8)
        domain = describe(*args, contract=_contract(args, rows))
        self.assertEqual(domain["enabled"]["rows"]["passed"], [0, 255])
        self.assertEqual(domain["enabled"]["verdict"], "always-pass")
        oversized = _select("def draw(a, b, c, d, e, f, g, h, i):\n    assert a == h\n", "assert a == h")
        self.unknown(describe(*oversized))

    def test_contract_shape_and_independent_queries(self):
        text = "def draw(a):\n    assert a\n"
        args = _select(text, "assert a")
        other = _select(text, "assert a")
        req = _contract(args, ((True,),))
        with self.assertRaises(FrozenInstanceError):
            req.inputs = ()
        before = args[3].cfg.describe(args[2])
        self.assertFalse(before["complete"])
        for invalid in (replace(req, file="Other.py"), replace(req, node=other[2]), {}, False):
            self.unknown(describe(*args, contract=invalid))
        self.unknown(describe(*args[:3], other[3], contract=req))
        for rows in ((), ([True],), ((True, False),), ((False,), (False,)), ((1,),), ((None,),), [(True,)]):
            self.unknown(describe(*args, contract=_contract(args, rows)))
        narrowed = describe(*args, contract=req)
        narrowed["enabled"]["rows"]["passed"].clear()
        narrowed["disabled"]["witnesses"][0]["path"].clear()
        self.assertEqual(describe(*args, contract=req)["enabled"]["rows"]["passed"], [1])
        self.assertEqual(describe(*args)["enabled"]["verdict"], "mixed")
        self.assertEqual(args[3].cfg.describe(args[2]), before)
        self.assertFalse(args[3].ir.describe(args[2])["complete"])

    def test_opaque_or_effectful_even_if_not_evaluated(self):
        for arg in ("False and fill()", "a, fill()", "a, f'{a}'", "(a, False)", "a or 0",
                    "__debug__", "(a := True)", "a == missing"):
            site = "assert " + arg
            self.unknown(describe(*_select("def draw(a):\n    " + site, site)))
        for layout in ("def draw(a=False):\n    ", "def draw(a: int):\n    ", "def draw(a):\n    while a:\n        ",
                       "def draw(a):\n    assert False, fill()\n    ", "@ink\ndef draw(a):\n    "):
            self.unknown(describe(*_select(layout + "assert a", "assert a")))
        for body in ("try { assert a; } catch (AssertionError e) {}", "while (a) { assert a; }"):
            args = _select("class Art {void show(boolean a){" + body + "}}", "assert a;", "java")
            self.unknown(describe(*args))
        self.unknown(describe(*_select("class Art {void show(Boolean a){assert a;}}", "assert a;", "java")))

    def test_incomplete_evidence_keeps_both_modes_unknown(self):
        source = "def draw(a):\n    if a:\n        tone = True\n    assert tone\n"
        self.unknown(describe(*_select(source, "assert tone")))
        long = "def draw(a):\n" + "    a = not a\n" * 100 + "    assert a"
        self.unknown(describe(*_select(long, "assert a")))

    def test_frozen_oracle_and_counterexample_replay(self):
        q, labels = protocol.freeze()
        self.assertEqual((protocol.digest(q), protocol.digest(labels)), (protocol.INPUTS, protocol.LABELS))
        self.assertEqual(len(labels), 554)
        label = next(y for y in labels if y.get("enabled", {}).get("verdict") == "mixed")
        fact = json.loads(protocol.encode(dict(label, kind="assertion-paths", complete=True, reasons=[])))
        row = dict(fact=fact, repeat=fact)
        self.assertEqual(protocol._check(label, row), "correct")
        fact["enabled"]["witnesses"][1]["arguments"].clear()
        self.assertEqual(protocol._check(label, row), "wrong-enabled-witnesses")

    def test_python_definition_context(self):
        for header in ("def AssertionError(a):", "def show(a) -> arrange():", "def show(a) -> a:"):
            with self.subTest(header=header):
                self.unknown(describe(*_select(header + "\n    assert a", "assert a")))
        fact = describe(*_select("def show(a: bool) -> None:\n    assert a", "assert a"))
        self.assertEqual(fact["enabled"]["verdict"], "mixed")

    def test_java_declaration_context(self):
        for method in ("void show(final boolean a) { a = true; assert a; }",
                       "void show(boolean a) { if (a) { boolean a = true; assert a; } }",
                       "synchronized void show(boolean a) { assert a; }"):
            with self.subTest(header=method):
                self.unknown(describe(*_select("class Art { " + method + " }", "assert a;", "java")))
        src = ("final class Art { public static void show(final boolean a) {"
               " if (a) { boolean t = true; } else { boolean t = false; } assert a; } }")
        self.assertEqual(describe(*_select(src, "assert a;", "java"))["enabled"]["verdict"], "mixed")

    def test_skipped_operand_versus_unbound_in_disabled_scenario(self):
        prefix = "def show(a):\n    if a:\n        tone = True\n"
        args = _select(prefix + "    assert not a or tone", "assert not a or tone")
        self.assertEqual(describe(*args)["enabled"]["verdict"], "always-pass")
        # Earlier failure would exclude a=False in enabled mode only. The
        # disabled run can still attempt to evaluate an unbound branch test.
        args = _select(prefix + "    assert a\n    if tone:\n        assert tone", "assert tone")
        self.unknown(describe(*args))
        domain = describe(*args, contract=_contract(args, ((True,),)))
        self.assertEqual(domain["enabled"]["verdict"], "always-pass")
        self.assertEqual(domain["disabled"]["verdict"], "skipped")


if __name__ == "__main__":
    unittest.main()
