"""Hand-counted integer inputs reaching classroom drawing calls."""
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "guarded_range"
LIMITS = dict(minParameter=-20, maxParameter=30, minAllowed=0, maxAllowed=7)
ARG = dict(LIMITS, selection="argument", argument=0)
WHERE = dict(LIMITS, selection="where", column="tone")


def draw(body):
    return "class Palette { static void draw(int tone) { " + body + " } }"


def ask(source, selected, contract=ARG, path="Palette.java"):
    start = source.encode().rindex(selected.encode())
    item = Request(path, start, start + len(selected.encode()), FACT, contract)
    return Inspector({path: source}).decide(item)


class GuardedRange(TestCase):
    def check(self, result, comparison, counts):
        fact = result.answer["facts"][FACT]
        self.assertEqual(fact["comparison"], comparison)
        keys = ("reached", "below", "above", "minimum", "maximum")
        self.assertEqual(tuple(fact[key] for key in keys), counts)

    def test_reversed_bounds_and_early_return(self):
        source = draw("if (0 > tone || 7 < tone) { return; } emit(tone);")
        self.check(ask(source, "emit(tone)"), "absent", (8, 0, 0, 0, 7))

    def test_both_tails_after_scaling(self):
        source = draw("if (tone >= -3 && tone <= 6) { emit(tone * 2 + 1); }")
        self.check(ask(source, "emit(tone * 2 + 1)"), "present", (10, 3, 3, -5, 13))

    def test_assignments_count_inputs_even_when_outputs_coincide(self):
        source = draw("int ink = tone; if (ink < 0) { ink = 0; } else { ink = ink - 1; } emit(ink);")
        self.check(ask(source, "emit(ink)"), "present", (51, 1, 22, -1, 29))

    def test_sparse_inputs_and_second_argument(self):
        source = draw("if (tone == -2 || tone == 1 || tone == 9) { emit(1, 7 - tone); }")
        result = ask(source, "emit(1, 7 - tone)", dict(ARG, argument=1))
        self.check(result, "present", (3, 1, 1, -2, 9))

    def test_sql_whole_where_clause(self):
        clause = "WHERE (tone >= 1 AND tone < 5) OR tone > 28"
        source = "SELECT tone FROM palette " + clause
        self.check(ask(source, clause, WHERE, "palette.sql"), "present", (6, 0, 2, 1, 30))

    def test_invalid_contracts(self):
        for change in (dict(minParameter=31), dict(maxAllowed=-1), dict(argument=True),
                       dict(argument=-1), dict(column="tone")):
            with self.subTest(change=change):
                result = ask(draw("emit(tone);"), "emit(tone)", dict(ARG, **change))
                self.assertEqual(result.reason.value, "invalid_input")

    def test_partial_expression_is_not_the_call(self):
        result = ask(draw("emit(tone + 1);"), "tone + 1")
        self.assertEqual(result.answer["facts"][FACT]["comparison"], "unknown")

    def test_queue_keeps_unreachable_unknown_and_out_of_range(self):
        path = "Palette.java"
        for guard, expected in (("tone > 30", "unknown"), ("visible(tone)", "unknown"),
                                ("tone >= 0", "present"), ("tone == 4", "absent")):
            with self.subTest(guard=guard):
                source = draw("if (" + guard + ") { emit(tone); }")
                call = "emit(tone)"
                fact = ask(source, call).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], expected)
                page = review(None, {path: source.encode()}, [record(path, source, call)],
                              whole_match=True, facts=FACT, contract=ARG)
                self.assertEqual(bool(select(page, "guarded-range")[0]), expected != "absent")

    def test_short_circuit_preserves_defined_int32_operations(self):
        limits = dict(ARG,minParameter=-(1<<31),maxParameter=(1<<31)-1)
        good = draw("if (tone < 0 || tone >= 7 || tone + 1 > 7) return; emit(tone + 1);")
        self.check(ask(good,"emit(tone + 1)",limits),"absent",(7,0,0,1,7))
        for body in ("emit(tone + 1);","if (tone + 1 > 7) return; emit(tone + 1);"):
            self.assertEqual(ask(draw(body),"emit(tone + 1)",limits).reason.value,"unsupported")
        self.check(ask(draw("emit(tone);"),"emit(tone)",limits),"present",
                   (1<<32,1<<31,(1<<31)-8,-(1<<31),(1<<31)-1))

    def test_input_partition_equals_an_independent_count(self):
        for factor in (0,1,2,5):
            for bias in (0,2,8):
                src = (f"def paint(x):\n    y = {bias} - x * {factor}\n"
                       "    if (x < -6 or x > 8) and x != 15:\n        return\n"
                       "    if y == 2:\n        y = 0\n    emit(y)\n")
                values = [bias-x*factor for x in range(-6,9)] + [bias-15*factor]
                values = [0 if y==2 else y for y in values]
                below = sum(v<0 for v in values)
                above = sum(v>7 for v in values)
                with self.subTest(factor=factor,bias=bias):
                    self.check(ask(src,"emit(y)",path="panel.py"),
                               "present" if below+above else "absent",
                               (16,below,above,min(values),max(values)))

    def test_unconfirmed_operand_on_any_path_is_retained(self):
        for body in ("emit(1, other(tone));", "emit(tone*tone);",
                     "emit(tone / 2);", "if (tone < 7) { tint(); } emit(tone);"):
            call = body[body.index("emit("):-1]
            result = ask(draw(body),call)
            self.assertEqual(result.reason.value,"unsupported")

    def test_queue_replays_segments_and_condition(self):
        import json
        from copy import deepcopy
        from jstring.shape_schema import digest
        path,term = "Palette.java","emit(tone)"
        src = draw("if (tone < 0 || tone > 7) return; emit(tone);")
        data = review(None,{path:src.encode()},[record(path,src,term)],whole_match=True,facts=FACT,contract=ARG)
        self.assertFalse(select(json.loads(json.dumps(data)),"guarded-range")[0])
        for change in ("range","op","limits","total","site","report"):
            changed = deepcopy(data)
            f = changed["items"][0]["after"]["facts"][FACT]
            if change=="range":
                f["pieces"][0][0] = 1
            elif change=="op":
                f["program"][0]["test"][0] = "and"
            elif change=="limits":
                f["policy"]["maxAllowed"] = 6
            elif change=="total":
                f["below"] = False
            elif change=="site":
                f["program"][-1]["at"]["byteOffset"]["start"] += 1
            else:
                f["program"].pop()
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(changed,"guarded-range")[0],change)

    def test_sql_queue_requires_a_complete_partition(self):
        from jstring.shape_schema import digest
        term = "WHERE tone >= 0 AND tone <= 7"
        src = "SELECT tone FROM palette "+term
        data = review(None,{"paint.sql":src.encode()},[record("paint.sql",src,term)],whole_match=True,
                      facts=FACT,contract=WHERE)
        self.assertFalse(select(data,"guarded-range")[0])
        f = data["items"][0]["after"]["facts"][FACT]
        f["filter"]["falseRanges"].clear()
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(data,"guarded-range")[0])
