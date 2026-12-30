"""Classroom board syntax fixtures. Never execute the snippets."""
import os
import unittest
from unittest.mock import patch

from evaluation.quality import palette_anchors as palette


def examples():
    rows = []
    wrappers = {
        "java": "class Board { void draw() { %s } }",
        "python": "%s",
        "go": "package board\nfunc draw() { %s }\n",
        "rust": "fn draw() { %s }",
        "cpp": "void draw() { %s }",
        "c": "void draw() { %s }",
        **dict.fromkeys(("javascript", "typescript", "tsx", "arkts"), "%s"),
    }
    for lang, wrapper in wrappers.items():
        comment = "# 色\n" if lang == "python" else "/* 色 */ "
        for i, body in enumerate(("blue[1] = red[0];", "draw();")):
            rows.append(dict(id=f"../{lang}/{i}", language=lang, source=comment + wrapper % body))
    rows.extend([
        dict(id="union", language="sql", source="SELECT blue FROM board UNION SELECT red FROM board;"),
        dict(id="plain", language="sql", source="UPDATE board SET blue = 3;"),
    ])
    return rows


class PaletteTests(unittest.TestCase):
    def test_ranges(self):
        rows = examples()
        spans = palette.positions(rows)
        for row in rows:
            data = row["source"].encode()
            expected = [b"SELECT blue", b"SELECT red"] if row["language"] == "sql" else [
                b"blue[1]", b"red[0]"]
            self.assertEqual([data[a:b] for a, b in spans[row["id"]]],
                             [x for x in expected if x in data])

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("CWE_GRAMMARS"),
                         "set AST_GREP and CWE_GRAMMARS for eleven-grammar coverage")
    def test_live(self):
        rows = examples()
        self.assertEqual(palette.anchors(rows, os.environ["AST_GREP"], os.environ["CWE_GRAMMARS"]),
                         palette.positions(rows))

    def test_nested(self):
        rows = [dict(id="row", language="python", source="blue[red[0]]")]
        self.assertEqual(palette.positions(rows), {"row": [[0, 12], [5, 11]]})

    def test_validation(self):
        row = examples()[0]
        for bad in ([row, row], [dict(row, source=" ")], [dict(row, language="other")],
                    [dict(row, source="色" * 22000)], [dict(row, path="x")]):
            with self.assertRaises(ValueError):
                palette.positions(bad)

    def test_missing_hits(self):
        with patch.object(palette, "_scan", return_value=b"") as scan:
            with self.assertRaisesRegex(ValueError, "disagree"):
                palette.anchors(examples()[:2], None, None)
            scan.assert_called_once()
            self.assertEqual(list(scan.call_args.args[1]), ["Drawing0000.java", "Drawing0001.java"])
