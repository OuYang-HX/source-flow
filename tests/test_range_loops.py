"""Finite drawing ranges observed after a local brush-position loop."""

from unittest import TestCase

from tests.test_guarded_range import ARG, FACT, ask


CALL = "emit(y)"
LIMITS = dict(ARG, minParameter=-4, maxParameter=4, minAllowed=4, maxAllowed=4)
FINITE = dict(LIMITS, arithmetic="finite")


def drawings():
    yield "py", """def draw(x):
    y = x
    while y < 4:
        y = y + 1
    emit(y)
"""
    yield "go", """package palette
func draw(x int) {
    y := x
    for y < 4 { y = y + 1 }
    emit(y)
}
"""
    yield "rs", """fn draw(x: i32) {
    let mut y = x;
    while y < 4 { y = y + 1; }
    emit(y);
}"""
    for ext, head, local in (
        ("java", "class Palette { static void draw(int x)", "int y"),
        ("c", "void draw(int x)", "int y"),
        ("cpp", "void draw(int x)", "int y"),
        ("js", "function draw(x)", "let y"),
        ("ts", "function draw(x: number): void", "let y: number"),
        ("tsx", "function draw(x: number): void", "let y: number"),
        ("ets", "function draw(x: number): void", "let y: number"),
    ):
        yield ext, (head + " { " + local + " = x; while (y < 4) { y = y + 1; } "
                    "emit(y); }" + (" }" if ext == "java" else ""))


class RangeLoops(TestCase):
    def test_all_inputs_reach_the_fourth_mark_in_ten_languages(self):
        for ext, source in drawings():
            with self.subTest(ext=ext):
                f = ask(source, CALL, FINITE, "Palette." + ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))
                self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (9, 4, 4))

    def test_continue_skips_the_stop_until_the_first_positive_mark(self):
        source = """def draw(x):
    y = x
    while y < 4:
        y = y + 1
        if y <= 0:
            continue
        break
    emit(y)
"""
        f = ask(source, CALL, FINITE, "Palette.py").answer["facts"][FACT]
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["reached"], f["minimum"], f["maximum"], f["below"]), (9, 1, 4, 7))

    def test_return_in_loop_excludes_rows_from_the_final_observation(self):
        source = """class Palette {
    static void draw(int x) {
        int y = x;
        while (y < 4) {
            if (y == 0) { return; }
            y = y + 1;
        }
        emit(y);
    }
}"""
        f = ask(source, CALL, FINITE).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "absent", f.get("reasons"))
        self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (4, 4, 4))

    def test_iteration_limit_counts_body_visits(self):
        source = dict(drawings())["py"]
        # From -4, reaching 60 takes exactly 64 visits. Reaching 61 takes 65.
        options = dict(FINITE, minAllowed=60, maxAllowed=61)
        edge = ask(source.replace("y < 4", "y < 60"), CALL, options, "Palette.py")
        self.assertEqual(edge.answer["facts"][FACT]["comparison"], "absent")
        over = ask(source.replace("y < 4", "y < 61"), CALL, options, "Palette.py")
        self.assertEqual(over.reason.value, "exhausted")

    def test_no_loop_assumption_in_default_arithmetic(self):
        f = ask(dict(drawings())["py"], CALL, LIMITS, "Palette.py").answer["facts"][FACT]
        self.assertEqual(f["comparison"], "unknown")

    def test_loop_temporary_rebinding_and_nested_transfers(self):
        source = """class Palette {
            static int lift(int i) { return i + 1; }
            static void draw(int x) {
                int y = x;
                int a = 0;
                while (lift(y) < 5) {
                    y = lift(y);
                    a = 0;
                    while (a < 3) {
                        ++a;
                        if (a == 1) continue;
                        break;
                    }
                }
                emit(y);
            }
        }"""
        policy = dict(FINITE,helpers="locals")
        f = ask(source,CALL,policy).answer["facts"][FACT]
        self.assertEqual((f["comparison"],f.get("reached")),("absent",9),f.get("reasons"))

    def test_compound_updates_in_ten_syntaxes(self):
        for ext,src in drawings():
            with self.subTest(ext=ext):
                source = src.replace("y = y + 1","y += 1")
                f = ask(source,CALL,FINITE,"p."+ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"],"absent",f.get("reasons"))

    def test_unfinished_or_repeated_observation_cannot_be_dropped(self):
        src = dict(drawings())["py"]
        for bad in (src.replace("y + 1","y"),src.replace("    emit(y)","        emit(y)"),
                    src.replace("    emit(y)","    else:\n        y = 3\n    emit(y)")):
            f = ask(bad,CALL,FINITE,"p.py").answer["facts"][FACT]
            self.assertEqual(f["comparison"],"unknown")

    def test_review_rechecks_the_loop_body_and_bound(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        path,src = "p.py",dict(drawings())["py"]
        data = review(None,{path:src.encode()},[record(path,src,CALL)],whole_match=True,
                      facts=FACT,contract=FINITE)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("guard","step","control","overlap","repeat"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            loop = f["program"][1]
            if change=="guard":
                loop["test"][2][1] = 6
            elif change=="step":
                loop["body"][0]["value"][2][1] = 2
            elif change=="control":
                loop["body"][0]["op"] = "break"
            elif change=="overlap":
                loop["scratch"] = [0]
            else:
                loop["body"].clear()
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
