from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request
from jstring import handle_syntax, return_text
from tests.test_handle_protocol import OPTIONS, source
from tests.test_text_shape import FILE, SRC, SPAN, SHAPE


def ask(src, point, file=FILE, **options):
    lo = src.encode().rindex(point.encode())
    fact = "text_shape" if src == SRC else "handle_state"
    contract = dict(SHAPE if src == SRC else OPTIONS, **options)
    return Request(file, lo, lo + len(point.encode()), fact, contract)


class Batch(TestCase):
    def same(self, files, requests, module, operation):
        ref = Inspector(files)
        expected = [ref.decide(r).to_dict() for r in requests]
        view = Inspector(files)
        with patch.object(module, operation, wraps=getattr(module, operation)) as run:
            actual = view.decide_many(iter(requests))
            self.assertEqual([q.to_dict() for q in actual], expected)
            count = run.call_count
        # Returned containers must belong only to their request.
        for q, old in zip(actual, expected, strict=True):
            self.assertEqual(q.to_dict(), old)
            if q.answer:
                for fact in q.answer["facts"].values():
                    for key in ("events", "assumptions", "parameters", "evidence", "handles"):
                        for value in fact.get(key, []):
                            if type(value) is dict:
                                value.clear()
                        if key in fact:
                            fact[key].clear()
        self.assertEqual([q.to_dict() for q in view.decide_many(requests)], expected)
        return count

    def test_text_different_predicates_and_invalid_input(self):
        q = ask(SRC, SPAN)
        requests = [q, ask(SRC, SPAN, region="leading", minimum=1),
                    ask(SRC, SPAN, minimum=True), ask(SRC, SPAN, symbol="o"), q]
        self.assertEqual(self.same({FILE: SRC}, requests, return_text, "describe"), 1)

    def test_scattered_requests_skip_plan_setup(self):
        from jstring import text_shape
        files = {f"T{i}.py": SRC for i in range(6)}
        requests = [ask(SRC, SPAN, file=f) for f in files]
        with patch.object(text_shape, "describe", wraps=text_shape.describe) as traced:
            results = Inspector(files).decide_many(requests)
            self.assertEqual(len(results), 6)
            self.assertEqual(traced.call_count, 6)
            for call in traced.call_args_list:
                self.assertNotIn("_plans", call.kwargs)

    def test_eviction_cannot_change_the_answer(self):
        files = {f"Card{i}.py": SRC for i in range(5)}
        requests = [ask(SRC, SPAN, file=f) for f in files]
        self.assertEqual(self.same(files, requests * 2, return_text, "describe"), 10)

    def test_projections_before_and_after_release(self):
        src = source("x = newpen(1); draw(x); y = x; drop(y); draw(y); z = newpen(2); draw(z)",
                     "def drop(a): rub(a)\n")
        a, b, c = [ask(src, "draw(" + slot + ")") for slot in "xyz"]
        for order in ([a, b, c], [c, b, a]):
            reqs = [*order, replace(b, contract=dict(OPTIONS, model="lost-reference")), b, a]
            self.assertEqual(self.same({FILE: src}, reqs, handle_syntax, "module"), 1)

    def test_failures_and_incompatible_roles(self):
        src = source("x = newpen(2); draw(x); y = x; rub(y); draw(y); other(y); z = x; draw(z)")
        a, b, c = [ask(src, "draw(" + slot + ")") for slot in "xyz"]
        wrong = replace(a, contract=dict(OPTIONS, use="rub", release="draw"))
        reqs = [b, a, c, a, wrong, ask(src, "rub(y)"), b, a]
        self.same({FILE: src}, reqs, handle_syntax, "module")

    def test_mixed_owners_do_not_borrow_before_images(self):
        left = source("x = newpen(2); draw(x)")
        right = source("x = newpen(2); rub(x); draw(x)")
        other = "other.py"
        calls = [ask(left, "draw(x)"), ask(right, "draw(x)", file=other)]
        self.assertEqual(self.same({FILE: left, other: right}, calls * 3, handle_syntax, "module"), 2)
