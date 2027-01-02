"""Trace a caption through a sibling return helper and a separate caller."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "argument_sources"
OPTIONS = dict(boundary="snapshot", selection="argument", returns="text", linkage="snapshot")
EXTENSIONS = ("py", "js", "ts", "tsx", "ets")


def drawing(ext, opened=False):
    value = "ink" if opened else '"rose"'
    if ext == "py":
        params = "ink" if opened else ""
        helper = 'def badge(word):\n    return "r-" + word\n'
        panel = "from ribbon import badge\ndef paint(title):\n    emit(badge(title))\n"
        board = f"from panel import paint\ndef draw({params}):\n    paint({value})\n"
    else:
        text, void = ("", "") if ext == "js" else (": string", ": void")
        params = "ink" + text if opened else ""
        helper = f'export function badge(word{text}){text} {{ return "r-" + word; }}'
        panel = ('import { badge } from "./ribbon";\n'
                 f'export function paint(title{text}){void} {{ emit(badge(title)); }}')
        board = ('import { paint } from "./panel";\n'
                 f'function draw({params}){void} {{ paint({value}); }}')
    return {"art/ribbon." + ext: helper, "art/panel." + ext: panel, "art/board." + ext: board}


def observe(files, ext, term="badge(title)"):
    path = "art/panel." + ext
    start = files[path].encode().index(term.encode())
    req = Request(path, start, start + len(term.encode()), FACT, OPTIONS)
    return Inspector(files).decide(req).answer["facts"][FACT]["comparison"]


class LinkedTextImports(TestCase):
    def test_closed_and_open_drawing_inputs(self):
        for ext in EXTENSIONS:
            for opened, expected in ((False, "literal-only"), (True, "parameter-component")):
                with self.subTest(ext=ext, opened=opened):
                    self.assertEqual(observe(drawing(ext, opened), ext), expected)

    def test_python_qualified_return_and_renamed_caller(self):
        files = drawing("py")
        files["art/panel.py"] = ("import ribbon as r\ndef paint(title):\n"
                                 "    emit(r.badge(title))\n")
        files["art/board.py"] = 'from panel import paint as tint\ndef draw():\n    tint("blue")\n'
        self.assertEqual(observe(files, "py", "r.badge(title)"), "literal-only")

    def test_ecma_aliases_on_both_edges(self):
        for ext in EXTENSIONS[1:]:
            with self.subTest(ext=ext):
                files = drawing(ext)
                panel, board = "art/panel." + ext, "art/board." + ext
                files[panel] = files[panel].replace("{ badge }", "{ badge as label }").replace(
                    "badge(title)", "label(title)")
                files[board] = files[board].replace("{ paint }", "{ paint as tint }").replace(
                    'paint("rose")', 'tint("rose")')
                self.assertEqual(observe(files, ext, "label(title)"), "literal-only")

    def test_missing_sibling_cannot_use_an_unrelated_namesake(self):
        for ext in EXTENSIONS:
            with self.subTest(ext=ext):
                files = drawing(ext)
                files["other/ribbon." + ext] = files.pop("art/ribbon." + ext)
                self.assertEqual(observe(files, ext), "unknown")

    def test_cyclic_return_across_modules(self):
        files = drawing("py")
        files["art/ribbon.py"] = "from trim import edge\ndef badge(word):\n    return edge(word)\n"
        files["art/trim.py"] = "from ribbon import badge\ndef edge(word):\n    return badge(word)\n"
        self.assertEqual(observe(files, "py"), "unknown")

    def test_recursive_return_and_local_shadowing(self):
        for ext in ("py", "js"):
            with self.subTest(ext=ext, case="recursive"):
                files = drawing(ext)
                helper = "art/ribbon." + ext
                files[helper] = files[helper].replace('"r-" + word', "badge(word)")
                self.assertEqual(observe(files, ext), "unknown")
            with self.subTest(ext=ext, case="shadowed"):
                files = drawing(ext)
                panel = "art/panel." + ext
                if ext == "py":
                    files[panel] += "    badge = title\n"
                else:
                    files[panel] = files[panel].replace("emit(", "const badge = title; emit(")
                self.assertEqual(observe(files, ext), "unknown")
