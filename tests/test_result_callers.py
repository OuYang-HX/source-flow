"""Every drawing caller must check the result forwarded from the marker."""
from unittest import TestCase

from jstring import Inspector, Request


POLICY = dict(property="unchecked", callers="snapshot")
PY = "art/hue.py"
JAVA = "art/Hue.java"
COLOR = "def color(x):\n    return marker(x)\n"
HUE = """package art;
class Hue {
    static int color(int x) { int tone = marker(x); return tone; }
}
"""


def comparison(files, path):
    term = b"marker(x)"
    start = files[path].encode().index(term)
    item = Request(path, start, start + len(term), "result_use", POLICY)
    return Inspector(files).decide(item).answer["facts"]["result_use"]["comparison"]


class ResultCallers(TestCase):
    def test_python_renamed_import_and_independent_checks(self):
        board = """from hue import color as shade
def warm(x):
    tone = shade(x)
    if tone < 0:
        return
def cool(y):
    ink = shade(y)
    if ink != 0:
        return
"""
        files = {PY: COLOR, "art/board.py": board}
        self.assertEqual(comparison(files, PY), "absent")
        files["art/board.py"] = board.replace("    if ink != 0:\n        return", "    return")
        self.assertEqual(comparison(files, PY), "present")

    def test_java_local_result_forwarded_through_two_static_calls(self):
        files = {
            JAVA: HUE,
            "art/Strip.java": """package art;
class Strip {
    static int tint(int x) { return Hue.color(x); }
}
""",
            "art/Board.java": """package art;
class Board {
    static void warm(int x) {
        int code = Strip.tint(x);
        if (code < 0) { return; }
    }
    static void cool(int y) {
        int tone = Strip.tint(y);
        if (tone == 0) { return; }
    }
}
""",
        }
        self.assertEqual(comparison(files, JAVA), "absent")
        files["art/Board.java"] = files["art/Board.java"].replace("if (code < 0) { return; }", "return;")
        self.assertEqual(comparison(files, JAVA), "present")

    def test_return_without_visible_caller_is_unknown(self):
        for path, source in ((PY, COLOR), (JAVA, HUE)):
            with self.subTest(path=path):
                self.assertEqual(comparison({path: source}, path), "unknown")

    def test_recursive_forwarding_is_unknown(self):
        files = {PY: COLOR, "art/board.py": """from hue import color
def tint(x):
    if x > 0:
        return tint(x - 1)
    return color(x)
def draw(x):
    ink = tint(x)
    if ink < 0:
        return
"""}
        self.assertEqual(comparison(files, PY), "unknown")
