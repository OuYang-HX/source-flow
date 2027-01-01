"""Count root inputs reaching a particular drawing call."""
from unittest import TestCase

from jstring.review_queue import select
from tests.test_condition_state import FACT, ask, paint
from tests.test_integer_change import paired


POLICY = dict(property="unreachable", minParameter=-10, maxParameter=10)
CALL = "emit(x)"


class ConditionArrival(TestCase):
    def check(self, source, reached, missed, first, skipped, **options):
        result = ask(source, CALL, dict(POLICY, **options))
        fact = result.answer["facts"][FACT]
        self.assertEqual(fact["comparison"], "absent" if reached else "present")
        self.assertEqual((fact["reached"], fact["notReached"]), (reached, missed))
        self.assertEqual((fact["firstReached"], fact["firstNotReached"]), (first, skipped))

    def test_disjoint_guards_block_every_input(self):
        source = paint("if (x < 2) { return; }", "if (x <= 1) { emit(x); }")
        self.check(source, 0, 21, None, dict(input=-10))

    def test_all_inputs_arrive(self):
        self.check(paint("", "emit(x);"), 21, 0, dict(input=-10), None)

    def test_early_return_and_inner_guard(self):
        source = paint("if (x < -3 || x > 4) { return; }", "if (x != 0) { emit(x); }")
        self.check(source, 7, 14, dict(input=-3), dict(input=-10))

    def test_callers_count_shared_inputs_per_route(self):
        source = """class Panel {
            static int lift(int tone) { return tone + 1; }
            static void paint(int x) { if (lift(x) > 0) { emit(x); } }
            static void warm(int t) { if (t <= 2) { paint(t); } }
            static void cool(int t) { if (t >= 1) { paint(t); } }
        }"""
        # Route zero admits 0..2, route one admits 1..10.
        self.check(source, 13, 29, dict(route=0, input=0), dict(route=0, input=-10),
                   callers="locals", helpers="locals")

    def test_after_loop_counts_original_inputs(self):
        source = paint("int tone = x; while (tone < 4) { tone = tone + 1; }",
                       "if (tone == 4) { emit(x); }")
        self.check(source, 15, 6, dict(input=-10), dict(input=5), arithmetic="finite")

    def test_unknown_guard_cannot_establish_unreachability(self):
        source = paint("", "if (visible(x)) { emit(x); }")
        self.assertEqual(ask(source, CALL, POLICY).reason.value, "unsupported")
        page = paired(source, source, CALL, FACT, POLICY)
        self.assertTrue(select(page, "condition-change")[0])

    def test_change_queue_compares_arrival_sets(self):
        before = paint("if (x == 2) return;", "emit(x);")
        for guard, keep in (("2 == x", False), ("x == 3", True)):
            with self.subTest(guard=guard):
                after = paint("if (" + guard + ") return;", "emit(x);")
                page = paired(before, after, CALL, FACT, POLICY)
                self.assertEqual(bool(select(page, "condition-change")[0]), keep)

    def test_unconditional_exit_and_argument_free_call(self):
        self.check(paint("return;", "emit(x);"),0,21,None,dict(input=-10))
        src = paint("if (x <= 0) return;","emit();")
        f = ask(src,"emit()",POLICY).answer["facts"][FACT]
        self.assertEqual((f["reached"],f["notReached"]),(10,11))

    def test_queue_replays_arrival_evidence(self):
        from copy import deepcopy
        from jstring.shape_schema import digest
        src = paint("if (x < 0) return;", "emit(x);")
        original = paired(src,src,CALL,FACT,POLICY)
        self.assertFalse(select(original,"condition-state")[0])
        for change in ("reached","skipped","pieces","guard","input"):
            page = deepcopy(original)
            f = page["items"][0]["after"]["facts"][FACT]
            if change=="reached":
                f["reached"] = False
            elif change=="skipped":
                f["firstNotReached"] = None
            elif change=="pieces":
                f["pieces"].clear()
            elif change=="guard":
                f["program"][0]["test"][0] = ">"
            else:
                f["firstReached"]["input"] += 1
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"condition-state")[0],change)
