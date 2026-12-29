"""Hand-labelled argument mappings, boundaries and independent source validation."""
from importlib import import_module
import unittest

from tree_sitter import Language, Parser

from evaluation.quality.caller_oracle import (
    Edge, corpus, examples, fingerprint, reported_edges, score,
)


def example(name, ext="py"):
    return next(c for c in examples(ext) if c.scenario == name)


def arguments(c):
    return [(e.index, c.sources[e.caller].encode()[slice(*e.argument)]) for e in c.upstream.positive]


class CallerOracleTests(unittest.TestCase):
    def test_frozen_inputs_routes_and_boundaries(self):
        cases = corpus()
        self.assertEqual(fingerprint(cases),
                         "40f5a5edc015ae9b745d36db9475e73235a9c0d795acf0331c0f34456f55a562")
        self.assertEqual(len(cases), 149)
        self.assertEqual(sum(bool(c.boundary) for c in cases), 40)
        for task, totals in (("sites", [154, 7, 10]), ("positional", [308, 14, 20]),
                             ("upstream", [234, 208, 20])):
            labels = [getattr(c, task) for c in cases]
            self.assertEqual([sum(len(getattr(row, key)) for row in labels)
                              for key in ("positive", "negative", "uncertain")], totals)
            for row in labels:
                items = row.positive + row.negative + row.uncertain
                self.assertEqual(len(set(items)), len(items))

    def test_source_and_spans_parse_without_executing_fixtures(self):
        parsers = {}
        aliases = {"rs": "rust", "js": "javascript", "ts": "typescript",
                   "tsx": "typescript", "ets": "arkts", "py": "python"}
        for c in corpus():
            with self.subTest(scenario=c.scenario, extension=c.extension):
                ext = c.extension
                if ext not in parsers:
                    module = import_module("tree_sitter_" + aliases.get(ext, ext))
                    name = {"ts": "language_typescript", "tsx": "language_tsx"}.get(ext, "language")
                    parsers[ext] = Parser(Language(getattr(module, name)()))
                trees = {f: parsers[ext].parse(text.encode()).root_node for f, text in c.sources.items()}
                self.assertFalse(any(root.has_error for root in trees.values()))
                locations = [(c.file, c.seed), *c.sites.positive, *c.sites.negative, *c.sites.uncertain]
                for edge in (*c.upstream.positive, *c.upstream.negative, *c.upstream.uncertain):
                    locations.extend(((edge.caller, edge.argument), (edge.callee, edge.declaration)))
                for file, span in locations:
                    node = trees[file].descendant_for_byte_range(*span)
                    self.assertEqual(node.byte_range, span)

    def test_reordered_positions_and_local_copies(self):
        self.assertEqual(arguments(example("swap")), [(1, b"left"), (0, b"9")])
        self.assertEqual(arguments(example("three_calls", "go")),
                         [(0, b"width"), (1, b"top"), (0, b"10")])
        self.assertEqual(arguments(example("constant_stop")), [(1, b"3")])
        self.assertEqual(arguments(example("join_operands", "java")),
                         [(0, b"left + right"), (0, b"9"), (1, b"6")])

    def test_repeated_argument_occurrences_and_shared_ancestor(self):
        c = example("shared_upstream", "ts")
        self.assertEqual(arguments(c), [(0, b"right"), (1, b"right"), (1, b"6")])
        self.assertNotEqual(c.upstream.positive[0].argument, c.upstream.positive[1].argument)
        self.assertEqual(len(c.upstream.positive), 3)

    def test_other_owner_and_dynamic_target_do_not_share_a_label(self):
        known = example("same_name", "java")
        self.assertEqual(known.sites.negative[0][0], "Spare.java")
        confirmed, = known.upstream.positive
        self.assertEqual((confirmed.caller, confirmed.callee), ("View.java", "Sheet.java"))
        dynamic = example("dynamic_and_direct", "go")
        scores = score(dynamic.upstream, {*dynamic.upstream.positive, dynamic.upstream.uncertain[0]})
        self.assertEqual((scores["tp"], scores["fp"], scores["uncertainClaims"]), (1, 0, 1))
        self.assertEqual(scores["exactWithPositive"], 0)

    def test_open_cases_cannot_score_as_vacuously_exact(self):
        for name in ("no_caller", "dynamic_only"):
            c = example(name)
            self.assertTrue(c.boundary)
            self.assertEqual(score(c.upstream, set())["exactWithPositive"], 0)
        for name in ("open_chain", "recursion"):
            c = example(name)
            self.assertTrue(c.boundary)
            self.assertTrue(c.upstream.positive)
            self.assertEqual(score(c.upstream, set())["missingKnown"], len(c.upstream.positive))

    def test_output_identity_includes_both_files_declaration_index_and_argument(self):
        offset = {"start": 2, "end": 9}
        row = {"callerFile": "View.py", "calleeFile": "Sheet.py", "calleeByteOffset": offset,
               "parameterIndex": 0, "argumentByteOffset": {"start": 12, "end": 14}}
        report = {"scope": "snapshot-direct", "edges": [row, row, dict(row, parameterIndex=1)]}
        self.assertEqual(reported_edges(report),
                         {Edge("View.py", "Sheet.py", (2, 9), i, (12, 14)) for i in (0, 1)})
        with self.assertRaises(ValueError):
            reported_edges(dict(report, scope="global"))


if __name__ == "__main__":
    unittest.main()
