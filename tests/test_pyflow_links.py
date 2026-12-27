import unittest

import tree_sitter_python
from tree_sitter import Language, Parser

from jstring.pyflow import Index


TEXT = '''PREFIX: str = "今日"
TITLE = PREFIX + "简报"

def wrap(s: str) -> str:
    return f"【{s}】"

def label(text):
    return wrap(TITLE + text)

def current():
    return TITLE
'''


def query(source, files=None, path="ui/panel.py"):
    sources = dict(files or {})
    first, *parts = source.split("«")
    buf = bytearray(first.encode())
    spans = []
    for part in parts:
        marked, rest = part.split("»")
        start = len(buf)
        buf.extend(marked.encode())
        spans.append((start, len(buf)))
        buf.extend(rest.encode())
    sources[path] = buf.decode()
    parser = Parser(Language(tree_sitter_python.language()))
    roots = {f: parser.parse(s.encode()).root_node for f, s in sources.items()}
    assert not roots[path].has_error
    targets = [roots[path].named_descendant_for_byte_range(a, b) for a, b in spans]
    assert [(t.start_byte, t.end_byte) for t in targets] == spans
    idx = Index({k: v for k, v in roots.items() if not v.has_error}, {k: "python" for k in roots})
    values = idx.evaluate(path, targets)
    return [values[n] for n in targets]


class PythonLinkTests(unittest.TestCase):
    def test_module_and_imports(self):
        src = '''import titles as tx
from .titles import (TITLE as name, wrap as brackets)
from . import titles as labels
def draw(mode):
    local = name + ("!" if mode else "?")
    show(«tx.TITLE»)
    show(«brackets(local)»)
    show(«tx.wrap("首页")»)
    show(«tx.wrap(mode)»)
    show(«tx.wrap("目录")»)
    show(«tx.current()»)
    show(«labels.label("！")»)
'''
        values = query(src, {"ui/titles.py": TEXT})
        self.assertEqual([v.values for v in values], [
            ("今日简报",), ("【今日简报!】", "【今日简报?】"), ("【首页】",),
            (), ("【目录】",), ("今日简报",), ("【今日简报！】",),
        ])

    def test_same_module(self):
        values = query(TEXT + '''
def show_title():
    show(«wrap(TITLE)»)
    show(«label("!")»)

show(«current()»)
''')
        self.assertEqual([v.values for v in values], [("【今日简报】",), ("【今日简报!】",), ("今日简报",)])

    def test_unrelated_bindings_survive_declarations(self):
        values = query('''label = "首页"
def frame(s):
    return "[" + s + "]"
show(«frame(label)»)
import titles as t
show(«t.wrap(label)»)
def draw():
    item = "列表"
    from titles import wrap
    show(«wrap(item)»)
''', {"ui/titles.py": TEXT})
        self.assertEqual([v.values for v in values], [("[首页]",), ("【首页】",), ("【列表】",)])
        value, = query('label = "old"\nfrom missing import label\nshow(«label»)')
        self.assertEqual(value.kind, "unknown")

    def test_local_import_and_parent(self):
        src = '''def draw():
    from ..titles import TITLE, wrap
    show(«wrap(TITLE)»)
'''
        value, = query(src, {"project/titles.py": TEXT}, "project/ui/draw.py")
        self.assertEqual(value.values, ("【今日简报】",))

    def test_path_lookup_and_reexport(self):
        src = '''from .messages import value as title
show(«title»)
'''
        files = {"ui/messages.py": "from .titles import TITLE as value", "ui/titles.py": TEXT}
        self.assertEqual(query(src, files)[0].values, ("今日简报",))
        for new in ({"ui/./titles.py": TEXT}, {"ui/titles.py": "!"}, {"ui/titles/__init__.py": TEXT}):
            with self.subTest(new=new):
                self.assertEqual(query(src, files | new)[0].kind, "unknown")
        self.assertEqual(query(src, {"other/messages.py": "value = 'no'"})[0].kind, "unknown")

    def test_uncertain_globals_and_wrappers(self):
        src = "import titles\nshow(«titles.caption()»)"
        for module in [
            'caption = lambda: "X"',
            'TITLE = "A"\nTITLE = "B"\ndef caption(): return TITLE',
            'TITLE = "A"\nif flag: TITLE = "B"\ndef caption(): return TITLE',
            'TITLE = read()\ndef caption(): return TITLE',
            'TITLE = "old"\ndef change(x=(TITLE := "new")): pass\ndef caption(): return TITLE',
            'title = "old"\ndef caption(): return title',
            'TITLE = "old"\ndef change():\n global TITLE\n TITLE = "new"\ndef caption(): return TITLE',
            'def caption(): return "A"\ndef caption(): return "B"',
            'def caption(): return caption()',
            'def caption(): return title\ndef title(): return caption()',
            '@custom\ndef caption(): return "A"',
            'async def caption(): return "A"',
            'def caption():\n x = "X"\n return x',
            'def caption(): return "X"\nfrom texts import *',
            'def caption(): return f"{input()}"',
            'def caption(): return (a := "x")',
        ]:
            with self.subTest(module=module):
                self.assertEqual(query(src, {"ui/titles.py": module})[0].kind, "unknown")

    def test_cycles(self):
        src = "from titles import TITLE\nshow(«TITLE»)"
        for left, right in [
            ("from other import TITLE", "from titles import TITLE"),
            ("from other import NAME\nTITLE = NAME", "from titles import TITLE\nNAME = TITLE"),
            ("import other\nTITLE = other.wrap()", "import titles\ndef wrap(): return titles.TITLE"),
        ]:
            with self.subTest(left=left):
                value, = query(src, {"ui/titles.py": left, "ui/other.py": right})
                self.assertEqual(value.kind, "unknown")

    def test_package_shadow_or_external_write(self):
        src = "from . import titles as t\nshow(«t.TITLE»)"
        base = {"ui/titles.py": TEXT}
        for path, content in [
            ("ui/__init__.py", "from . import other as titles"),
            ("ui/edit.py", 'import titles\ntitles.TITLE = read()'),
            ("ui/edit.py", 'import titles as t\nsetattr(t, "TITLE", read())'),
            ("ui/edit.py", 'import titles as t\nvars(t)["TITLE"] = read()'),
            ("ui/edit.py", 'import titles as t\nt.__dict__["TITLE"] = read()'),
        ]:
            with self.subTest(content=content):
                self.assertEqual(query(src, base | {path: content})[0].kind, "unknown")
        self.assertEqual(query(src, base | {"ui/__init__.py": ""})[0].values, ("今日简报",))

    def test_shadowing_and_mutation(self):
        variants = [
            'def f(tx): show(«tx.TITLE»)',
            'def f():\n tx = read()\n show(«tx.TITLE»)',
            'def f():\n show(«tx.TITLE»)\n tx = other',
            'def f(wrap): show(«wrap("text")»)',
            'def f(TITLE): show(«TITLE»)',
            'def f():\n x = read()\n show(«wrap(x)»)',
            'tx.TITLE = "Other"\nshow(«tx.TITLE»)',
            'del tx.TITLE\nshow(«tx.TITLE»)',
            'def f():\n if flag: tx = read()\n show(«tx.TITLE»)',
            'show(«tx.wrap(name="text")»)',
        ]
        for body in variants:
            with self.subTest(body=body):
                src = 'import titles as tx\nfrom titles import TITLE, wrap\n' + body
                value, = query(src, {"ui/titles.py": TEXT})
                self.assertEqual(value.kind, "unknown")
