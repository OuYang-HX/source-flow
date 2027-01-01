"""Hand-counted drawing coordinates on the nine integers from -4 to 4."""

from unittest import TestCase

from tests.test_condition_state import ask as condition
from tests.test_guarded_range import ARG, FACT, ask


DOMAIN = dict(minParameter=-4, maxParameter=4)
FINITE = dict(ARG, **DOMAIN, arithmetic="finite")


def drawings(call):
    yield "py", f"def paint(x):\n    {call}\n"
    yield "go", f"package palette\nfunc paint(x int) {{ {call} }}\n"
    yield "rs", f"fn paint(x: i32) {{ {call}; }}"
    yield "java", f"class Palette {{ static void paint(int x) {{ {call}; }} }}"
    for ext in ("c", "cpp"):
        yield ext, f"void paint(int x) {{ {call}; }}"
    yield "js", f"function paint(x) {{ {call}; }}"
    for ext in ("ts", "tsx", "ets"):
        yield ext, f"function paint(x: number): void {{ {call}; }}"


class FiniteRangeLanguages(TestCase):
    def check(self, ext, src, call, policy, expected):
        f = ask(src, call, policy, "Palette." + ext).answer["facts"][FACT]
        low, high, below, above = expected
        self.assertEqual(f["comparison"], "present" if below or above else "absent",
                         f.get("reasons"))
        self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (9, low, high))
        self.assertEqual((f["below"], f["above"]), (below, above))

    def test_square_is_opt_in_for_all_ten_languages(self):
        call = "emit(x*x)"
        for ext, src in drawings(call):
            with self.subTest(ext=ext):
                self.check(ext, src, call, FINITE, (0, 16, 0, 4))
                result = ask(src, call, dict(ARG, **DOMAIN), "Palette." + ext)
                self.assertEqual(result.answer["facts"][FACT]["comparison"], "unknown")

    def test_remainder_sign_for_negative_coordinates(self):
        call = "emit(x % 3)"
        for ext, src in drawings(call):
            with self.subTest(ext=ext):
                # Outside Python only -4, -2 and -1 leave a negative remainder.
                expected = (0, 2, 0, 0) if ext == "py" else (-2, 2, 3, 0)
                self.check(ext, src, call, dict(FINITE, maxAllowed=2), expected)

    def test_floor_and_truncating_integer_division(self):
        self.check("py", "def paint(x):\n    emit(x // 3)\n", "emit(x // 3)",
                   FINITE, (-2, 1, 4, 0))
        self.check("c", "void paint(int x) { emit(x / 3); }", "emit(x / 3)",
                   FINITE, (-1, 1, 2, 0))

    def test_sql_square_equals_one_only_at_two_inputs(self):
        src = "SELECT x*x FROM palette;"
        opts = dict(DOMAIN, selection="formula", column="x", scale=0, offset=1,
                    arithmetic="finite")
        f = ask(src, "x*x", opts, "palette.sql").answer["facts"][FACT]
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["reached"], f["below"], f["above"], f["mismatches"]), (9, 1, 6, 7))

    def test_no_integer_square_is_two(self):
        stmt = "if (x*x == 2) { emit(x); }"
        src = "class Panel { static void paint(int x) { " + stmt + " } }"
        opts = dict(DOMAIN, property="always-false", arithmetic="finite")
        f = condition(src, stmt, opts).answer["facts"]["condition_state"]
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["trueCount"], f["falseCount"]), (0, 9))
