"""Finite palette sums after counted loops, with initial x from -2 through 4."""

from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


OPTIONS = dict(ARG, arithmetic="finite", minParameter=-2, maxParameter=4,
               minAllowed=0, maxAllowed=3)
CALL = "emit(y)"


def drawings():
    yield "py", """def draw(x):
    y = 0
    for i in range(x):
        y += i
    emit(y)
"""
    yield "rs", """fn draw(x: i32) {
    let mut y = 0;
    for i in 0..x { y += i; }
    emit(y);
}"""
    yield "go", """package palette
func draw(x int) {
    y := 0
    for i := 0; i < x; i++ { y += i }
    emit(y)
}
"""
    for ext, header, decl in (
        ("java", "class Palette { static void draw(int x)", "int {}"),
        ("c", "void draw(int x)", "int {}"),
        ("cpp", "void draw(int x)", "int {}"),
        ("js", "function draw(x)", "let {}"),
        ("ts", "function draw(x: number): void", "let {}: number"),
        ("tsx", "function draw(x: number): void", "let {}: number"),
        ("ets", "function draw(x: number): void", "let {}: number"),
    ):
        yield ext, (header + " { " + decl.format("y") + " = 0; "
                    "for (" + decl.format("i") + " = 0; i < x; i++) { y += i; } "
                    "emit(y); }" + (" }" if ext == "java" else ""))


class CountedRanges(TestCase):
    def check(self, ext, source, maximum, above, **changes):
        opts = dict(OPTIONS, **changes)
        f = ask(source, CALL, opts, "Palette." + ext).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "present" if above else "absent", f.get("reasons"))
        self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (7, 0, maximum))
        self.assertEqual((f["below"], f["above"]), (0, above))

    def test_half_open_sum_in_ten_languages(self):
        # The seven observed values are 0, 0, 0, 0, 1, 3, 6.
        for ext, source in drawings():
            with self.subTest(ext=ext):
                self.check(ext, source, 6, 1)

    def test_continue_still_advances_the_counter_and_break_stops_the_sum(self):
        src = dict(drawings())["java"].replace(
            "y += i;", "if (i == 1) { continue; } if (i == 3) { break; } y += i;")
        # Only x = 3 and x = 4 include the stroke at i = 2.
        self.check("java", src, 2, 2, maxAllowed=1)

    def test_descending_python_and_inclusive_rust_ranges(self):
        # Both visit the same positive marks, giving 0, 0, 0, 1, 3, 6, 10.
        sources = dict(drawings())
        self.check("py", sources["py"].replace("range(x)", "range(x, 0, -1)"), 10, 2)
        self.check("rs", sources["rs"].replace("0..x", "0..=x"), 10, 2)

    def test_python_range_captures_stop_before_the_body(self):
        src = dict(drawings())["py"].replace("y += i", "x = 0\n        y += i")
        self.check("py", src, 6, 1)

    def test_empty_ranges_leave_the_initial_value(self):
        src = dict(drawings())["py"].replace("range(x)", "range(5, x)")
        self.check("py", src, 0, 0)

    def test_unknown_iterator_and_invalid_step_do_not_prove_a_range(self):
        for iterator in ("strokes(x)", "range(0, x, 0)"):
            with self.subTest(iterator=iterator):
                src = dict(drawings())["py"].replace("range(x)", iterator)
                f = ask(src, CALL, OPTIONS, "Palette.py").answer["facts"][FACT]
                self.assertEqual(f["comparison"], "unknown")

    def test_python_iterable_does_not_reuse_the_body_binding(self):
        src = dict(drawings())["py"].replace("y += i","y += i\n        i = 100")
        self.check("py",src,6,1)
        result = ask(src.replace(CALL,"emit(i)"),"emit(i)",OPTIONS,"p.py")
        self.assertEqual(result.reason.value,"unsupported")
        self.assertEqual(ask("def range(i):\n    return i\n"+src,CALL,OPTIONS,"p.py").reason.value,"unsupported")

    def test_classic_condition_reads_current_state_and_counter_scope_ends(self):
        src = dict(drawings())["java"].replace("y += i;","x = 0; y += i;")
        self.check("java",src,0,0)
        bad = src.replace(CALL,"emit(i)")
        self.assertEqual(ask(bad,"emit(i)",OPTIONS).answer["facts"][FACT]["comparison"],"unknown")

    def test_counter_reuse_and_replay(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        src = """class Panel {
            static void paint(int x) {
                int y=0;
                for (int i=0; i<x; i+=1) { y+=i; }
                for (int i=0; i<x; ++i) { y-=i; }
                emit(y);
            }
        }"""
        path = "Panel.java"
        page = review(None,{path:src.encode()},[record(path,src,CALL)],whole_match=True,
                      facts=FACT,contract=OPTIONS)
        self.assertFalse(select(page,"guarded-range")[0])
        for change in ("counter","kind","update"):
            edited = deepcopy(page)
            f = edited["items"][0]["after"]["facts"][FACT]
            loop = next(step for step in f["program"] if step["op"]=="while")
            if change=="counter":
                loop["post"]["slot"] = 1
            elif change=="kind":
                loop["post"]["op"] = "exit"
            else:
                loop["post"]["value"][-1][1] = 2
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(edited,"guarded-range")[0],change)
