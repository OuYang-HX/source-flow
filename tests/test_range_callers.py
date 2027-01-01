"""Palette observations reached through named same-file callers."""
from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


CALLERS = dict(ARG, callers="locals")
PANEL = "static void panel(int shade) { emit(shade); }"


def palette(methods):
    return "class Palette { " + PANEL + methods + " }"


class RangeCallers(TestCase):
    def check(self, source, comparison, counts, path="Palette.java", options=CALLERS):
        fact = ask(source, "emit(shade)", options, path).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], comparison)
        keys = ("reached", "below", "above", "minimum", "maximum")
        self.assertEqual(tuple(fact[key] for key in keys), counts)

    def test_multilevel_arguments_share_the_root_input(self):
        source = palette("""
            static void stripe(int low, int high) { panel(high - low); }
            static void band(int first, int second) { stripe(second, first); }
            static void draw(int x) { band(x + 6, x + 1); }
        """)
        self.check(source, "absent", (51, 0, 0, 5, 5))

    def test_independent_roots_count_overlapping_inputs_twice(self):
        source = palette("""
            static void light(int x) {
                if (x >= 0 && x <= 7) { panel(x); }
            }
            static void dark(int y) {
                if (y >= 0 && y <= 7) { panel(y + 1); }
            }
        """)
        self.check(source, "present", (16, 0, 1, 0, 8))

    def test_python_exclusive_call_sites(self):
        source = """def panel(shade):
    emit(shade)

def draw(tone):
    if tone < 0:
        panel(0)
    else:
        panel(tone)
"""
        self.check(source, "present", (51, 0, 23, 0, 30), "palette.py")

    def test_go_guard_applies_before_argument_shift(self):
        source = """package paint
func panel(shade int) { emit(shade) }
func draw(x int) {
    if x < 3 || x > 10 { return }
    panel(x - 3)
}
"""
        self.check(source, "absent", (8, 0, 0, 0, 7), "palette.go")

    def test_value_helper_and_caller_guard(self):
        source = palette("""
            static int tint(int n) {
                if (n > 7) { return 7; }
                return n;
            }
            static void draw(int x) {
                if (x < -1) { return; }
                panel(tint(x));
            }
        """)
        self.check(source, "present", (32, 1, 0, -1, 7), options=dict(CALLERS, helpers="locals"))

    def test_default_uses_only_observed_function_parameter(self):
        source = palette("static void draw(int x) { panel(3); }")
        self.check(source, "present", (51, 20, 23, -20, 30), options=ARG)
        self.check(source, "absent", (51, 0, 0, 3, 3))

    def test_missing_and_recursive_callers(self):
        recursive = """
            static void band(int x) {
                if (x > 0) { band(x - 1); } else { panel(x); }
            }
            static void draw(int x) { band(x); }
        """
        for methods in ("", recursive):
            with self.subTest(methods=methods):
                result = ask(palette(methods), "emit(shade)", CALLERS)
                self.assertEqual(result.answer["facts"][FACT]["comparison"], "unknown")

    def test_python_alias_cannot_be_ignored_alongside_direct_call(self):
        source = """def panel(shade):
    emit(shade)

def draw(x):
    panel(4)

def stripe(y):
    brush = panel
    brush(y)
"""
        result = ask(source, "emit(shade)", CALLERS, "palette.py")
        self.assertEqual(result.answer["facts"][FACT]["comparison"], "unknown")

    def test_ten_languages_from_one_matched_call(self):
        from tests.test_range_helper_languages import DRAWINGS,CALL
        for ext,source in DRAWINGS.items():
            with self.subTest(ext=ext):
                src = (source.replace(CALL,"lift(x)").replace("int lift(","void lift(")
                       .replace(") int {",") {").replace(" -> i32 {"," {")
                       .replace("): number {","): void {").replace("return x + 1","emit(x + 1)"))
                f = ask(src,"emit(x + 1)",CALLERS,"Palette."+ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"],"absent",f.get("reasons"))
                self.assertEqual((f["reachedByRoute"],f["minimum"],f["maximum"]),([8],0,7))

    def test_no_observation_and_empty_route(self):
        a = "static void dark(int x) { if (x > 30) { panel(x); } }"
        b = "static void light(int y) { if (y == 2) { panel(y); } }"
        self.assertEqual(ask(palette(a),"emit(shade)",CALLERS).reason.value,"unsupported")
        fact = ask(palette(a+b),"emit(shade)",CALLERS).answer["facts"][FACT]
        self.assertEqual(fact["reachedByRoute"],[0,1])
        self.assertEqual(fact["pieces"],[[1,2,2,1,0]])

    def test_unresolved_fan_in_and_budget(self):
        direct = "static void draw(int x) { panel(1); }"
        for bad in ("static void draw2(int x) { panel(opaque(x)); }",
                    "static void draw2(int x) { panel(x, x); }",
                    "static void draw2(int x) { tint(x); panel(0); }"):
            result = ask(palette(direct+bad),"emit(shade)",CALLERS)
            self.assertEqual(result.reason.value,"unsupported")
        src = palette("".join(direct.replace("draw","draw"+str(i)) for i in range(9)))
        self.assertEqual(ask(src,"emit(shade)",CALLERS).reason.value,"exhausted")

    def test_queue_replays_every_call_path(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        path,call = "Palette.java","emit(shade)"
        src = palette("""
            static int lift(int x) { return x + 1; }
            static void dark(int x) { if (x == 2) { panel(lift(x)); } }
            static void light(int y) { if (y == 3) { panel(y); } }
        """)
        contract = dict(CALLERS,helpers="locals")
        data = review(None,{path:src.encode()},[record(path,src,call)],whole_match=True,
                      facts=FACT,contract=contract)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("drop","repeat","arity","site","helper","count","piece","input"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            first = f["routes"][0][0]
            if change=="drop":
                f["routes"].pop()
            elif change=="repeat":
                f["routes"][1] = [first]
            elif change=="arity":
                first["expected"] = True
            elif change=="site":
                first["at"]["byteOffset"]["end"] -= 1
            elif change=="helper":
                first["program"][0]["then"][0]["body"][0]["value"] = ["int",12]
            elif change=="count":
                f["reachedByRoute"][1] = 0
            elif change=="piece":
                f["pieces"][0][0] = 1
            else:
                first["parameters"].clear()
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
