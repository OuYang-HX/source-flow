from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, handle_protocol
from jstring.review import review
from jstring.review_queue import select
from tests.test_handle_protocol import FILE, OPTIONS, source, fact
from tests.test_review_contract import record


class HandleCandidates(TestCase):
    def test_nonterminals_are_unknown_without_building_a_plan(self):
        src = source("x = newpen(2); rub(x); draw(x)")
        with patch.object(handle_protocol, "_Analysis", side_effect=AssertionError):
            for point, model in (("newpen(2)", "released-use"), ("rub(x)", "lost-reference"),
                                 ("draw(x)", "double-release")):
                ans = fact(src, point=point, model=model)
                self.assertEqual((ans["comparison"], ans["status"], ans["events"]), ("unknown", "unsupported", []))

    def test_preserve_active_plan_and_apply_intermediate_effects(self):
        src = source("x = newpen(3); draw(x); rub(x); draw(x)")
        points = ["newpen(3)", "draw(x)", "rub(x)", "draw(x)"]
        offset = src.index("def card")
        records = []
        for point in points:
            offset = src.index(point, offset)
            records.append(record(FILE, src, point, start=offset))
            offset += len(point)
        with patch.object(handle_protocol, "_Analysis", wraps=handle_protocol._Analysis) as ctor:
            p = review(None, {FILE:src.encode()}, records, whole_match=True,
                       facts="handle_state", contract=OPTIONS)
        self.assertEqual(ctor.call_count, 1)
        self.assertEqual([i["after"]["facts"]["handle_state"]["comparison"] for i in p["items"]],
                         ["unknown", "absent", "unknown", "present"])
        self.assertEqual(select(p, "handle-state")[1]["selected"], 3)

    def test_matching_name_alone_never_licenses_a_negative(self):
        for point in ("draw()", "draw(a=x)", "draw(x, x)", "self.draw(x)", "draw(x + 1)"):
            src = source("x = newpen(2); " + point)
            self.assertEqual(fact(src, point=point)["comparison"], "unknown")

    def test_both_release_markers_and_reverse_request_order(self):
        src = source("x = chalk(2); y = newpen(5); wash(x); wash(y); z = chalk(1); rub(z); rub(x)",
                     "def chalk(a): return a\ndef wash(a): pass\n")
        opts = dict(OPTIONS, model="wrong-family", otherAcquire="chalk", otherRelease="wash")
        reqs = []
        for point in ("rub(x)", "rub(z)", "wash(y)", "chalk(2)", "wash(x)"):
            pos = src.rindex(point)
            reqs.append(Request(FILE, pos, pos+len(point), "handle_state", opts))
        results = list(Inspector({FILE:src}).decide_many(reqs))
        self.assertEqual([r.to_dict()["answer"]["facts"]["handle_state"]["comparison"] for r in results],
                         ["unknown", "present", "present", "unknown", "absent"])
