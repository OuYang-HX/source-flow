"""Trace guarded palette coordinates back to callers in sibling modules."""

from unittest import TestCase

from jstring import Inspector, Request


OPTIONS = dict(selection="argument", argument=0, callers="snapshot",
               minParameter=0, maxParameter=4, minAllowed=0, maxAllowed=4)
VIEW = "def view(t):\n    emit(t)\n"


def observe(ext, board, hue, *, term="emit(t)", extras=None, options=OPTIONS):
    path = "art/hue." + ext
    files = {path: hue, "art/board." + ext: board, **(extras or {})}
    start = hue.encode().index(term.encode())
    query = Request(path, start, start + len(term.encode()), "guarded_range", options)
    return Inspector(files).decide(query).answer["facts"]["guarded_range"]


class ReverseModules(TestCase):
    def check_route(self, ext, board, hue):
        f = observe(ext, board, hue)
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["reached"], f["above"], f["minimum"], f["maximum"]), (5, 1, 1, 5))
        route, = f["routes"]
        edge, = route
        self.assertEqual((edge["sourceFile"], edge["targetFile"]),
                         ("art/board." + ext, "art/hue." + ext))

    def test_python_named_and_module_aliases(self):
        for header, callee in (("from hue import view", "view"),
                               ("from hue import view as panel", "panel"),
                               ("import hue", "hue.view"),
                               ("import hue as h", "h.view")):
            with self.subTest(header=header):
                self.check_route("py", f"{header}\ndef draw(x):\n    {callee}(x+1)\n", VIEW)

    def test_ecma_named_and_renamed_exports(self):
        for ext in ("js", "ts", "tsx", "ets"):
            number, void = ("", "") if ext == "js" else (": number", ": void")
            hue = f"export function view(t{number}){void} {{ emit(t); }}"
            for binding, callee in (("view", "view"), ("view as panel", "panel")):
                with self.subTest(ext=ext, binding=binding):
                    board = (f'import {{ {binding} }} from "./hue";\n'
                             f"function draw(x{number}){void} {{ {callee}(x+1); }}")
                    self.check_route(ext, board, hue)

    def test_return_helpers_on_both_sides_of_the_route(self):
        # Each module binds its own shift. Together the two offsets cancel.
        board = ("from hue import view\nfrom lift import gain as shift\n"
                 "def draw(x):\n    view(shift(x))\n")
        hue = "from trim import lower as shift\ndef view(t):\n    emit(shift(t))\n"
        extras = {"art/lift.py": "def gain(n):\n    return n + 1\n",
                  "art/trim.py": "def lower(n):\n    return n - 1\n"}
        f = observe("py", board, hue, term="emit(shift(t))", extras=extras,
                    options=dict(OPTIONS, helpers="snapshot"))
        self.assertEqual(f["comparison"], "absent", f.get("reasons"))
        self.assertEqual((f["reached"], f["above"], f["minimum"], f["maximum"]), (5, 0, 0, 4))

    def test_indirect_or_recursive_incoming_paths_are_unknown(self):
        for ext, board, hue in (
            ("py", "from hue import view\ndef draw(x):\n    panel = view\n    panel(x+1)\n", VIEW),
            ("py", "from hue import view\ndef draw(x):\n    view(x+1)\n    draw(x)\n", VIEW),
            ("js", 'import { view } from "./hue"; function draw(x) { const panel = view; panel(x); }',
             "export function view(t) { emit(t); }"),
            ("js", 'import { view } from "./hue"; function draw(x) { view(x+1); draw(x); }',
             "export function view(t) { emit(t); }"),
        ):
            with self.subTest(board=board):
                self.assertEqual(observe(ext, board, hue)["comparison"], "unknown")
