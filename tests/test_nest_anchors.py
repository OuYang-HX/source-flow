"""Set AST_GREP and CWE_GRAMMARS to run the real CLI tests."""
import json
import os
import unittest
from unittest.mock import patch

from evaluation.quality import nest_anchors as nest


def drawing(key, source, language="python"):
    return dict(id=key, language=language, source=source)


class DrawingTests(unittest.TestCase):
    def scan(self, cases):
        if not os.getenv("AST_GREP") or not os.getenv("CWE_GRAMMARS"):
            self.skipTest("set AST_GREP and CWE_GRAMMARS for integration")
        return nest.anchors(cases, os.environ["AST_GREP"], os.environ["CWE_GRAMMARS"])

    def test_languages(self):
        c = "for(int i=0;i<3;i++){}"
        js = "for(let i=0;i<3;i++){}"
        sources = {
            "java": ("class Drawing { void paint(){", c, "} }"),
            "javascript": ("function paint(){", js, "}"),
            "typescript": ("function paint():void {", js, "}"),
            "tsx": ("function paint():void {", js, "}"),
            "arkts": ("function paint():void {", js, "}"),
            "python": ("def paint():\n    ", "for i in range(3): pass", "\n"),
            "go": ("package art\nfunc paint(){", "for i:=0;i<3;i++ {}", "}\n"),
            "c": ("void paint(void){", c, "}"),
            "cpp": ("void paint(){", c, "}"),
            "rust": ("fn paint(){", "for i in 0..3 {}", "}"),
        }
        cases = [drawing(lang, a+b+c, lang) for lang, (a,b,c) in sources.items()]
        expected = {lang: [[len(a), len(a+b)]] for lang, (a,b,_) in sources.items()}
        self.assertEqual(self.scan(cases), expected)

    def test_nested_and_empty(self):
        prefix = "# 画布\ndef paint():\n    "
        loop = "for i in range(2):\n        for j in range(3):\n            pass"
        data = (prefix + loop).encode()
        cases = [drawing("../画", data.decode()), drawing("blank", "def paint(): pass")]
        expected = {"../画": [[data.index(b"for"), len(data)], [data.rindex(b"for"), len(data)]],
                    "blank": []}
        self.assertEqual(nest.positions(cases), expected)
        self.assertEqual(self.scan(cases), expected)
        self.assertEqual(self.scan(cases[1:]), {"blank": []})
        self.assertEqual(nest.anchors([], None, None), {})

    def test_invalid(self):
        item = drawing("a", "def paint(): pass")
        for cases in (None, [item, item], [dict(item, label=True)], [dict(item, language="x")],
                      [dict(item, source="def (")], [dict(item, id=42)], [{}]):
            with self.assertRaises(ValueError):
                nest.anchors(cases, None, None)

    def test_inconsistent_output(self):
        source = "for x in range(2): pass"
        row = dict(file="Drawing0000.py", language="Python", severity="info",
                   ruleId="classroom-python", text=source,
                   range=dict(byteOffset=dict(start=0, end=len(source))))
        for rows in ([], [row, row], [dict(row, file="../Drawing0000.py")],
                     [dict(row, text="")], [dict(row, range=dict(byteOffset=dict(start=False, end=23)))]):
            output = b"\n".join(json.dumps(r).encode() for r in rows)
            with patch.object(nest, "_scan", return_value=output), self.assertRaises(ValueError):
                nest.anchors([drawing("a", source)], None, None)
