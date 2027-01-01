"""Hand-counted palette ranges through ordinary local integer helpers."""
from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


LOCAL = dict(ARG, helpers="locals")
CLAMP = """
    static int clamp(int shade) {
        if (shade < 0) { return 0; }
        if (shade > 7) { return 7; }
        return shade;
    }
"""


def palette(body, helpers=CLAMP):
    return "class Palette {" + helpers + "static void draw(int x) {" + body + "} }"


class RangeHelpers(TestCase):
    def check(self, source, call, comparison, counts, path="Palette.java"):
        fact = ask(source, call, LOCAL, path).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], comparison)
        keys = ("reached", "below", "above", "minimum", "maximum")
        self.assertEqual(tuple(fact[key] for key in keys), counts)

    def test_early_returns_rejoin_at_observation(self):
        self.check(palette("emit(clamp(x));"), "emit(clamp(x))", "absent", (51, 0, 0, 0, 7))

    def test_one_unclamped_edge(self):
        helper = CLAMP.replace("shade > 7", "shade > 8")
        source = palette("int saved = clamp(x); emit(saved);", helper)
        self.check(source, "emit(saved)", "present", (51, 0, 1, 0, 8))

    def test_nested_call_with_two_parameters(self):
        helpers = CLAMP + """
        static int tint(int tone, int step) {
            int copy = tone;
            return clamp(copy + step);
        }
        """
        source = palette("if (x > 3) { return; } emit(tint(x, 2));", helpers)
        self.check(source, "emit(tint(x, 2))", "absent", (24, 0, 0, 0, 5))

    def test_two_calls_keep_separate_parameter_values(self):
        helper = "static int offset(int x, int step) { return x + step; }"
        source = palette("int warm = offset(x, 5); int cool = offset(x, 1); emit(warm - cool);", helper)
        self.check(source, "emit(warm - cool)", "absent", (51, 0, 0, 4, 4))

    def test_python_partial_lower_bound(self):
        source = """def shade(tone):
    if tone < -2:
        return 0
    return tone

def draw(x):
    if x > 7:
        return
    saved = shade(x)
    emit(saved)
"""
        self.check(source, "emit(saved)", "present", (28, 2, 0, -2, 7), "palette.py")

    def test_go_upper_bound_only(self):
        source = """package paint
func shade(tone int) int {
    if tone > 7 { return 7 }
    return tone
}
func draw(x int) { emit(shade(x)) }
"""
        self.check(source, "emit(shade(x))", "present", (51, 20, 0, -20, 7), "palette.go")

    def test_unproved_helper_result_is_unknown(self):
        for expr in ("mist(shade)", "clamp(shade)"):
            with self.subTest(expr=expr):
                helper = CLAMP.replace("return shade;", "return " + expr + ";")
                source = palette("emit(clamp(x));", helper)
                fact = ask(source, "emit(clamp(x))", LOCAL).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], "unknown")

    def test_local_helpers_require_opt_in(self):
        source = palette("emit(clamp(x));")
        fact = ask(source, "emit(clamp(x))", ARG).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], "unknown")

    def test_helper_in_a_lazy_guard_and_unbraced_return(self):
        plus = "static int lift(int x) { if (x < 0) return 0; return x + 1; }"
        src = palette("if (x > 6 || lift(x) < 1) return; emit(lift(x));",plus)
        limits = dict(LOCAL,minParameter=-(1<<31),maxParameter=(1<<31)-1)
        f = ask(src,"emit(lift(x))",limits).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["minimum"],f["maximum"]),(7,1,7))
        self.assertEqual(len(f["calls"]),2)
        eager = src.replace("x > 6 || lift(x) < 1","lift(x) < 1 || x > 6")
        self.assertEqual(ask(eager,"emit(lift(x))",limits).reason.value,"unsupported")

    def test_uncovered_return_and_later_shadow(self):
        src = palette("emit(clamp(x));",CLAMP.replace("return shade;",""))
        self.assertEqual(ask(src,"emit(clamp(x))",LOCAL).reason.value,"unsupported")
        src = "def tint(x):\n    return 0\ndef draw(y):\n    emit(tint(y))\n    tint = 1\n"
        self.assertEqual(ask(src,"emit(tint(y))",LOCAL,"a.py").reason.value,"unsupported")

    def test_invalid_helper_mode_or_sql(self):
        from tests.test_guarded_range import WHERE
        for policy in (dict(LOCAL,helpers=True),dict(LOCAL,helpers="any"),dict(WHERE,helpers="locals")):
            self.assertEqual(ask(palette("emit(x);"),"emit(x)",policy).reason.value,"invalid_input")

    def test_queue_replays_child_frames_and_call_evidence(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        path,call = "Palette.java","emit(clamp(x))"
        src = palette("if (clamp(x) < 0) return; "+call+";")
        data = review(None,{path:src.encode()},[record(path,src,call)],whole_match=True,
                      facts=FACT,contract=LOCAL)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("calls","arity","return","missing","disabled","temporary"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            step = f["program"][-2]
            if change=="calls":
                f["calls"].pop()
            elif change=="arity":
                step["arguments"].append(["int",0])
            elif change=="return":
                step["body"][0]["then"][0]["value"] = ["int",-1]
            elif change=="missing":
                step["body"].pop()
            elif change=="disabled":
                del f["policy"]["helpers"]
            else:
                step["slot"] = 0
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
