"""Static declaration environments, with no execution or imports of the input text."""
from hashlib import sha256
from types import SimpleNamespace
import unittest

from evaluation.quality import declaration_binding as ledger
from jstring import Inspector
from jstring.declaration_binding import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _direct(view, file, start, end, key, resolver=None):
    assert key == "declaration_binding"
    node = view.evaluator.exact_node(file, start, end)
    assert node is not None
    return describe(resolver or TypedCalls(view.evaluator), file, node,
                    SimpleNamespace(node=enclosing(node), lang="python"))


def _at(caller, target, selected, **extra):
    view = Inspector({"page.py": caller, "tray.py": target, **extra})
    pos = caller.encode().index(selected.encode())
    return _direct(view, "page.py", pos, pos + len(selected.encode()), "declaration_binding")


class DeclarationBinding(unittest.TestCase):
    def test_frozen_inputs_roles_and_histories(self):
        self.assertEqual(sha256(ledger.encode(ledger.examples())).hexdigest(),
                         "94c5540778c257ba3da109ccec9b904356e16992829fca0deaa3a0988dab42f0")
        rows = ledger.assess("declaration_binding")
        self.assertEqual(ledger.summary(rows, "grade"), {
            "panel": {"conditional": 40, "protected": 41}, "history": {"conditional": 7, "protected": 2},
            "different": []})

    def test_unicode_and_implicit_receiver_origins(self):
        target = ("from __future__ import annotations\n"
                  "class 格:\n"
                  "    '''小格'''\n"
                  "    @classmethod\n"
                  "    def 标记(cls, /, *values, 色=0): pass\n")
        selected = "画.格.标记(*(11, 12), **{'色': 31})"
        caller = "import tray as 画\n" + selected
        row = _at(caller, target, selected)
        self.assertEqual(row["kind"], "python-declaration-binding")
        self.assertEqual(row["contract"], "compatible")
        self.assertEqual((row["implicit"], row["written"], row["positional"], row["keywords"]), (1, 2, 2, 1))
        self.assertEqual([a["writtenIndex"] for a in row["arguments"]], [None, 0, 0, 1])
        self.assertEqual([p["arguments"] for p in row["parameters"]], [[0], [1, 2], [3]])
        self.assertEqual(row["arguments"][0]["kind"], "receiver")
        for entry, source, file, token in (
                (row["arguments"][0], caller, "page.py", "画.格"),
                (row["arguments"][-1], caller, "page.py", "31"),
                (row["parameters"][2], target, "tray.py", "色")):
            self.assertEqual(entry["file"], file)
            start, end = entry["byteOffset"]["start"], entry["byteOffset"]["end"]
            self.assertEqual(source.encode()[start:end].decode(), token)
        self.assertTrue(any("descriptor" in a for a in row["assumptions"]))

    def test_unrelated_imports_and_missing_roots_are_not_resolved(self):
        caller = "import tray as shelf, blank\nfrom labels import Size\nshelf.fill(2)\n"
        target = "from sizes import Size\ndef fill(k: Size, *, color=1): return k\n"
        data = _at(caller, target, "shelf.fill(2)", **{"labels.py": "if", "blank.py": "from other import *\n"})
        self.assertEqual(data["contract"], "compatible")
        self.assertTrue(any("initialization" in a for a in data["assumptions"]))

    def test_alias_identity_and_caller_declaration(self):
        head = "from tray import point as mark\n"
        target = "def point(size): return size\n"
        for code, verdict in (
                ("from shade import point as other\nmark(4)", "compatible"),
                ("from tray import point as other\nmark(4)", "compatible"),
                ("from shade import point as mark\nmark(4)", "unknown"),
                ("from tray import point as other\nother.__defaults__ = (4,)\nmark(4)", "unknown"),
                ("def sample(x, x): return mark(4)", "unknown"),
                ("def sample(x=2, y): return mark(4)", "unknown"),
                ("def sample(x=other()): return mark(4)", "unknown"),
                ("def outer():\n    mark(4)\n    class mark: pass", "unknown"),
                ("def outer():\n    mark(4)\n    import other as mark", "unknown")):
            with self.subTest(code=code):
                self.assertEqual(_at(head + code, target, "mark(4)")["contract"], verdict)
        for unbound in ("point(4)", "tray.point(4)"):
            self.assertFalse(_at(head + unbound, target, unbound)["complete"])
        rewritten = "import tray as left, tray as right\nright.point = 1\nleft.point(4)"
        self.assertFalse(_at(rewritten, target, "left.point(4)")["complete"])

    def test_nonlocal_competing_paths_and_size(self):
        caller, selected = "from tray import fill\nfill(2)", "fill(2)"
        target = "def fill(k): return k\n"
        for key in ("Tray.pyi", "other/tray/__init__.py", "tray/tools.py", "other\\tray.py",
                    "other/TRAY.PY", "ｔray.py", "a" * 4097):
            with self.subTest(length=len(key)):
                row = _at(caller, target, selected, **{key: ""})
                self.assertEqual(row["contract"], "unknown")
                self.assertTrue(row["reasons"])

    def test_assignment_within_interpolation_is_not_a_docstring(self):
        target = "class Brush:\n    @staticmethod\n    def fill(n): pass\n"
        for statement in ("f'{(Brush := 1)}'\n", "    f'{(fill := 1)}'\n"):
            answer = _at("from tray import Brush\nBrush.fill(1)", target + statement, "Brush.fill(1)")
            self.assertFalse(answer["complete"])
            self.assertFalse(answer["parameters"] or answer["arguments"] or answer["evidence"])

    def test_capture_or_local_shadowing_anywhere_in_caller(self):
        header = "from tray import paint\ndef show():\n    "
        for body in (
                "try:\n    pass\nexcept NameError as paint:\n    paint(3)",
                "with table as paint:\n    paint(3)",
                "for paint in (1,):\n    paint(3)",
                "match item:\n    case paint:\n        paint(3)",
                "paint(3)\ndel paint", "paint(3)\npaint: int",
                "def row(*, width=(paint:=4)): pass\npaint(3)",
                "paint(3)\n[(paint:=4) for n in (1, 2)]"):
            with self.subTest(body=body):
                answer = _at(header + body.replace("\n", "\n    "), "def paint(n): pass\n", "paint(3)")
                self.assertEqual(answer["contract"], "unknown")

    def test_mutations_and_conditional_cycles(self):
        caller, target = "import tray\ntray.paint(2)", "def paint(n): pass\n"
        for part in ("if wide:\n    import page\n", "def zoom():\n    global paint\n    paint = 1\n",
                     "def zoom():\n    with palette as pen.paint:\n        pass\n", "paint.__kwdefaults__ = {}\n"):
            with self.subTest(part=part):
                answer = _at(caller, target + part, "tray.paint(2)")
                self.assertFalse(answer["complete"])

    def test_syntax_phase_does_not_claim_argument_evaluation(self):
        answer = _at("from tray import pen\npen(k=1, k=2)", "def pen(k): pass", "pen(k=1, k=2)")
        self.assertEqual((answer["stage"], answer["issues"]), ("syntax", ["duplicateKeyword"]))
        self.assertFalse(any("complete normally" in a for a in answer["assumptions"]))

    def test_class_receiver_consumes_budget(self):
        for count, verdict in ((63, "compatible"), (64, "unknown")):
            expr = "Pen.show(" + ", ".join(["1"] * count) + ")"
            answer = _at("from tray import Pen\n" + expr,
                         "class Pen:\n    @classmethod\n    def show(*numbers): pass\n", expr)
            self.assertEqual(answer["contract"], verdict)

    def test_cache_values_are_private_across_queries_and_edits(self):
        selected = "tile(9)"
        caller = "from tray import tile\n" + selected
        files = {"page.py": caller, "tray.py": "def tile(k): pass\n"}
        view = Inspector(files)
        span = (caller.index(selected), len(caller))
        resolver = TypedCalls(view.evaluator)
        original = _direct(view, "page.py", *span, "declaration_binding", resolver)
        original["parameters"][0]["arguments"].clear()
        original["evidence"].clear()
        second = _direct(view, "page.py", *span, "declaration_binding", resolver)
        self.assertEqual(second["parameters"][0]["arguments"], [0])
        self.assertTrue(second["evidence"])
        moved = view.updated({**files, "tray.py": "def tile(*, k): pass\n"})
        after = _direct(moved, "page.py", *span, "declaration_binding")
        self.assertEqual(after["contract"], "incompatible")
        self.assertEqual(second["contract"], "compatible")
        self.assertFalse(view.at("page.py", *span, facts="call_binding")["facts"]["call_binding"]["complete"])

    def test_public_cache_isolation_and_language_override(self):
        selected = "tile(8)"
        caller = "from tray import tile\n" + selected
        files = {"page.py": caller, "tray.py": "def tile(k): pass\n"}

        def read(view):
            return ledger.public(view, "page.py", caller.index(selected), len(caller), "declaration_binding")

        view = Inspector(files)
        answer = read(view)
        answer["parameters"][0]["byteOffset"].clear()
        answer["arguments"][0]["parameter"] = None
        self.assertEqual(read(view), read(Inspector(files)))
        overridden = view.updated(files, languages={"tray.py": "javascript"})
        self.assertEqual(read(overridden)["contract"], "unknown")
        self.assertEqual(read(overridden.updated(files)), read(view))

    def test_source_index_eviction_keeps_success_and_failure_separate(self):
        files, caller, spans = {}, "", []
        for i in range(36):
            files[f"palette{i}.py"] = "def dot(n): pass\n" if i % 2 else "def dot("
            caller += f"from palette{i} import dot as shade{i}\n"
            expr = f"shade{i}(8)"
            spans.append((len(caller), len(caller) + len(expr)))
            caller += expr + "\n"
        view = Inspector({"page.py": caller, **files})
        resolver = TypedCalls(view.evaluator)
        rows = [_direct(view, "page.py", *span, "declaration_binding", resolver) for span in spans]
        self.assertEqual([r["contract"] for r in rows], ["unknown", "compatible"] * 18)
        for span, expected in zip(spans[:2], rows[:2], strict=True):
            self.assertEqual(_direct(view, "page.py", *span, "declaration_binding", resolver), expected)

    def test_incomplete_selector_or_foreign_tree(self):
        source = "from tray import tile\ntile(2)"
        original = Inspector({"page.py": source, "tray.py": "def tile(k): pass\n"})
        other = Inspector({"page.py": source, "tray.py": "def tile(k): pass\n"})
        node = original.evaluator.exact_node("page.py", source.index("tile("), len(source))
        resolver = TypedCalls(other.evaluator)
        unit = SimpleNamespace(node=enclosing(node), lang="python")
        for selected in (node, node.child_by_field_name("function"), None):
            self.assertFalse(describe(resolver, "page.py", selected, unit)["complete"])


if __name__ == "__main__":
    unittest.main()
