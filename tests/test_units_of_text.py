"""Local checks on built-in text units without executing the selected source."""
from dataclasses import replace
import json
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls
from jstring.units_of_text import TextRequirement, describe


def _site(ext, marked, *, extra=None):
    file = "Caption." + ext
    before, expr, after = marked.split("§")
    view = Inspector({file: before + expr + after, **(extra or {})})
    ev = view.evaluator
    start = len(before.encode())
    node = ev.exact_node(file, start, start + len(expr.encode()))
    if node is None:
        raise AssertionError("expected a byte-exact text site")
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


def _compare(site, unit):
    return describe(*site, requirement=TextRequirement(site[1], site[2], unit))


class TextUnitsTest(unittest.TestCase):
    def assert_open(self, fact):
        self.assertEqual(fact["kind"], "text-units")
        self.assertEqual(fact["status"], "unknown")
        self.assertFalse(fact["complete"])
        self.assertTrue(fact["reasons"])
        for key in ("basis", "count", "counts", "unit", "expression", "operand", "operation", "comparison"):
            self.assertIsNone(fact[key])

    def test_primitive_unit_by_syntax(self):
        for ext, source, basis, unit, count in (
            ("py", 'def size(): return §len("A𠮷文")§', "code-points", "unicode-scalars", 3),
            ("go", 'package ui\nfunc size() int {return §len("A𠮷文")§}\n', "bytes", "utf8-bytes", 8),
            ("rs", 'fn size()->usize{§"A𠮷文".len()§}', "bytes", "utf8-bytes", 8),
            ("java", 'class Caption { int size(){return §"A𠮷文".length()§;} }', "utf16-units", "utf16-units", 4),
        ):
            with self.subTest(ext=ext):
                fact = describe(*_site(ext, source))
                self.assertTrue(fact["complete"])
                self.assertEqual((fact["basis"], fact["unit"], fact["count"]), (basis, unit, count))
                self.assertEqual(fact["counts"], {"unicode-scalars": 3, "utf8-bytes": 8, "utf16-units": 4})
                self.assertIsNone(fact["comparison"])

    def test_ecmascript_and_arkts(self):
        for ext in ("js", "ts", "tsx", "ets"):
            with self.subTest(ext=ext):
                annotation = "" if ext == "js" else ": number"
                site = _site(ext, "function size()" + annotation + "{return §'🐟界'.length§;}")
                self.assertEqual(describe(*site)["count"], 3)
                item = _compare(site, "utf8-bytes")["comparison"]
                self.assertEqual(item, dict(unit="utf8-bytes", count=7, sameUnit=False,
                                            sameCount=False, status="different-count"))

    def test_same_number_does_not_mean_same_unit(self):
        site = _site("py", '§len("页")§')
        first = _compare(site, "utf16-units")
        self.assertEqual(first["comparison"]["status"], "equal-count")
        self.assertFalse(first["comparison"]["sameUnit"])
        self.assertTrue(first["comparison"]["sameCount"])
        self.assertEqual(_compare(site, "unicode-scalars")["comparison"]["status"], "same-unit")
        self.assertIsNone(describe(*site)["comparison"])

    def test_no_normalization_or_segmentation(self):
        for text, counts in (("ó", (1, 2, 1)), ("o\u0301", (2, 3, 2)),
                             ("👨\u200d👧", (3, 11, 5)), ("\ufeff", (1, 3, 1)), ("", (0, 0, 0))):
            site = _site("js", f'function title(){{return §"{text}"§;}}')
            result = describe(*site)
            self.assertEqual(result["counts"], dict(zip(("unicode-scalars", "utf8-bytes", "utf16-units"),
                                                        counts, strict=True)))
            for key in ("comparison", "unit", "operation", "count", "basis"):
                self.assertIsNone(result[key])
            self.assert_open(_compare(site, "unicode-scalars"))

    def test_literal_addition_only(self):
        site = _site("java", 'class Caption {int size(){return §("🌀" + "x" + "頁").length()§;}}')
        result = describe(*site)
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["counts"]["utf8-bytes"], 8)
        for expr in ('("a" + 2)', '(name + "x")', '("a" + item())'):
            site = _site("js", "function size(){return §" + expr + ".length§;}")
            self.assert_open(describe(*site))

    def test_common_escaped_characters(self):
        for ext, src in (
            ("js", r'function size(){return §"x\\\n\"".length§;}'),
            ("py", r'def size(): return §len("x\\\n\"")§'),
            ("java", r'class Caption {int size(){return §"x\\\n\"".length()§;}}'),
            ("rs", r'fn size() -> usize { §"x\\\n\"".len()§ }'),
        ):
            with self.subTest(ext=ext):
                fact = describe(*_site(ext, src))
                self.assertEqual(fact["count"], 4)

    def test_non_text_and_unconfirmed_encodings(self):
        for ext, source in (
            ("js", r'function count(){return §"\uD83D".length§;}'),
            ("js", 'function count(){return §["x"].length§;}'),
            ("ts", 'type Caption = §"Page"§;'),
            ("tsx", 'function card(){return <i title=§"a&amp;b"§/>;}'),
            ("py", 'def size(): return §len(b"text")§'),
            ("py", '# coding: latin-1\ndef size(): return §len("é")§'),
            ("go", 'package ui\nfunc size() int {return §len("\\x80")§}\n'),
            ("rs", 'fn size()->usize{§b"bytes".len()§}'),
            ("c", 'const char* title(void){return §"abc"§;}'),
        ):
            with self.subTest(ext=ext):
                self.assert_open(describe(*_site(ext, source)))

    def test_shadowed_or_unavailable_builtin(self):
        for source in (
            'def size(len): return §len("title")§',
            'def size(ℓen): return §len("title")§',
            'def len(x): return 1\ndef size(): return §len("title")§',
            'def size():\n    len = other\n    return §len("title")§',
        ):
            self.assert_open(describe(*_site("py", source)))
        go = 'package ui\nfunc size() int { return §len("title")§ }\n'
        self.assert_open(describe(*_site("go", go, extra={"More.go": "package ui\nfunc len(s string)int{return 1}"})))
        rust = 'fn size() -> usize { let title = "a"; §title.len()§ }'
        self.assert_open(describe(*_site("rs", rust)))

    def test_requirement_and_selection_must_belong_to_this_tree(self):
        src = 'function size(){return §"é".length§;}'
        site = _site("js", src)
        flow, file, node, unit = site
        other = _site("js", src)
        doc = TextRequirement(file, node, "utf8-bytes")
        for invalid in (replace(doc, expression=other[2]), replace(doc, file="Else.js"),
                        replace(doc, unit="pixels"), replace(doc, expression=node.child_by_field_name("object")),
                        replace(doc, unit=[]), {"unit": "utf8-bytes"}):
            self.assert_open(describe(*site, requirement=invalid))
        self.assert_open(describe(flow, file, None, unit))
        self.assert_open(describe(flow, file, other[2], unit))
        self.assert_open(describe(flow, file, node, other[3]))

    def test_budget_is_on_decoded_text(self):
        for n in (256, 257):
            site = _site("js", 'function size(){return §"' + "🧩" * n + '".length§;}')
            result = describe(*site)
            if n == 256:
                self.assertEqual(result["counts"]["unicode-scalars"], 256)
                self.assertEqual(result["count"], 512)
            else:
                self.assert_open(result)
        chain = " + ".join(['"a"'] * 9)
        self.assert_open(describe(*_site("py", f'def size(): return §len({chain})§')))

    def test_evidence_contains_only_positions_and_counts(self):
        marked = '// 标题\nfunction caption(){return §"privateLabel🧩".length§;}'
        site = _site("ts", marked)
        result = _compare(site, "unicode-scalars")
        self.assertEqual(result["operand"]["file"], site[1])
        self.assertEqual(result["expression"]["line"], 2)
        self.assertEqual(result["operand"]["byteOffset"]["start"], marked.replace("§", "").encode().index(b'"'))
        self.assertNotIn("privateLabel", json.dumps(result))
        self.assertNotIn("caption", json.dumps(result))
        result["counts"].clear()
        result["comparison"].clear()
        self.assertEqual(_compare(site, "unicode-scalars")["comparison"]["status"], "different-count")


if __name__ == "__main__":
    unittest.main()
