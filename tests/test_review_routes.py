"""Context answers change the requested queue, never the underlying PR vote."""
from copy import deepcopy
import json
import unittest
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_call_contexts import HEAD, PATH
from tests.test_review_contract import record

QUEUE = "call-contexts"
ABSENT = HEAD + "def tick(u): stamp(u)\n"
PRESENT = HEAD + "def tick(u): paper(u)\n"
UNKNOWN = HEAD + "def missing(u): stamp(u)\n"


def pending(src, before=None, **options):
    def hits(body):
        return [record(PATH, body, "stamp(x)")]
    mode = dict({"model": "entry", "entry": "tick"}, **options)
    return review({PATH: before.encode()} if before else None, {PATH: src.encode()}, hits(src),
                  captures="X", before_records=hits(before) if before else None,
                  facts="call_contexts", contract=mode)


class ReviewRoutes(unittest.TestCase):
    def test_paired_and_single_questions(self):
        for now, old, kept in ((ABSENT, None, 0), (PRESENT, None, 1), (UNKNOWN, None, 1),
                               (ABSENT, PRESENT, 1), (PRESENT, ABSENT, 1),
                               (ABSENT, UNKNOWN, 1), (ABSENT, ABSENT, 0)):
            with self.subTest(now=now, old=old):
                report = pending(now, old)
                original = deepcopy(report)
                result = json.loads(context_json(report, queue=QUEUE))
                self.assertEqual(result["queue"]["selected"], kept, result)
                self.assertEqual(result["summary"], report["summary"])
                self.assertEqual(report, original)

    def test_malformed_absence_fails_open(self):
        for key, value in (("target", {}), ("visited", 0), ("search", {}), ("evidence", []),
                           ("complete", False), ("status", "exhausted"), ("assumptions", [])):
            report = pending(ABSENT)
            report["items"][0]["after"]["facts"]["call_contexts"][key] = value
            self.assertTrue(select(report, QUEUE)[0])
        report = pending(ABSENT)
        report["sourceErrors"] = ["source failed"]
        self.assertTrue(select(report, QUEUE)[0])
        report = pending(PRESENT)
        report["items"][0]["after"]["facts"]["call_contexts"]["comparison"] = "absent"
        self.assertTrue(select(report, QUEUE)[0])

    def test_two_entries_and_bounded_review_positions(self):
        src = PRESENT + "def peer(v): pass\n"
        self.assertFalse(select(pending(src, model="shared-target", other="peer"), QUEUE)[0])
        src = HEAD + "def h(a): paper(a)\ndef g(b): h(b)\ndef f(c): g(c)\ndef tick(z): f(z)\n"
        report = pending(src)
        raw = context_json(report, queue=QUEUE)
        self.assertIn(b'"omittedCalls":2', raw)
        self.assertNotIn(b"paper(a)", raw)
        self.assertIn(b'"line":6', raw)
