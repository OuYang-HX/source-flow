"""Independent drawing examples. Only parse these strings."""
import os
import unittest
from unittest.mock import patch
import subprocess

from evaluation.quality.formal_locator import locate


DRAWINGS = {
    "java": "class Canvas { void dot(int left, int top) { dot(left, top); } }",
    "js": "function dot(left, top = left) { stroke(left, top); }",
    "ts": "function dot(left: number, top?: number) { stroke(left, top); }",
    "tsx": "function dot(left: number, top: number) { return <i>{left}</i>; }",
    "arkts": "function dot(left: number, top: number): void { stroke(left, top); }",
    "python": "def dot(left, top: int = 0):\n    stroke(left, top)",
    "go": "package canvas\nfunc dot(left, top int) { stroke(left, top) }",
    "c": "void dot(int left, int *top) { stroke(left, *top); }",
    "cpp": "void dot(int left, int &top) { stroke(left, top); }",
    "rust": "fn dot(left: i32, top: i32) { stroke(left, top); }",
}


@unittest.skipUnless(os.environ.get("SG"), "set SG to the ast-grep executable")
class DrawingTest(unittest.TestCase):
    def test_batch(self):
        for language, drawing in DRAWINGS.items():
            with self.subTest(language=language):
                prefix = "# 圆" if language == "python" else "// 圆"
                batch = {"--../../empty": ""}
                for n in range(15):
                    batch[f"../{n}/drawing"] = prefix + " " * n + "\r\n" + drawing
                with patch("subprocess.run", wraps=subprocess.run) as run:
                    spans = locate(os.environ["SG"], language, batch)
                    run.assert_called_once()
                self.assertEqual(batch.keys(), spans.keys())
                self.assertEqual([], spans["--../../empty"])
                for key, drawing_text in list(batch.items())[1:]:
                    raw = drawing_text.encode()
                    expected = [{"start": raw.index(w), "end": raw.index(w) + len(w)}
                                for w in (b"left", b"top")]
                    self.assertEqual(expected, spans[key])
