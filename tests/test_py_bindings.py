"""Source-only checks of Python lexical read facts and their limits."""
import json
import unittest
from collections import Counter

from tree_sitter import Language, Parser
import tree_sitter_python

from evaluation.quality.py_bindings import corpus, evaluate, fingerprint
from jstring.py_bindings import PythonBindings


def parse(source):
    parser = Parser(Language(tree_sitter_python.language()))
    return parser.parse(source.encode()).root_node


def select(source, **options):
    prefix, rest = source.split("§")
    root = parse(prefix + rest)
    start = len(prefix.encode())
    token = root.descendant_for_byte_range(start, start + 1)
    return PythonBindings("Page.py", root, **options), token


def result(source, **options):
    query, token = select(source, **options)
    return query.describe(token)


class PythonBindingTests(unittest.TestCase):
    def test_frozen_classroom_inputs_and_protected_cases(self):
        cases = corpus()
        self.assertEqual(fingerprint(cases),
                         "d52aadb0b5cc67d9d81f4117cfdbf09e574f0c7c3cb75abab43bb644b39987c4")
        self.assertEqual(Counter(c.expected for c in cases),
                         dict(assigned=85, missing=58, mixed=15, unknown=92))
        self.assertEqual(evaluate()["scores"], dict(correct=158, abstained=92))

    def test_evidence_distinguishes_future_declaration_and_read(self):
        answer = result("def paint():\n    return §标签\n    标签 = 1")
        self.assertEqual(answer["status"], "missing")
        self.assertEqual(answer["scope"], "function")
        binding, read = answer["evidence"]
        self.assertEqual((binding["role"], binding["line"]), ("lexical-binding", 3))
        self.assertEqual((read["role"], read["line"]), ("read", 2))
        self.assertEqual(read["byteOffset"], answer["byteOffset"])
        self.assertNotIn("标签", json.dumps(answer, ensure_ascii=False))

    def test_module_requires_explicit_default_namespace_assumptions(self):
        source = "unit = §origin\norigin = 3"
        self.assertEqual(result(source)["status"], "unknown")
        explicit = result(source, standard_module=True)
        self.assertEqual(explicit["status"], "missing")
        self.assertEqual(explicit["scope"], "module")
        self.assertIn("Python", str(explicit["assumptions"]))
        self.assertEqual(result("unit = §sum\nsum = 5", standard_module=True)["status"], "unknown")
        self.assertEqual(result("def row():\n    return §sum\n    sum = 5")["status"], "missing")

    def test_precise_read_positions_and_early_failure(self):
        self.assertEqual(result("def f(tile):\n    return §tile.position")["status"], "assigned")
        self.assertEqual(result("def f(tile):\n    return tile.§position")["status"], "unknown")
        self.assertEqual(result("def f():\n    tile = tile + 1\n    return §tile")["status"], "unknown")
        self.assertEqual(result("def f():\n    del tile\n    return §tile")["status"], "unknown")
        self.assertEqual(result("def f(tile):\n    §tile += 1")["status"], "assigned")

    def test_nested_scopes_and_literal_guards(self):
        self.assertEqual(result("class Page:\n    def f(self, _row):\n        return §_row")["status"],
                         "assigned")
        self.assertEqual(result("def f(tile):\n    def g():\n        return §tile")["status"], "unknown")
        self.assertEqual(result("def f():\n    if not True: tile = 3\n    return §tile")["status"],
                         "missing")
        self.assertEqual(result("def f():\n    if 1: tile = 3\n    return §tile")["status"], "assigned")

    def test_exception_cleanup_and_loop_exit(self):
        after = result("def f(draw, label):\n    try: draw()\n    except ValueError as label: pass\n"
                       "    return §label")
        self.assertEqual(after["status"], "mixed")
        self.assertIn("exception-cleanup", [item["role"] for item in after["evidence"]])
        self.assertEqual(result("def f():\n    for tile in []: pass\n    return §tile")["status"],
                         "missing")
        self.assertEqual(result("def f():\n    for tile in [1, 2]: pass\n    return §tile")["status"],
                         "assigned")

    def test_snapshot_identity_limits_and_isolation(self):
        source = "def f(width):\n    return §width"
        query, node = select(source)
        other, other_node = select(source)
        first = query.describe(node)
        first["evidence"].clear()
        self.assertEqual(query.describe(node), other.describe(other_node))
        self.assertTrue(query.describe(node)["evidence"])
        self.assertEqual(query.describe(other_node)["status"], "unknown")
        self.assertEqual(result(source, max_nodes=3)["status"], "unknown")
        many = "def f(width):\n" + "    width = 2\n" * 40 + "    return §width"
        limited = result(many)
        self.assertFalse(limited["complete"])
        self.assertEqual(limited["evidence"], [])
        self.assertIn("limit", str(limited["reasons"]))

    def test_rejects_non_identifiers_and_incomplete_input(self):
        root = parse("def row(x):\n    return x")
        self.assertEqual(PythonBindings("Page.py", root).describe(root)["status"], "unknown")
        self.assertEqual(result("def f(x):\n    return §x +")["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
