"""Filtering an aligned report never edits decisions or executes the drawing samples."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_boolean_alignment import arguments, sql
from tests.test_review_text_delta import compare, drawing


def boolean(**options):
    return review(**arguments("a && b", "b && a"), align_boolean_inputs=True, **options)


def text(**options):
    return compare(drawing("'sky' if light else 'sea'"),
                   drawing("'s' + ('ky' if bright else 'ea')", "bright"), **options)


class ReviewQueue(TestCase):
    def retained(self, report, question):
        prior = deepcopy(report)
        rows, counts = select(report, question)
        pending = [item for item in report["items"] if item["needsReview"]]
        self.assertTrue(pending)
        self.assertEqual(rows, pending)
        self.assertTrue(all(a is b for a, b in zip(rows, pending, strict=True)))
        self.assertEqual(counts, dict(question=question, pending=len(rows), selected=len(rows), deferred=0))
        self.assertEqual(report, prior)

    def test_real_aligned_equalities_and_pending_only(self):
        for pending in (True, False):
            for question, make in (("boolean-change", boolean), ("text-change", text)):
                with self.subTest(question=question, pending=pending):
                    report = make(pending_only=pending)
                    prior = deepcopy(report)
                    self.assertEqual(select(report, question), (
                        [], dict(question=question, pending=1, selected=0, deferred=1)))
                    self.assertEqual(prior, report)
        report = review(**sql("ink AND NOT wet", "NOT wet AND INK"), align_boolean_inputs=True)
        self.assertEqual(select(report, "boolean-change")[1]["deferred"], 1)

    def test_different_unknown_and_unpaired(self):
        for args in (arguments("c !== (a && b)", "c !== (a || b)"), arguments("a", "paint(a)"),
                     sql("ink", "ink IS TRUE"), dict(arguments("a", "a"), before_records=[])):
            self.retained(review(**args, align_boolean_inputs=True), "boolean-change")
        for after in (drawing("'gold'"), drawing("'sand'", skip="light")):
            self.retained(compare(drawing("'sand'"), after), "text-change")

    def test_view_preserves_identity_order_and_votes(self):
        report = text(rules=("fill", "edge", "shade"))
        a, _, c = report["items"]
        a["textDelta"]["complete"] = False
        c["after"]["facts"]["argument_sources"]["status"] = "exhausted"
        copy = deepcopy(report)
        rows, counts = select(report, "text-change")
        self.assertEqual(counts, dict(question="text-change", pending=3, selected=2, deferred=1))
        self.assertEqual(rows, [a, c])
        self.assertIs(rows[0], a)
        self.assertIs(rows[1], c)
        self.assertEqual(copy, report)

    def test_invalid_contract_and_alignment(self):
        report = boolean()
        for q in ("other", "text-change", None, []):
            with self.assertRaises(ValueError):
                select(report, q)
        for change in (dict(mode="units"), dict(contractApplied=1), dict(analyses=[]),
                       dict(booleanAlignment=None), dict(textAlignment="position")):
            with self.assertRaises(ValueError):
                select(dict(report, **change), "boolean-change")

    def test_report_limits_and_summary_disagreement(self):
        report = boolean()
        summary = report["summary"]
        for change in (dict(sourceErrors=[{}]), dict(mappingLimited=["draw.js"]), dict(truncated=True),
                       dict(contextPairing=dict(paired=0, limited=True)),
                       dict(summary=dict(summary, needsReview=True)), dict(summary=dict(summary, total=2)),
                       dict(summary=dict(summary, byStatus={"added": 1}))):
            self.retained(dict(report, **change), "boolean-change")

    def test_false_equivalence_cannot_hide_in_brief_counts(self):
        for make, q, delta, fact, mutations in (
            (boolean, "boolean-change", "booleanDelta", "boolean_outcomes",
             [(0, dict(rows=4, same=4)), (0, dict(whereChanged=False)), (0, dict(first={})),
              (1, dict(inputCount=10**20)), (1, dict(essential=[True])), (1, dict(inputCount=True)),
              (1, dict(counts={"true": 1, "false": 1, "null": 0}))]),
            (text, "text-change", "textDelta", "argument_sources",
             [(0, dict(same=[0, 0])), (0, dict(same=[False, 1])), (0, dict(same=[0], added=[1])),
              (1, dict(groups=[[0], [0]])), (1, dict(excluded=[1])), (1, dict(inputs=True))]),
        ):
            original = make()
            for part, change in mutations + [(1, dict(complete=1)), (1, dict(truncated=True)),
                                             (2, dict(file="other")), (2, dict(language=None))]:
                with self.subTest(question=q, change=change):
                    report = deepcopy(original)
                    item = report["items"][0]
                    (item[delta], item["before"]["facts"][fact], item["after"])[part].update(change)
                    self.retained(report, q)
