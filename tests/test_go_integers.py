"""Static, offline Go integer tests. Never compile or execute the snippets."""
import json
from hashlib import sha256
from types import SimpleNamespace
import unittest

from evaluation.quality.go_integers import CORPUS_HASH, FILE, corpus, evaluate, inventory
from jstring import Inspector
from jstring.go_integers import describe
from jstring.structure import enclosing


def source(text):
    prefix, selected, suffix = ("package ui\n// 尺寸\n" + text).split("@")
    start = len(prefix.encode())
    return prefix + selected + suffix + "\n", (start, start + len(selected.encode()))


def inspect(view, span):
    node = view.evaluator.exact_node(FILE, *span)
    unit = view._unit(enclosing(node), "go")
    return describe(SimpleNamespace(ev=view.evaluator), FILE, node, unit)


def query(text, extra=None):
    code, span = source(text)
    return inspect(Inspector({FILE: code, **(extra or {})}), span)


class GoIntegerTests(unittest.TestCase):
    def test_frozen_positions_and_reference_contract(self):
        cases = corpus()
        self.assertEqual(sha256(inventory(cases).encode()).hexdigest(), CORPUS_HASH)
        self.assertEqual(len(cases), 63)
        self.assertEqual(evaluate(cases, "candidate")["totals"], dict(exact=44, abstained=19))

    def test_package_declaration_refresh_and_detached_evidence(self):
        code, span = source("func scale(p Unit) Unit { return @p << 14@ }")
        files = {FILE: code, "Unit.go": "package ui\ntype Unit uint8\n"}
        first = Inspector(files)
        small = inspect(first, span)
        self.assertEqual(small["atLeastWidth"], "all")
        self.assertIn("Unit.go", {row["file"] for row in small["evidence"]})
        refreshed = {**files, "Unit.go": "package ui\ntype Unit = int16\n"}
        second = first.updated(refreshed)
        large = inspect(second, span)
        self.assertEqual(large["atLeastWidth"], "none")
        self.assertEqual(large, inspect(Inspector(refreshed), span))
        small["evidence"][0]["byteOffset"]["start"] = -1
        self.assertGreaterEqual(inspect(first, span)["evidence"][0]["byteOffset"]["start"], 0)
        self.assertFalse(inspect(second.updated({FILE: code}), span)["complete"])

    def test_ordered_argument_and_named_result_contexts(self):
        result = query("func scale(k uint8) uint16 { return pair(3, @1 << k@) }",
                       {"Other.go": "package ui\nfunc pair(i int8, j uint16) uint16 { return j }"})
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["operand"]["bits"], 16)
        self.assertIn("Other.go", {row["file"] for row in result["evidence"]})
        result = query("func scale(k uint8) (height int32) { return (@3 << k@) }")
        self.assertEqual(result["operand"], {"type": "int32", "bits": 32})

    def test_concrete_counts_and_architecture_independent_arithmetic(self):
        for body, n in (("const a, b = 7, 9; _ = a; return @v >> b@", 9),
                        ("var a, b uint8 = 3, 5; _ = b; return @v >> a@", 3),
                        ("const n = (9 * 7) / 4; return @v << n@", 15),
                        ("const n = 1 << 4; return @v >> n@", 16),
                        ("return @v >> ^byte(239)@", 16),
                        ("return @v << uint64(0xffff_ffff_ffff_ffff)@", str(2**64 - 1))):
            with self.subTest(body=body):
                result = query("func scale(v int16) int16 { " + body + " }")
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["count"]["values"], [n])
                self.assertEqual(result["effectiveCount"], result["count"])
                self.assertEqual(result, json.loads(json.dumps(result)))

    def test_dynamic_count_is_never_inferred_from_a_stale_initializer(self):
        text = "func row(v uint16, flag bool) uint16 { n := 2; if flag { n = 22 }; return @v << n@ }"
        self.assertFalse(query(text)["complete"])
        source_ = "func row(v uint8, n int64) uint8 { @v <<= n@; return v }"
        answer = query(source_)
        self.assertEqual(answer["count"]["intervals"], [dict(lower=str(-2**63), upper=str(2**63 - 1))])
        self.assertEqual(answer["behavior"], dict(negative="panic", atLeastWidth="defined"))
        self.assertNotIn("effectiveCount", answer)

    def test_scope_and_unsupported_operands_are_conservative(self):
        for text in (
            "type uint8 uint16\nfunc row(v uint8) uint8 { return @v >> 12@ }",
            "func row[T ~uint8](v T) T { return @v >> 9@ }",
            "type X uint8\ntype Y uint8\nfunc row(x X, y Y) X { return @(x + y) >> 2@ }",
            "func row(a []uint8) { @a[0] >>= 1@ }",
            "func row(x uint8) uint8 { return @x >> (1 / 0)@ }",
            "func row(v uint16) uint16 { return @v << 4294967296@ }",
            "func row(x uint8) uint8 { return @x + 2@ }",
        ):
            with self.subTest(text=text):
                answer = query(text)
                self.assertFalse(answer["complete"])
                self.assertTrue(answer["reasons"])
                self.assertEqual(answer["outside"], "unknown")
        valid = "func row(v uint8) uint8 { return @v >> 3@ }"
        self.assertFalse(query(valid, {"Bad.go": "package ui\ntype Missing ("})["complete"])
        self.assertTrue(query(valid, {"other/Unit.go": "package ui\ntype uint8 int32"})["complete"])

    def test_limits_and_foreign_nodes_fail_closed(self):
        aliases = "".join(f"type Col{i} Col{i+1}\n" for i in range(30)) + "type Col30 uint16\n"
        result = query(aliases + "func row(v Col0) Col0 { return @v >> 4@ }")
        self.assertFalse(result["complete"])
        self.assertIn("limit", result["reasons"][0])
        self.assertLessEqual(len(result["evidence"]), 64)
        self.assertFalse(query("func row() uint8 { return @uint8(0) << 1000000@ }")["complete"])
        code, span = source("func row(x uint8) uint8 { return @x << 7@ }")
        a, b = (Inspector({FILE: code}) for _ in range(2))
        node = a.evaluator.exact_node(FILE, *span)
        other = b.evaluator.exact_node(FILE, *span)
        result = describe(SimpleNamespace(ev=a.evaluator), FILE, other, a._unit(enclosing(node), "go"))
        self.assertFalse(result["complete"])


if __name__ == "__main__":
    unittest.main()
