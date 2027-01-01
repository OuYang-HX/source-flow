"""Eight drawing shades reach the same local offset in ten syntaxes."""

from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


LOCAL = dict(ARG, helpers="locals")
CALL = "emit(lift(x))"
DRAWINGS = {
    "py": """def lift(x):
    return x + 1

def draw(x):
    if x < -1:
        return
    if x >= 7:
        return
    emit(lift(x))
""",
    "java": """class Palette {
    static int lift(int x) { return x + 1; }
    static void draw(int x) {
        if (x < -1) { return; }
        if (x >= 7) { return; }
        emit(lift(x));
    }
}""",
    "go": """package palette
func lift(x int) int { return x + 1 }
func draw(x int) {
    if x < -1 { return }
    if x >= 7 { return }
    emit(lift(x))
}
""",
    "rs": """fn lift(x: i32) -> i32 { return x + 1; }
fn draw(x: i32) {
    if x < -1 { return; }
    if x >= 7 { return; }
    emit(lift(x));
}""",
    "c": """int lift(int x) { return x + 1; }
void draw(int x) {
    if (x < -1) { return; }
    if (x >= 7) { return; }
    emit(lift(x));
}""",
    "cpp": """int lift(int x) { return x + 1; }
void draw(int x) {
    if (x >= 7) { return; }
    if (x < -1) { return; }
    emit(lift(x));
}""",
    "js": """function lift(x) { return x + 1; }
function draw(x) {
    if (x < -1) { return; }
    if (x >= 7) { return; }
    emit(lift(x));
}""",
    "ts": """function lift(x: number): number { return x + 1; }
function draw(x: number): void {
    if (x < -1) { return; }
    if (x >= 7) { return; }
    emit(lift(x));
}""",
    "tsx": """function lift(x: number): number { return x + 1; }
function draw(x: number): void {
    if (x >= 7) { return; }
    if (x < -1) { return; }
    emit(lift(x));
}""",
    "ets": """function lift(x: number): number { return x + 1; }
function draw(x: number): void {
    if (x < -1) { return; }
    if (x >= 7) { return; }
    emit(lift(x));
}""",
}


class RangeHelperLanguages(TestCase):
    def test_local_offset_after_two_guards(self):
        for ext, source in DRAWINGS.items():
            with self.subTest(ext=ext):
                f = ask(source, CALL, LOCAL, "Palette." + ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))
                self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (8, 0, 7))
                self.assertEqual((f["below"], f["above"]), (0, 0))

    def test_unmatched_arity_and_duplicate_definition(self):
        bad = {
            "java": DRAWINGS["java"].replace("lift(int x)", "lift(int x, int step)"),
            "py": "def lift(x):\n    return x + 2\n\n" + DRAWINGS["py"],
        }
        for ext, source in bad.items():
            with self.subTest(ext=ext):
                f = ask(source, CALL, LOCAL, "Palette." + ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "unknown")

    def test_helper_expansion_requires_opt_in(self):
        f = ask(DRAWINGS["js"], CALL, ARG, "Palette.js").answer["facts"][FACT]
        self.assertEqual(f["comparison"], "unknown")

    def test_signed_decimal_keeps_native_suffixes_and_wider_literals_unknown(self):
        for ext in ("c","cpp"):
            for literal in ("-01", "-1U", "-2147483648"):
                with self.subTest(ext=ext, literal=literal):
                    src = DRAWINGS[ext].replace("-1",literal)
                    f = ask(src,CALL,LOCAL,"Palette."+ext).answer["facts"][FACT]
                    self.assertEqual(f["comparison"],"unknown")
