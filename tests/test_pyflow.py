import unittest

import tree_sitter_python
from tree_sitter import Language, Parser

from jstring.pyflow import evaluate


def check(src):
    parts = src.split("«")
    buf = bytearray(parts[0].encode())
    spans = []
    for part in parts[1:]:
        marked, rest = part.split("»")
        start = len(buf)
        buf.extend(marked.encode())
        spans.append((start, len(buf)))
        buf.extend(rest.encode())
    root = Parser(Language(tree_sitter_python.language())).parse(bytes(buf)).root_node
    assert not root.has_error, root
    targets = [root.named_descendant_for_byte_range(a, b) for a, b in spans]
    assert [(t.start_byte, t.end_byte) for t in targets] == spans
    values = evaluate(root, targets, "python")
    return [values[t] for t in targets]


class PythonTests(unittest.TestCase):
    def test_assignment_and_append(self):
        values = check('''x: str = "新"
a = b = x + "页"
show(«a»)
a += "面"
show(«a»)
a = read()
show(«a»)
a = b
show(«a»)
''')
        self.assertEqual([v.values for v in values], [("新页",), ("新页面",), (), ("新页",)])

    def test_local_scope(self):
        values = check('''x = "Outer"
def first(x):
    show(«x»)
    x = "First"
    return «x»
def second():
    return «x»
''')
        self.assertEqual([v.values for v in values], [(), ("First",), ()])

    def test_f_strings(self):
        values = check(r'''s = "页"
show(«f"{{{s}}} \n" "A"»)
show(«f"👋 {s + '面'}"»)
show(«fr"\n{s}"»)
show(«"\u4e2d\x61\n"»)
show(«f"你好{user}"»)
show(«f"{s=}"»)
show(«f"{s!r}"»)
show(«f"{s:8}"»)
show(«b"a"»)
''')
        self.assertEqual([v.values for v in values], [
            ("{页} \nA",), ("👋 页面",), ("\\n页",), ("中a\n",), (), (), (), (), ()
        ])

    def test_line_breaks_and_invalid_escapes(self):
        for prefix in ("", "r"):
            src = 'show(«' + prefix + '"""one\r\ntwo\rthree"""»)'
            self.assertEqual(check(src)[0].values, ("one\ntwo\nthree",))
        self.assertEqual(check(r'show(«"a\rb"»)')[0].values, ("a\rb",))
        for expr in [r'"\uD800"', r'"\x1"', r'"\U00110000"']:
            self.assertEqual(check(f"show(«{expr}»)")[0].kind, "unknown")

    def test_if_and_elif(self):
        values = check('''def f(flag):
    x = "Start"
    if flag:
        x = "A"
    elif flag2: x = "B"
    else: x = "C"
    show(«x»)
    if flag:
        x = read()
    show(«x»)
    if flag:
        return
    else:
        x = "After"
    show(«x»)
''')
        self.assertCountEqual(values[0].values, ["A", "B", "C"])
        self.assertEqual(values[1].kind, "unknown")
        self.assertEqual(values[2].values, ("After",))

    def test_optional_else_and_conditional(self):
        values = check('''x = "Start"
if flag: x = "A"
show(«x»)
show(«"Y" if flag else "N"»)
if True: x = "New"
show(«x»)
''')
        self.assertCountEqual(values[0].values, ["Start", "A"])
        self.assertEqual(values[1].values, ("Y", "N"))
        self.assertEqual(values[2].values, ("New",))

    def test_unknown_writes_and_shadowing(self):
        for stmt in ["del x", "for x in things: pass", "x, y = pair", "x *= 2",
                     "display(x := read())", "if flag: x = read()", "x = user.title"]:
            with self.subTest(stmt=stmt):
                self.assertEqual(check('x = "old"\n' + stmt + '\nshow(«x»)')[0].kind, "unknown")
        for arg in ["item.«x»", "[«x» for x in seq]", "lambda x: «x»"]:
            self.assertEqual(check('x = "old"\nshow(' + arg + ')')[0].kind, "unknown")

    def test_python_identifier_normalization(self):
        values = check('K = "A"\nK = "B"\nshow(«K»)')
        self.assertEqual(values[0].values, ("B",))

    def test_unknown_scope_and_recovery(self):
        values = check('''def draw():
    x = "Old"
    for part in names:
        x += part
    show(«x»)
    x = "New"
    show(«x»)

def outer():
    x = "Old"
    def inner():
        nonlocal x
        x = "New"
    inner()
    show(«x»)
''')
        self.assertEqual([v.values for v in values], [(), ("New",), ()])
