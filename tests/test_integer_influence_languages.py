"""Selected integer coordinates and arrival changes in drawing lessons."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "input_influence"
OPTIONS = dict(model="integers", domains=[[0, 2], [0, 2]], mask=1, outputMask=1)


def drawings(call, guarded):
    body = "if x > 0:\n        " + call if guarded else call
    yield "Palette.py", f"def paint(x, y):\n    {body}\n"
    for ext, head in (
        ("java", "class Palette { static void paint(int x, int y)"),
        ("c", "void paint(int x, int y)"),
        ("cpp", "void paint(int x, int y)"),
        ("go", "package palette\nfunc paint(x int, y int)"),
        ("rs", "fn paint(x: i32, y: i32)"),
        ("js", "function paint(x, y)"),
        ("ts", "function paint(x: number, y: number): void"),
        ("tsx", "function paint(x: number, y: number): void"),
        ("ets", "function paint(x: number, y: number): void"),
    ):
        stmt = call if ext == "go" else call + ";"
        if guarded:
            test = "x > 0" if ext in ("go", "rs") else "(x > 0)"
            stmt = f"if {test} {{ {stmt} }}"
        yield "Palette." + ext, head + " { " + stmt + " }" + (" }" if ext == "java" else "")


def observe(files, path, call, **options):
    start = files[path].encode().index(call.encode())
    req = Request(path, start, start + len(call.encode()), FACT, dict(OPTIONS, **options))
    return Inspector(files).decide(req).answer["facts"][FACT]


class IntegerInfluenceLanguages(TestCase):
    def check(self, call, output, guarded, expected):
        for path, src in drawings(call, guarded):
            with self.subTest(path=path, call=call, output=output):
                f = observe({path: src}, path, call, outputMask=output)
                self.assertEqual(f["comparison"], expected, f.get("reasons"))
                self.assertIs(f["changesValue"], expected == "changes")
                self.assertIs(f["changesReach"], guarded)
                self.assertEqual((f["rows"], f["reached"]), (9, 6 if guarded else 9))

    def test_cancellation_is_stable(self):
        self.check("emit(x-x,y)", 1, False, "stable")

    def test_second_output_tracks_the_first_input(self):
        self.check("emit(y,x)", 2, False, "changes")

    def test_guard_only_changes_arrival_for_the_first_output(self):
        self.check("emit(y,x)", 1, True, "reach-only")

    def test_separate_caller_routes_do_not_supply_each_others_witness(self):
        path = "art/hue.py"
        files = {
            path: "from tone import lift\ndef view(t):\n    emit(lift(t),t)\n",
            "art/tone.py": "def lift(n):\n    return n + 1\n",
            "art/board.py": ("from hue import view\n"
                             "def border(x):\n    view(x-x)\n"
                             "def fill(x):\n    view(x-x+2)\n"),
        }
        options = dict(domains=[[0, 2]], callers="snapshot", helpers="snapshot")
        # The first output is always 1 on border and always 3 on fill.
        f = observe(files, path, "emit(lift(t),t)", **options)
        self.assertEqual(f["comparison"], "stable", f.get("reasons"))
        self.assertFalse(f["changesValue"])
        self.assertFalse(f["changesReach"])
        files["art/board.py"] = files["art/board.py"].replace("x-x+2", "x+2")
        changed = observe(files, path, "emit(lift(t),t)", **options)
        self.assertEqual(changed["comparison"], "changes", changed.get("reasons"))
        self.assertTrue(changed["changesValue"])
        self.assertFalse(changed["changesReach"])
