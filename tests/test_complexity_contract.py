"""Contract validation, strict decision semantics and review projections."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import Exhausted, is_strict
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

FACT = "source_complexity"
OPT = {"metric": "halstead-volume", "maximum": 3}
SITE = "radius + radius"
SOURCE = "def sketch(radius): return " + SITE + "\n"
FILES = {"art.py": SOURCE.encode()}


def request(options=OPT):
    start = SOURCE.index(SITE)
    return Request("art.py", start, start + len(SITE), FACT, options)


class ComplexityContract(TestCase):
    def test_integer_boundary_and_request_order(self):
        view = Inspector(FILES)
        with patch.object(view, "_ensure_flow", side_effect=AssertionError("unexpected flow construction")):
            calls = [request(dict(OPT, maximum=m)) for m in (3, 2, 65535, 0)]
            result = view.decide_many(calls)
            self.assertEqual(result, [view.decide(c) for c in calls])
        self.assertTrue(all(r.reason == Reason.SOLVED for r in result))
        self.assertEqual([r.answer["facts"][FACT]["comparison"] for r in result], [
            "within-limit", "over-limit", "within-limit", "over-limit"])

    def test_invalid_and_unsupported_are_distinct(self):
        view = Inspector(FILES)
        for opt in (None, {}, dict(OPT, x=7), dict(OPT, metric="unknown"), dict(OPT, metric=[]),
                    *(dict(OPT, maximum=m) for m in [-1, 65536, 5.5, False, "5"])):
            with self.subTest(opt=opt):
                self.assertEqual(view.decide(request(opt)).reason, Reason.INVALID_INPUT)
        self.assertEqual(view.decide(request(dict(OPT, metric="cyclomatic"))).reason, Reason.UNSUPPORTED)
        self.assertFalse(view.at("art.py", SOURCE.index(SITE), len(SOURCE)-1, facts=FACT)["facts"][FACT]["complete"])

    def test_strict_failures(self):
        view = Inspector(FILES)
        with patch("jstring.source_complexity.describe", side_effect=Exhausted("test budget")):
            self.assertEqual(view.decide(request()).reason, Reason.EXHAUSTED)
        with patch("jstring.source_complexity.describe", side_effect=ValueError("programming error")):
            with self.assertRaisesRegex(ValueError, "programming error"):
                view.decide(request())
        self.assertFalse(is_strict())

    def test_review_omits_names_and_keeps_conditional_vote(self):
        rows = [record("art.py", SOURCE, SITE)]
        report = review(FILES, FILES, rows, before_records=rows, captures="X", facts=FACT, contract=OPT)
        blob = context_json(report)
        self.assertNotIn(b"radius", blob)
        page = json.loads(blob)
        self.assertEqual(page["summary"]["needsReview"], 1)
        fact = page["items"][0]["after"]["facts"][FACT]
        self.assertTrue(fact["conditional"])
        self.assertEqual((fact["length"], fact["vocabulary"], fact["comparison"]), (3, 2, "within-limit"))
