"""Selected operand initialization in small, unexecuted layout examples."""
import unittest
from unittest.mock import patch

from jstring import Inspector


def operand(ext, marked):
    start = len(marked[:marked.index("@pad")].encode())
    file = "view." + ext
    view = Inspector({file: marked.replace("@pad", "pad")})
    return view.at(file, start, start + 3, facts="initialization")["facts"]["initialization"]


class EagerReadTests(unittest.TestCase):
    def check(self, ext, source, status="assigned"):
        with self.subTest(ext=ext, source=source):
            result = operand(ext, source)
            self.assertEqual(result["status"], status, result)
            if status == "unknown":
                self.assertFalse(result["complete"])
                self.assertTrue(result["reasons"])
                self.assertIsNone(result["definitelyInitialized"])
            else:
                self.assertTrue(result["complete"], result)
                row, = result["uses"]
                self.assertEqual(row["byteOffset"]["start"], len(source[:source.index("@pad")].encode()))
                self.assertEqual(row["status"], status)

    def test_python_calls_and_displays(self):
        for expr in ("@pad(3)", "panel.draw(1, width=@pad)", "panel[@pad:]", "@pad.width",
                     "panel.draw({@pad: (1, 2)})", "{@pad, 3}", "[panel.draw(@pad)]"):
            self.check("py", "def size(panel,pad):\n    return " + expr)
        self.check("py", "def size(panel,wide):\n    if wide: pad=4\n    return panel.draw(width=@pad)", "mixed")
        self.check("py", "def size(panel):\n    return @pad(panel)\n    pad=panel.draw", "unassigned")
        self.check("py", "def size(panel,pad):\n    return panel.draw(@pad=2)", "unknown")

    def test_ecma_bases_computed_keys_and_ordinary_arguments(self):
        for ext in ("js", "ts", "tsx", "ets"):
            for expr in ("@pad(2)", "new @pad(4)", "tiles[1].draw(@pad)", "tiles[@pad]",
                         "[@pad]", "{width:@pad}", "{@pad}", "{[@pad]: 2}"):
                self.check(ext, "function size(tiles,pad){return " + expr + ";}")
            self.check(ext, "function size(tiles){let pad;tiles[@pad]=4;}", "implicit")
            self.check(ext, "function size(tiles,pad){return tiles.@pad;}", "unknown")

    def test_nested_optional_chains_and_anonymous_optional_tokens(self):
        for ext in ("js", "ts", "tsx", "ets"):
            for expr in ("panel?.draw(@pad)", "panel.draw?.(@pad)", "panel?.body.draw(inner(@pad))",
                         "panel?.layout()[@pad]", "panel?.[@pad]", "panel.draw?.().width[@pad]"):
                self.check(ext, "function size(panel,pad){return " + expr + ";}", "unknown")
        self.check("ts", "function size(panel,pad){return panel?.body!.draw(@pad);}", "unknown")

    def test_java_receiver_array_and_constructor_roles(self):
        for expr in ("@pad.draw(3)", "@pad.width", "new Cell(@pad)", "new Cell[]{@pad, other}",
                     "draw(prepare(), @pad)"):
            self.check("java", "class V{Object size(Cell pad,Cell other){return " + expr + ";}}")
        self.check("java", "class V{void size(int[] cells,int pad){cells[@pad]=2;}}")
        self.check("java", "class V{void size(int[] pad){@pad[0]=2;}}")
        self.check("java", "class V{int size(int pad){return @pad();}}", "unknown")
        self.check("java", "class V{int size(){int pad;return draw(@pad);}}", "unassigned")

    def test_failure_of_an_earlier_local_read_blocks_later_evidence(self):
        for ext, source in [
            ("py", "def size(pad):\n    return draw(row,@pad)\n    row=1"),
            ("java", "class V{int size(int pad){int row;return draw(row,@pad);}}"),
            ("js", "function size(pad){return draw(row,@pad);let row=2;}"),
        ]:
            with self.subTest(ext=ext):
                answer = operand(ext, source)
                self.assertEqual(answer["status"], "unknown")
                self.assertIn("preceding local read", str(answer["reasons"]))
        self.check("js", "function size(pad){let row;return draw(row,@pad);}")
        self.check("py", "def size(pad):\n    return draw(prepare(),@pad)")

    def test_plain_python_store_has_different_order_from_augmented_store(self):
        self.check("py", "def size(pad):\n    row.width=@pad\n    row=panel")
        self.check("py", "def size(pad):\n    row.width+=@pad\n    row=panel", "unknown")
        self.check("py", "def size(pad):\n    @pad.width=row\n    row=2", "unknown")
        self.check("py", "def size(pad,row):\n    @pad.width=row")

    def test_normal_assignment_after_call_and_exception_join(self):
        self.check("py", "def size(draw,row):\n    pad=draw(row)\n    return @pad")
        self.check("py", "def size(draw):\n    pad=draw(row)\n    row=2\n    return @pad", "unknown")
        self.check("java", "class V{int size(View row){int pad=row.width;return @pad;}}")
        self.check("java", "class V{int size(View row){int pad;try{pad=row.width;}catch(Exception e){}return @pad;}}",
                   "unknown")

    def test_deferred_optional_and_unevaluated_operands_remain_unknown(self):
        for expr in ("draw(*@pad)", "draw(**@pad)", "[*@pad]", "{**@pad}", "draw(1 if wide else @pad)",
                     "wide and draw(@pad)", "(draw(@pad) for row in cells)", "lambda: draw(@pad)"):
            self.check("py", "def size(wide,pad,cells):\n    return " + expr, "unknown")
        for expr in ("draw(...@pad)", "[...@pad]", "{...@pad}", "wide ? [@pad] : []",
                     "wide && draw(@pad)", "()=>draw(@pad)", "draw`${@pad}`"):
            self.check("js", "function size(wide,pad){return " + expr + ";}", "unknown")
        for ext in ("c", "cpp"):
            self.check(ext, "int size(int pad){return sizeof(draw(@pad));}", "unknown")
        self.check("py", "@register(@pad)\ndef size(pad):\n    return pad", "unknown")
        self.check("py", "def size(pad,row=@pad):\n    return row", "unknown")
        self.check("js", "function size(pad,row=@pad){return row;}", "unknown")

    def test_evidence_limits_do_not_let_opaque_operands_through(self):
        with patch("jstring.initialization._MAX_DEPTH", 2):
            self.check("js", "function size(pad){return draw(inner(@pad));}", "unknown")
        with patch("jstring.initialization._MAX_WORK", 0):
            self.check("py", "def size(pad):\n    return draw(width=@pad)", "unknown")
