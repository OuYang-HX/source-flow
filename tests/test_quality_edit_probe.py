"""Offline fixture, equivalence and timing controls. No analyzed code is executed."""
import json
import unittest
from copy import deepcopy
from importlib import import_module
from unittest.mock import patch

from tree_sitter import Language, Parser

from evaluation.quality import edit_probe as probe


def offset(span):
    return dict(start=span[0], end=span[1])


def response(fact, point, **evidence):
    file, a, b = point.location(fact)
    row = dict(complete=True, reasons=[], byteOffset=offset((a, b)), **evidence)
    return dict(file=file, byteOffset=offset((a, b)), facts={fact: row})


class EditProbeTests(unittest.TestCase):
    def test_frozen_denominators_and_small_edits(self):
        data = probe.inventory()
        self.assertEqual(probe._digest(data), probe.INVENTORY_HASH)
        self.assertEqual(len(data["versions"]), 63)
        for i in range(0, len(data["versions"]), 7):
            group = data["versions"][i:i+7]
            self.assertEqual([len(row["changed"]) for row in group[1:]], [0, 1, 1, 1, 1, 4])
            self.assertEqual(group[0]["sources"], group[-1]["sources"])
            self.assertTrue(all(len(row["points"]) == 4 for row in group))
        self.assertEqual(probe.ROUNDS * len(probe.LANGUAGES) * len(probe.SIZES) * 6, 216)

    def test_exact_nodes_and_expected_cross_file_effects(self):
        for ext, module in (("java", "java"), ("py", "python"), ("js", "javascript")):
            parser = Parser(Language(import_module("tree_sitter_" + module).language()))
            cases = [probe.snapshot(ext, 8, version) for version in probe.VERSIONS]
            self.assertEqual([c.points[0].calls[0].result for c in cases], [21, 21, 21, 71, 69, 69, 21])
            self.assertEqual([c.points[0].calls[1].result for c in cases], [42, 42, 42, 42, 38, 38, 42])
            for c in cases:
                roots = {name: parser.parse(src.encode()).root_node for name, src in c.files.items()}
                self.assertFalse(any(root.has_error for root in roots.values()))

                def exact(file, span, choices):
                    node = roots[file].descendant_for_byte_range(*span)
                    self.assertEqual(node.byte_range, span)
                    self.assertIn(node.type, choices)

                for p in c.points:
                    exact(p.file, p.function, {"method_declaration", "function_definition", "function_declaration"})
                    exact(p.file, p.read, {"identifier"})
                    for call in p.calls:
                        exact(call.file, call.guard, {"binary_expression", "comparison_operator"})
                        exact(call.file, call.span, {"method_invocation", "call", "call_expression"})
                        exact(call.file, call.arguments[0], {"identifier"})
                        exact(call.file, call.arguments[1], {"integer", "decimal_integer_literal", "number"})

    def test_semantics_are_checked_independently_of_equivalence(self):
        point = probe.snapshot("js", 32, "base").points[0]
        state = response("state", point, value=2)
        self.assertEqual(probe.project(state, "state", point), "exact")
        state["facts"]["state"]["value"] = True
        self.assertEqual(probe.project(state, "state", point), "wrong")
        guard = response("guards", point, verdict="always-false")
        self.assertEqual(probe.project(guard, "guards", point), "exact")
        guard["facts"]["guards"]["reasons"] = ["assumption"]
        self.assertEqual(probe.project(guard, "guards", point), "unknown")
        guard["byteOffset"]["start"] += 1
        self.assertEqual(probe.project(guard, "guards", point), "misaligned")
        edges = [dict(callerFile=c.file, calleeFile=point.file, parameterIndex=i,
                      calleeByteOffset=offset(point.function), argumentByteOffset=offset(span))
                 for c in point.calls for i, span in enumerate(c.arguments)]
        callers = response("callers", point, scope="snapshot-direct", edges=edges)
        self.assertEqual(probe.project(callers, "callers", point), "exact")
        edges.pop()
        self.assertEqual(probe.project(callers, "callers", point), "wrong")
        rows = [dict(complete=True, reasons=[], mayReach=True, value=c.result,
                     calls=[dict(file=c.file, byteOffset=offset(c.span))]) for c in point.calls]
        contexts = response("contexts", point, scope="snapshot-direct", contexts=rows)
        self.assertEqual(probe.project(contexts, "contexts", point), "exact")
        rows[0]["value"] = rows[1]["value"]
        self.assertEqual(probe.project(contexts, "contexts", point), "wrong")

    def test_history_checks_detect_mutation_and_preserve_failures(self):
        class Broken:
            def __init__(self, files):
                self.changed = False

            def updated(self, files):
                self.changed = True
                return Broken(files)

            def at(self, file, a, b, facts):
                return dict(file=file, byteOffset=offset((a, b)), changed=self.changed,
                            facts={facts: dict(complete=False, reasons=["no evidence"])})

        with patch.multiple(probe, ROUNDS=1, LANGUAGES=("py",), SIZES=(8,)):
            report = probe.run("state", Broken)
        self.assertEqual(report["counts"]["pair"], 24)
        self.assertEqual(report["counts"]["previousFailed"], 24)
        self.assertEqual(report["counts"]["historyFailed"], 24)
        self.assertEqual(report["semantic"]["cold"], {"unknown": 24})
        self.assertEqual(report["timings"]["all"]["cold"]["total"]["count"], 6)
        saved = json.loads(json.dumps(report))
        later = deepcopy(saved)
        later["samples"][0]["hashes"]["cold"][0] = "changed"
        self.assertEqual(len(probe.compare_runs(saved, later)), 1)
        later["samples"].reverse()
        with self.assertRaises(ValueError):
            probe.compare_runs(saved, later)

    def test_failed_timing_pairs_are_not_counted_as_success(self):
        class Failing:
            def __init__(self, files):
                raise RuntimeError("construction failed")
        with patch.multiple(probe, ROUNDS=1, LANGUAGES=("py",), SIZES=(8,)):
            report = probe.run("state", Failing)
        self.assertEqual(report["counts"]["pairFailed"], 24)
        self.assertEqual(report["timings"]["all"]["cold"], {})
        self.assertTrue(report["diagnostics"])


if __name__ == "__main__":
    unittest.main()
