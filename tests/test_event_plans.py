"""Only the ordinary syntax and CFG binding are common to these decisions."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, event_protocol as protocol
from tests.test_event_decisions import FILE, SOURCE, fresh, loc, req
from tests.test_event_reuse import options


def locations():
    return patch.object(protocol, "_locations", wraps=protocol._locations)


class EventPlans(TestCase):
    def test_shared_anchors_distinct_transitions_and_thresholds(self):
        a, b = req("event_protocol"), req("event_balance")
        jobs = [a, b, options(b, upper=0), options(a, initial=1),
                options(b, events=[dict(loc("prime()"), delta=-1)])]
        expected = [fresh().decide(q) for q in jobs]
        with locations() as bind, patch.object(protocol, "_routes", wraps=protocol._routes) as solve:
            result = fresh().decide_many(jobs)
            self.assertEqual(result, expected)
            self.assertEqual((bind.call_count, solve.call_count), (1, len(jobs)))
        statuses = [v.answer["facts"][job.fact]["status"] for job, v in zip(jobs, result)]
        self.assertEqual(statuses, ["mixed", "all", "mixed", "all", "mixed"])
        report = result[0].answer["facts"][a.fact]
        report["target"]["byteOffset"].clear()
        report["events"][0]["byteOffset"].clear()
        self.assertEqual(result[1:], expected[1:])

    def test_each_transition_table_and_bound_is_still_checked(self):
        a, b = req("event_protocol"), req("event_balance")
        invalid = [options(a, allowed=[0, 0]), options(a, initial=6),
                   options(b, lower=4), options(a, events=[dict(loc("prime()"), next=[7])]),
                   options(a, phase="exit"), options(b, initial=True), options(a, allowed=[True])]
        with locations() as bind:
            results = fresh().decide_many([a, b, *invalid, options(b, upper=3)])
        self.assertEqual(bind.call_count, 2)  # one ordinary location plus invalid exit
        self.assertEqual([d.reason for d in results], [Reason.SOLVED]*2 + [Reason.INDETERMINATE]*5 +
                         [Reason.INVALID_INPUT]*2 + [Reason.SOLVED])
        self.assertEqual(results, [fresh().decide(q) for q in [a, b, *invalid, options(b, upper=3)]])

    def test_phase_order_targets_and_repeated_sites(self):
        q = req("event_protocol")
        first = dict(loc("prime()"), next=[1, 1])
        last = dict(loc("line()"), next=[0, 0])
        repeated = options(q, events=[first, first])
        jobs = [q, options(q, phase="after"), options(q, events=[first, last]),
                options(q, events=[last, first]), replace(q, **loc("prime()")), repeated, repeated]
        expected = [fresh().decide(j) for j in jobs]
        with locations() as bind:
            result = fresh().decide_many(jobs)
            self.assertEqual(bind.call_count, len(jobs))
        self.assertEqual(result, expected)
        self.assertTrue(all(d.reason == Reason.INDETERMINATE for d in result[-2:]))

    def test_four_plans_only_and_no_borrow_across_batches(self):
        names = [f"sheet{i}.py" for i in range(6)]
        view = Inspector({name: SOURCE for name in names})
        jobs = [replace(req("event_balance"), file=name) for name in names]
        changed = [options(j, upper=9) for j in reversed(jobs)]
        originals = deepcopy(jobs)
        expected = [view.decide(j) for j in jobs+changed]
        with locations() as bind:
            self.assertEqual(view.decide_many(jobs+changed), expected)
            self.assertEqual(bind.call_count, 8)
            self.assertEqual(view.decide_many(jobs), expected[:6])
            self.assertEqual(bind.call_count, 14)
        self.assertEqual(jobs, originals)

    def test_other_anchor_modes_have_independent_checks(self):
        queries = [req("event_protocol"), req("guarded_events"), req("condition"),
                   req("alias_events"), req("event_balance")]
        expected = [fresh().decide(q) for q in queries]
        with locations() as bind:
            self.assertEqual(fresh().decide_many(queries), expected)
            self.assertEqual(bind.call_count, 4)

    def test_updated_syntax_and_malformed_event_never_reuse_a_plan(self):
        view = fresh()
        a = req("event_protocol")
        other = options(a, allowed=[0])
        jobs = [a, other]
        answers = view.decide_many(jobs)
        invalid = view.updated({FILE: SOURCE + "\nif (\n"})
        self.assertNotEqual(invalid.decide_many(jobs), answers)
        self.assertEqual(view.decide_many(jobs), answers)
        wrong = options(a, events=[dict(loc("mark(hue)"), next=[1, 1])])
        with locations() as bind:
            replies = view.decide_many([a, wrong, wrong])
            self.assertEqual(bind.call_count, 3)
        self.assertTrue(all(d.reason != Reason.SOLVED for d in replies[1:]))

    def test_fault_after_valid_binding_is_observable(self):
        item = req("event_balance")
        solver = protocol._routes
        seen = []

        def routes(*args):
            if seen:
                raise ValueError("unexpected second traversal")
            seen.append(True)
            return solver(*args)

        with patch.object(protocol, "_routes", side_effect=routes):
            with self.assertRaisesRegex(ValueError, "unexpected second traversal"):
                fresh().decide_many([item, options(item, upper=4)])
