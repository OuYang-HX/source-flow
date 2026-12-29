"""Closed-domain controls and strict, label-blind prediction projection."""
from importlib import import_module
from collections import Counter
import unittest

from tree_sitter import Language, Parser

from evaluation.quality.guard_oracle import (
    Problem, compare, corpus, enumerate_domain, fingerprint, grade, problem, project,
)


class GuardOracleTests(unittest.TestCase):
    def test_frozen_sources_positions_and_all_witness_counts(self):
        cases = corpus()
        self.assertEqual(fingerprint(cases),
                         "54b95319f670aaf33d12bd47a9a6a4bef1e264087738f61619f65988643ed2b9")
        self.assertEqual(len({(c.file, c.source, c.seed) for c in cases}), 420)
        self.assertEqual(Counter(c.truth.verdict for c in cases),
                         {"always-true": 156, "always-false": 132, "mixed": 108, "unreachable": 24})
        self.assertEqual(sum(c.truth.yes + c.truth.no + c.truth.skipped for c in cases), 4956)

    def test_every_condition_is_an_exact_source_node(self):
        aliases = {"rs": "rust", "js": "javascript", "ts": "typescript", "py": "python"}
        parsers = {}
        for c in corpus():
            with self.subTest(file=c.file, family=c.family):
                ext = c.file.split(".")[-1]
                if ext not in parsers:
                    module = import_module("tree_sitter_" + aliases.get(ext, ext))
                    name = "language_typescript" if ext == "ts" else "language"
                    parsers[ext] = Parser(Language(getattr(module, name)()))
                tree = parsers[ext].parse(c.source.encode()).root_node
                self.assertFalse(tree.has_error)
                self.assertEqual(tree.descendant_for_byte_range(*c.seed).byte_range, c.seed)

    def test_short_circuit_avoids_invalid_division(self):
        quotient = ("==", ("/", "x", "x"), 1)
        safe = problem("test", "x", (), ("or", ("==", "x", 0), quotient))
        unsafe = problem("test", "x", (), quotient)
        self.assertEqual(enumerate_domain(safe).verdict, "always-true")
        self.assertEqual(enumerate_domain(unsafe).verdict, "unscored")
        self.assertEqual(enumerate_domain(safe, limit=3).verdict, "unscored")
        self.assertEqual(grade("unscored", "always-true"), "unscored")

    def test_empty_and_mixed_are_not_constant(self):
        dead = Problem("test", ("wide",), (("stop", "wide"), ("stop", ("==", "wide", False))),
                       ("==", 1, 1))
        result = enumerate_domain(dead)
        self.assertEqual((result.verdict, result.yes, result.no, result.skipped),
                         ("unreachable", 0, 0, 2))
        varied = problem("test", "x", (), ("<", "x", 0))
        result = enumerate_domain(varied)
        self.assertEqual((result.verdict, result.yes, result.no), ("mixed", 1, 3))
        self.assertEqual(grade("mixed", "unknown"), "unknown")
        self.assertEqual(grade("unreachable", "always-false"), "wrong")

    def test_candidate_values_and_possible_paths_are_not_witnesses(self):
        def predict(fact, prefix="", **kwargs):
            source = prefix + "x == x"
            seed = (len(prefix), len(source))
            answer = {"byteOffset": dict(zip(("start", "end"), seed)),
                      "facts": {fact: dict(complete=True, reasons=[], **kwargs)}}
            return project(fact, answer, source, seed)[0]
        self.assertEqual(predict("state", value=[False, True]), "unknown")
        self.assertEqual(predict("state", value=True), "always-true")
        self.assertEqual(predict("state", "if b: return 2\n", value=True), "unknown")
        self.assertEqual(predict("relations", "if b: return 2\n", mayReach=True, value=True), "unknown")
        self.assertEqual(predict("constraints", kind="boolean"), "unknown")
        self.assertEqual(predict("reachability", mayReach=True), "unknown")
        self.assertEqual(predict("reachability", mayReach=False), "unreachable")

    def test_guard_output_position_and_completion(self):
        offset = {"start": 0, "end": 6}
        row = {"complete": True, "reasons": [], "verdict": "mixed", "byteOffset": offset}
        answer = {"byteOffset": offset, "facts": {"guards": row}}
        self.assertEqual(project("guards", answer, "x == y", (0, 6))[0], "mixed")
        row.update(verdict="unknown")
        with self.assertRaises(ValueError):
            project("guards", answer, "x == y", (0, 6))
        row.update(complete=False, reasons=["budget"])
        self.assertEqual(project("guards", answer, "x == y", (0, 6))[0], "unknown")
        row.update(byteOffset={"start": 0, "end": 1})
        with self.assertRaises(ValueError):
            project("guards", answer, "x == y", (0, 6))

    def test_regression_accounting_rejects_changed_inputs(self):
        row = dict(family="test", file="p.py", seed=[0, 6], truth={"verdict": "always-true"},
                   grade="correct", prediction="always-true")
        before = dict(fact="state", sha256="same", policy=1, queries=[row])
        after = dict(before, queries=[dict(row, grade="wrong", prediction="always-false")])
        result = compare(before, after)
        self.assertEqual(result["delta"]["lost"], 1)
        self.assertEqual(result["delta"]["newWrong"], 1)
        self.assertEqual(result["changedQueryIndices"], [0])
        with self.assertRaises(ValueError):
            compare(before, dict(after, policy=2))
        with self.assertRaises(ValueError):
            compare(before, dict(after, queries=[dict(row, seed=[1, 6])]))


if __name__ == "__main__":
    unittest.main()
