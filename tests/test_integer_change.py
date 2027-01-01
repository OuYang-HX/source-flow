"""Queue decisions for paired palette edits over the same integer domain."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_condition_state import FALSE, paint
from tests.test_guarded_range import ARG, draw
from tests.test_review_contract import record


def paired(old, new, term, fact, policy):
    path = "Panel.java"
    before = {} if old is None else {path: old.encode()}
    rows = [] if old is None else [record(path, old, term)]
    return review(before, {path: new.encode()}, [record(path, new, term)],
                  before_records=rows, whole_match=True, facts=fact, contract=policy)


def ranges(before, after):
    call = "emit(ink)"
    old = None if before is None else draw(before + call + ";")
    return paired(old, draw(after + call + ";"), call, "guarded_range", ARG)


def conditions(before, after):
    stmt = "if (ink < 0) { emit(ink); }"
    return paired(paint(before, stmt), paint(after, stmt), stmt, "condition_state", FALSE)


class IntegerChange(TestCase):
    def test_equivalent_guards_and_values(self):
        page = ranges("if (tone < 0) return; int ink = tone + 1;",
                      "if (tone <= -1) return; int ink = 1 + tone;")
        self.assertFalse(select(page, "range-change")[0])

    def test_only_in_range_inputs_swap_values(self):
        # Even the exact out-of-range inputs and their values stay unchanged.
        original = "int ink = tone;"
        edited = original + "if (tone == 3 || tone == 4) { ink = 7 - tone; }"
        self.assertTrue(select(ranges(original, edited), "range-change")[0])

    def test_equal_counts_and_constant_value_but_different_arrivals(self):
        page = ranges("if (tone == 2) return; int ink = 4;",
                      "if (tone == 3) return; int ink = 4;")
        self.assertTrue(select(page, "range-change")[0])

    def test_unknown_on_either_side_stays_queued(self):
        known, opaque = "int ink = tone;", "int ink = tint(tone);"
        for old, new in ((known, opaque), (opaque, known), (opaque, opaque)):
            with self.subTest(old=old, new=new):
                self.assertTrue(select(ranges(old, new), "range-change")[0])

    def test_new_observation_has_no_baseline(self):
        page = ranges(None, "int ink = 4;")
        self.assertTrue(select(page, "range-change")[0])

    def test_condition_compares_truth_per_input(self):
        original = "int ink = x;"
        same = conditions(original, "int ink = x * 2;")
        changed = conditions(original, "int ink = 0 - x;")
        self.assertFalse(select(same, "condition-change")[0])
        self.assertTrue(select(changed, "condition-change")[0])

    def test_tampered_evidence_stays_queued_even_with_fresh_tag(self):
        page = ranges("int ink = tone;", "int ink = tone + 0;")
        self.assertFalse(select(page, "range-change")[0])
        fact = page["items"][0]["after"]["facts"]["guarded_range"]
        fact["program"].pop()
        fact["evidenceTag"] = digest({k: v for k, v in fact.items() if k != "evidenceTag"})
        self.assertTrue(select(page, "range-change")[0])
