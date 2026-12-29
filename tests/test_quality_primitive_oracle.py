"""Finite input, position, reference arithmetic and scoring controls."""
from collections import Counter
from importlib import import_module
import unittest

from tree_sitter import Language, Parser

from evaluation.quality.primitive_oracle import assess, compare, corpus, fingerprint


def select(ext, prefix, test):
    return next(q for q in corpus() if q.extension == ext and prefix in q.source
                and q.source.encode()[slice(*q.span)].decode() == test)


def answer(q):
    position = dict(zip(("start", "end"), q.span))
    row = {"byteOffset": position, "verdict": "unknown", "complete": False, "reasons": ["outside"]}
    if q.counts is not None:
        row.update(complete=True, verdict=q.verdict, reasons=[], inputs=2, domain="boolean-parameters",
                   counts=dict(zip(("true", "false", "excluded"), q.counts)), assumptions=["Boolean"])
    return {"byteOffset": position, "facts": {"guards": row}}


class PrimitiveOracleTests(unittest.TestCase):
    def test_freeze_and_complete_denominators(self):
        qs = corpus()
        self.assertEqual(fingerprint(qs),
                         "c882a2ec69ad915f0ee94b1acaf28723957872c0921879db392cdc504cdfe94b")
        self.assertEqual(len({(q.extension, q.source, q.span) for q in qs}), 484)
        self.assertEqual(Counter(q.verdict for q in qs),
                         {"always-true": 155, "always-false": 161, "mixed": 142,
                          "unreachable": 8, "unknown": 18})
        self.assertEqual([sum(q.counts[i] for q in qs if q.counts) for i in range(3)], [444, 464, 24])

    def test_all_conditions_are_exact_nodes(self):
        aliases = {"rs": "rust", "js": "javascript", "ts": "typescript", "py": "python"}
        parsers = {}
        for q in corpus():
            ext = q.extension
            with self.subTest(ext=ext, family=q.family):
                if ext not in parsers:
                    module = import_module("tree_sitter_" + aliases.get(ext, ext))
                    function = "language_typescript" if ext == "ts" else "language"
                    parsers[ext] = Parser(Language(getattr(module, function)()))
                root = parsers[ext].parse(q.source.encode()).root_node
                self.assertFalse(root.has_error)
                self.assertEqual(root.descendant_for_byte_range(*q.span).byte_range, q.span)

    def test_signed_division_and_remainder_are_language_specific(self):
        # -5 and -4 give distinct real, toward-zero and floor quotients.
        for ext in ("java", "c", "cpp", "go", "rs"):
            self.assertEqual(select(ext, "= -5", "n / 2 == -2").counts, (2, 0, 0))
            self.assertEqual(select(ext, "= -5", "n % 2 < 0").counts, (1, 1, 0))
        for ext in ("js", "ts", "py"):
            self.assertEqual(select(ext, "= -5", "(n / 2) * 2 == n").counts, (2, 0, 0))
        self.assertEqual(select("py", "= -5", "n // 2 == -2").counts, (1, 1, 0))
        self.assertEqual(select("py", "= -5", "n % 2 < 0").counts, (0, 2, 0))

    def test_strict_equality_and_short_circuiting(self):
        self.assertEqual(select("js", "preview", "flag === 0").counts, (0, 2, 0))
        self.assertEqual(select("js", "preview", "flag == 0").counts, (1, 1, 0))
        self.assertEqual(select("ts", "preview", "(mark || 1) === 1").counts, (1, 1, 0))
        self.assertEqual(select("py", "= -2", "n != 0 < 6 // n").counts, (0, 2, 0))
        self.assertEqual(select("js", "var n = 2", "n === undefined").counts, (1, 1, 0))

    def test_unknown_controls_never_count_as_solved(self):
        q = next(q for q in corpus() if q.counts is None)
        item = answer(q)
        self.assertEqual(assess(q, item), "abstained")
        item["facts"]["guards"].update(complete=True, verdict="always-false", reasons=[])
        self.assertEqual(assess(q, item), "unsupportedClaim")

    def test_wrong_counts_and_domain_are_not_hits(self):
        q = select("js", "preview", "flag === 0")
        item = answer(q)
        self.assertEqual(assess(q, item), "correct")
        row = item["facts"]["guards"]
        row["counts"]["true"] = 1
        self.assertEqual(assess(q, item), "wrongCounts")
        row["assumptions"] = []
        self.assertEqual(assess(q, item), "wrongDomain")
        row["byteOffset"] = {"start": 1, "end": 2}
        with self.assertRaises(ValueError):
            assess(q, item)

    def test_lost_answers_and_new_claims_stay_visible(self):
        def synthetic(statuses):
            return {"policy": 1, "sha256": "same",
                    "queries": [dict(extension="ts", family="form", span=[10, 15], expected="mixed",
                                     expectedCounts=[1, 1, 0], status=status) for status in statuses]}
        old = synthetic(["correct", "abstained", "unknown"])
        new = synthetic(["unknown", "unsupportedClaim", "correct"])
        delta = compare(old, new)["delta"]
        self.assertEqual([delta[k] for k in ("lost", "gained", "newUnsupported")], [1, 1, 1])
        with self.assertRaises(ValueError):
            compare(old, dict(new, policy=2))


if __name__ == "__main__":
    unittest.main()
