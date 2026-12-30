"""Decision sharing must be local to the call and to an exact bound contract."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request, contracts
from jstring.decision_errors import Exhausted
from tests.test_event_decisions import FILE, ROUTES, SOURCE, fresh, loc, req


def options(item, **extra):
    return replace(item, contract={**item.contract, **extra})


def observe():
    return patch.object(contracts, "_assess_bound", wraps=contracts._assess_bound)


class EventReuse(TestCase):
    def test_complete_answers_only_within_one_batch(self):
        for fact in ROUTES:
            with self.subTest(fact=fact):
                a, b = req(fact), req(fact)
                original = deepcopy([a, b])
                v = fresh()
                expected = fresh().decide(a)
                with observe() as solve:
                    left, right = v.decide_many([a, b])
                    self.assertEqual(solve.call_count, 1)
                    self.assertEqual(left, right)
                    self.assertEqual(left, expected)
                    report = left.answer["facts"][a.fact]
                    report["witnesses"].append({"caller": True})
                    self.assertEqual(right, expected)
                    self.assertEqual(v.decide_many([b, a]), [expected, expected])
                    self.assertEqual(solve.call_count, 2)
                self.assertEqual(original, [a, b])

    def test_different_transitions_phase_initial_and_allowed(self):
        a = req("event_protocol")
        jobs = [a, options(a, phase="after"), options(a, allowed=[0]),
                options(a, initial=1), options(a, events=[dict(loc("prime()"), next=[0, 1])]),
                req("guarded_events")]
        expected = [fresh().decide(job) for job in jobs]
        self.assertTrue(all(x.reason == Reason.SOLVED for x in expected))
        with observe() as solve:
            self.assertEqual(fresh().decide_many(jobs + jobs[::-1]), expected + expected[::-1])
            self.assertEqual(solve.call_count, len(jobs))

    def test_invalid_shapes_cannot_borrow_a_success(self):
        a = req("event_protocol")
        jobs = [a, options(a, initial=False), options(a, allowed=[True]),
                options(a, events=[dict(loc("prime()"), next=[True, 1])]),
                options(a, end=a.end), options(a, allowed=(1,)), a]
        with observe() as solve:
            results = fresh().decide_many(jobs)
            self.assertEqual(solve.call_count, 1)
        self.assertEqual([d.reason for d in results],
                         [Reason.SOLVED] + [Reason.INVALID_INPUT] * 5 + [Reason.SOLVED])

    def test_unknown_is_not_shared_and_an_exhausted_request_is_retried(self):
        a = req("event_protocol")
        bad = options(a, initial=7)
        with observe() as solve:
            rows = fresh().decide_many([bad, bad])
            self.assertEqual([x.reason for x in rows], [Reason.INDETERMINATE] * 2)
            self.assertEqual(solve.call_count, 2)
        real = contracts._assess_bound
        attempts = []

        def transient(*args):
            attempts.append(True)
            if len(attempts) == 1:
                raise Exhausted("limit")
            return real(*args)

        with patch.object(contracts, "_assess_bound", side_effect=transient):
            rows = fresh().decide_many([a, a, a])
            self.assertEqual([x.reason for x in rows], [Reason.EXHAUSTED, Reason.SOLVED, Reason.SOLVED])
            self.assertEqual(len(attempts), 2)

    def test_file_and_target_are_not_interchangeable(self):
        other = "other.py"
        src = SOURCE.replace("    line()", "    line()\n    draw(a)")
        v = Inspector({FILE: src, other: src})
        a = req("event_order")
        i = src.index("draw(a)")
        b, c = replace(a, file=other), replace(a, start=i, end=i+7)
        expected = [v.decide(x) for x in (a, b, c)]
        self.assertEqual([x.reason for x in expected], [Reason.SOLVED] * 3)
        with observe() as solve:
            self.assertEqual(v.decide_many([a, b, c, a, b, c]), expected * 2)
            self.assertEqual(solve.call_count, 3)

    def test_optional_comparison_is_part_of_the_key(self):
        a = req("condition")
        b = replace(a, contract=req("guarded_events").contract)
        for jobs in ([a, b, a], [b, a, b]):
            expected = [fresh().decide(x) for x in jobs]
            self.assertNotEqual(*expected[:2])
            self.assertEqual(fresh().decide_many(jobs), expected)

    def test_javascript_assumption_is_tied_to_one_query(self):
        src = "function draw(a){ if(a) prime(); line(); }"
        i, j = src.index("prime"), src.index("line")
        base = Request("x.js", j, j+6, "guarded_events",
                       dict(phase="before", allowed=[1], initial=0,
                            events=[dict(start=i, end=i+7, next=[1, 1])]))
        jobs = [options(base, booleanInputs=True), base,
                options(base, booleanInputs=1), options(base, booleanInputs=True)]
        view = Inspector({"x.js": src})
        expected = [view.decide(x) for x in jobs]
        self.assertEqual(expected[0].reason, Reason.SOLVED)
        self.assertNotEqual(expected[0], expected[1])
        self.assertEqual(expected[2].reason, Reason.INVALID_INPUT)
        self.assertEqual(view.decide_many(jobs), expected)

    def test_tickets_and_returns_bound_independently(self):
        a = req("alias_events")
        jobs = [a, options(a, returns="parameters"), options(a, returns="forwarded"),
                options(a, tickets=[loc("line()")])]
        expected = [fresh().decide(x) for x in jobs]
        with observe() as solve:
            self.assertEqual(fresh().decide_many(jobs), expected)
            self.assertEqual(solve.call_count, 4)

    def test_only_first_32_successes_retained(self):
        a = req("event_balance")
        jobs = [options(a, upper=i) for i in range(1, 34)]
        with observe() as solve:
            rows = fresh().decide_many(jobs + [jobs[0], jobs[-1]])
            self.assertTrue(all(r.reason == Reason.SOLVED for r in rows))
            self.assertEqual(solve.call_count, 34)
            self.assertEqual(rows[-2:], [rows[0], rows[32]])
