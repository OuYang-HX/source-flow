"""Hand-traced schedule prefixes for two classroom drawing brushes."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_callback_overlap import FACT, FIRST, OPTIONS, PATH, QUEUE, SECOND, fact, sketch
from tests.test_review_contract import record


SCHEDULE = {k: v for k, v in OPTIONS.items() if k != "protection"}
SCHEDULE["model"] = "callback-schedule"
AB = "cover(1)\ncover(2)\nuncover(2)\nuncover(1)"
BA = "cover(2)\ncover(1)\nuncover(1)\nuncover(2)"


def page(src, query, point=FIRST):
    return review(None, {PATH: src.encode()}, [record(PATH, src, point)], whole_match=True,
                  facts=FACT, contract=dict(SCHEDULE, query=query))


class CallbackSchedule(TestCase):
    def check(self, src, query, witnesses, point=FIRST):
        report = page(src, query, point)
        f = fact(report)
        rows = [i for i, pair in enumerate(witnesses) if pair is not None]
        self.assertEqual(f["comparison"], "present" if rows else "absent")
        self.assertEqual(f["matching"], rows)
        self.assertEqual(f["witnesses"], witnesses)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(rows))
        return report

    def test_handoff_distinguishes_the_question_from_sql_syntax(self):
        from jstring.review_context import _brief
        report = page(sketch(AB,BA),"blocked")
        result = _brief(report["items"][0]["after"])["facts"][FACT]
        self.assertEqual(result["query"],"blocked")
        self.assertEqual(result["matching"],[0,1,2,3])
        self.assertNotIn("statements",result)

    def test_horizontal_closure_for_sparse_prefixes(self):
        from jstring.callback_schedule import _extend
        for allowed in range(128):
            for seeds in range(128):
                expected = seeds & allowed
                for i in range(1,7):
                    if expected & (1<<(i-1)):
                        expected |= allowed & (1<<i)
                self.assertEqual(_extend(seeds,allowed),expected)
        mask = (1<<96)-1
        self.assertEqual(_extend(1,mask),mask)
        self.assertEqual(_extend(1,mask^(1<<71)),(1<<71)-1)

    def test_differential_reachable_prefixes(self):
        from random import Random
        from evaluation.quality.brush_schedule_oracle import _witness
        from jstring.callback_schedule import _Right
        rng = Random(213)
        def stream():
            held,steps,ref = set(),[],[]
            for i in range(rng.randrange(10)):
                key = rng.randrange(4)
                role = rng.choice(("read","write","take","take"))
                if role=="take" and key in held:
                    role = "drop"
                ref.append((role,key,frozenset(held)))
                if role=="take":
                    held.add(key)
                if role=="drop":
                    held.remove(key)
            while held:
                key = min(held)
                ref.append(("drop",key,frozenset(held)))
                held.remove(key)
            for i,(role,key,locks) in enumerate(ref):
                steps.append((i,{"take":"enter","drop":"leave"}.get(role,role),key,locks))
            return steps,ref
        for _ in range(400):
            left,a = stream()
            right,b = stream()
            for question in ("access","blocked"):
                result = _Right(right,question=="access").first(left)
                self.assertEqual(tuple(result) if result else None,_witness(a,b,question))

    def test_opposite_orders_and_shared_gate(self):
        self.check(sketch(AB, BA), "blocked", [[1, 1]] * 4)
        self.check(sketch(AB, AB), "blocked", [None] * 4)
        # Neither brush can hold an inner lock before entering the same gate.
        left = "cover(3)\n" + AB + "\nuncover(3)"
        right = "cover(3)\n" + BA + "\nuncover(3)"
        self.check(sketch(left, right), "blocked", [None] * 4)

    def test_discarding_gate_before_second_take(self):
        left = "cover(3)\ncover(1)\nuncover(3)\ncover(2)\nuncover(2)\nuncover(1)"
        right = "cover(3)\ncover(2)\nuncover(3)\ncover(1)\nuncover(1)\nuncover(2)"
        self.check(sketch(left, right), "blocked", [[3, 3]] * 4)

    def test_selected_order_changes_rows_and_event_indices(self):
        src = sketch("if v == 0:\n    return\nlook(8)\n" + AB,
                     "if v != 0:\n    return\n" + BA)
        self.check(src, "blocked", [None, None, [2, 1], None])
        self.check(src, "blocked", [None, [1, 2], None, None], SECOND)

    def test_access_and_blocking_are_distinct_questions(self):
        src = sketch("cover(1)\nmark(4)\ncover(2)\nuncover(2)\nuncover(1)",
                     "cover(2)\nlook(4)\ncover(1)\nuncover(1)\nuncover(2)")
        self.check(src, "access", [[1, 1]] * 4)
        self.check(src, "blocked", [[2, 2]] * 4)
        self.check(sketch(AB, BA), "access", [None] * 4)
        self.check(sketch("mark(1)", "mark(1)"), "blocked", [None] * 4)

    def test_access_requires_simultaneously_enabled_events(self):
        left = "cover(4)\nmark(2)\nuncover(4)"
        right = "cover(4)\nlook(2)\nuncover(4)"
        self.check(sketch(left, right), "access", [None] * 4)
        self.check(sketch(left, right + "\nlook(2)"), "access", [[1, 3]] * 4)
        self.check(sketch("look(v)", "look(v)"), "access", [None] * 4)

    def test_independent_keys_and_reversed_registration(self):
        self.check(sketch("mark(v)", "look(v)"), "access", [[0, 0], None, None, [0, 0]])
        src = sketch("look(8)\nmark(v)", "look(5)")
        self.check(src, "access", [None, None, [1, 0], [1, 0]])
        self.check(src, "access", [None, [0, 1], None, [0, 1]], SECOND)

    def test_witness_prioritizes_selected_index_over_prefix_length(self):
        src = sketch("mark(3)\nmark(4)", "look(4)\nlook(5)\nlook(3)")
        self.check(src, "access", [[0, 2]] * 4)
        self.check(src, "access", [[0, 1]] * 4, SECOND)
        self.check(sketch(AB + "\n" + AB, BA + "\n" + BA), "blocked", [[1, 1]] * 4)

    def test_one_invalid_branch_prevents_partial_answers(self):
        for body in ("smudge(v)", "cover(v)\nuncover(v)", "uncover(1)",
                     "cover(1)\ncover(1)\nuncover(1)\nuncover(1)",
                     "cover(1)\nif v == 0:\n    return\nuncover(1)"):
            for query in ("access", "blocked"):
                with self.subTest(body=body, query=query):
                    report = page(sketch("mark(1)", "look(1)\n" + body), query)
                    self.assertEqual(fact(report)["comparison"], "unknown")
                    self.assertTrue(select(report, QUEUE)[0])

    def test_changed_negative_proof_stays_in_queue(self):
        for query in ("access", "blocked"):
            original = self.check(sketch(AB, AB), query, [None] * 4)
            for edit in (lambda f: f.update(matching=[0]),
                         lambda f: f.update(witnesses=[[1, 1], None, None, None]),
                         lambda f: f["registrations"][0].update(paths=[]),
                         lambda f: f["registrations"][1].update(site={})):
                report = deepcopy(original)
                edit(fact(report))
                self.assertTrue(select(report, QUEUE)[0])
