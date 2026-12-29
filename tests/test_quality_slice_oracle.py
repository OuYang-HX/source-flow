"""Source and score invariants for the independent slice reference."""
from importlib import import_module
import unittest

from tree_sitter import Language, Parser

from evaluation.quality.slice_oracle import counts, corpus, evaluate, fingerprint, observations, render


class SliceOracleTests(unittest.TestCase):
    def test_frozen_source_and_edges(self):
        programs = corpus()
        self.assertEqual(fingerprint(programs),
                         "25ab9b4aa6b1031e19587889b1849e02fbaaa1b229c6f1a4777de22c8c4611d1")
        self.assertEqual(len(programs), 196)
        self.assertEqual(sum(len(p.reads) for p in programs), 1110)
        self.assertEqual(sum(len(edges) for p in programs for edges in p.reads.values()), 1368)
        closures = [p.closure(seed) for p in programs for seed in p.reads]
        self.assertEqual(sum(len(uses) for uses, _ in closures), 2264)
        self.assertEqual(sum(len(defs) for _, defs in closures), 2442)

    def test_parses_and_labels_are_exact_utf8_tokens(self):
        parsers = {}
        aliases = {"rs": "rust", "js": "javascript", "ts": "typescript",
                   "tsx": "typescript", "ets": "arkts", "py": "python"}
        for p in corpus():
            with self.subTest(scenario=p.scenario, extension=p.extension):
                ext = p.extension
                if ext not in parsers:
                    module = import_module("tree_sitter_" + aliases.get(ext, ext))
                    name = {"ts": "language_typescript", "tsx": "language_tsx"}.get(ext, "language")
                    parsers[ext] = Parser(Language(getattr(module, name)()))
                source = p.source.encode()
                root = parsers[ext].parse(source).root_node
                self.assertFalse(root.has_error)
                for span in {*p.reads, *p.writes}:
                    self.assertEqual(root.descendant_for_byte_range(*span).byte_range, span)
                    self.assertTrue(source[slice(*span)].isalpha())
                for read, origins in p.reads.items():
                    self.assertTrue(origins)
                    for write in origins:
                        self.assertEqual(source[slice(*read)], source[slice(*write)])

    def test_loop_and_update_have_distinct_read_and_definition_roles(self):
        p = render("running_sum", "py")
        seed = max(p.reads)
        uses, definitions = p.closure(seed)
        update = next(span for span in p.reads[seed] if span in p.reads)
        self.assertEqual(uses & definitions, {update})
        self.assertEqual(p.reads[seed], p.reads[update])
        self.assertEqual((len(uses), len(definitions)), (4, 4))
        for span in uses | definitions:
            self.assertIn(p.source.encode()[slice(*span)], (b"width", b"left", b"gap"))

    def test_shadowed_reads_do_not_cross_or_include_control(self):
        p = render("shadow", "go")
        outer, pad = sorted(p.reads)[-2:]
        left, right, gap, count, width, _, inner, _ = sorted(p.writes)
        self.assertEqual(p.closure(outer)[1], {left, width})
        self.assertEqual(p.closure(pad)[1] & {left, right, gap, count, width, inner},
                         {right, gap, inner})

    def test_projection_preserves_explicit_unknown_and_missing(self):
        seed = (7, 9)
        row = {"byteOffset": {"start": 7, "end": 9}}
        report = {"complete": True, "reasons": [], "uses": [row, row], "definitions": [row]}
        self.assertEqual(observations(report, "slice", seed, 20), ("answered", {seed}, {seed}))
        self.assertEqual(observations(report, "slice", (1, 3), 20)[0], "unselected")
        report.update(complete=False, reasons=["budget"])
        self.assertEqual(observations(report, "slice", seed, 20), ("unknown", set(), set()))
        score = counts("unknown", {seed: (), (1, 3): ()}, {seed}, set())
        self.assertEqual((score["unknownPositive"], score["unknownNegative"]), (1, 1))
        self.assertEqual((score["tp"], score["tn"]), (0, 0))
        report.update(reasons=[])
        with self.assertRaises(ValueError):
            observations(report, "slice", seed, 20)

    def test_incorrect_and_out_of_pool_positions_do_not_cancel(self):
        pool = {(1, 2): (), (3, 4): (), (5, 6): ()}
        score = counts("answered", pool, {(1, 2)}, {(3, 4), (7, 8)})
        self.assertEqual([score[k] for k in ("tp", "fn", "tn", "fp", "outside")], [0, 1, 1, 1, 1])

    def test_single_hop_and_full_closure_are_scored_separately(self):
        result = evaluate("reaching", programs=[render("pipeline", "js")])
        scores = result["overall"]
        self.assertEqual(scores["direct"]["tp"], 7)
        self.assertEqual(scores["direct"]["fn"], 0)
        self.assertGreater(scores["definitions"]["fn"], 0)
        self.assertEqual(scores["roots"]["exact"], 4)
        self.assertEqual(result["first"]["queries"], result["repeat"]["queries"])


if __name__ == "__main__":
    unittest.main()
