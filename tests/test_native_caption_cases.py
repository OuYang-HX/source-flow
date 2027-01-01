"""Check frozen native captions independently of the origin query."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.native_caption_cases import cases


class NativeCaptionCases(TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 72)
        for key in ("source", "id"):
            self.assertEqual(len({row[key] for row in rows}), 72)
        for ext in ("c", "cpp", "rs"):
            for split in ("calibration", "holdout"):
                with self.subTest(ext=ext, split=split):
                    labels = Counter((row["comparison"], row["agreement"]) for row in rows
                                     if row["split"] == split and row["file"].endswith("." + ext))
                    self.assertEqual(labels, {
                        ("literal-only", "uniform"): 4,
                        ("literal-only", "divergent"): 1,
                        ("parameter-component", "input"): 2,
                        ("mixed", "input"): 1,
                        (None, None): 4,
                    })

    def test_terminal_call(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                source, target = row["source"], row["target"]
                rust = row["file"].endswith(".rs")
                signature = "fn draw(s: &str)" if rust else "void draw(const char *s)"
                self.assertIn(signature, source)
                self.assertEqual(source.count(f"draw({target});\n}}"), 1)
                code, arg = source.encode(), target.encode()
                start = code.rindex(arg)
                self.assertEqual(code[start-5:start+len(arg)+1], b"draw(" + arg + b")")
                if row["comparison"] is not None:
                    self.assertNotRegex(source, r"\bif\b|\bmut\b|\[|\(\*")
