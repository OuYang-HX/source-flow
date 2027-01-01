"""Check the hand inventory and UTF-8 selection without loading an analyzer."""

import re
import unittest

from evaluation.quality.signature_cards import cards


_INVENTORY = {
    "calibration": {
        "stamp": "press width", "paint": "tint stroke", "wash": "stroke tint",
        "tiles": "width press", "outline": "stroke tint", "fresh": "tint press",
        "ink": "depth fill", "curve": "bend radius", "garden": "tint stroke",
        "notes": "tint stroke", "tray": "press tint stroke", "ruler": "tick tick",
    },
    "held": {
        "paper": "size trace", "charcoal": "trace size", "silk": "mark mark size",
        "border": "edge trace mark", "frame": "size size", "palette": "mix mix",
        "poster": "add add", "mural": "dot dot dot", "canvas": "mark", "dots": "scatter",
        "chalk": "tint press", "forest": "stroke", "cloth": "fold", "print": "press",
        "pigment": "sample", "pattern": "weave",
    },
}


class SignatureCardsTest(unittest.TestCase):
    def test_inventory(self):
        rows = list(cards())
        self.assertEqual(len(rows), 28)
        self.assertEqual(len({r["key"] for r in rows}), 28)
        self.assertEqual(len({tuple(sorted(r["files"].items())) for r in rows}), 28)
        for split, inventory in _INVENTORY.items():
            self.assertEqual({r["key"] for r in rows if r["split"] == split}, set(inventory))

    def test_methods(self):
        for row in cards():
            with self.subTest(key=row["key"]):
                self.assertEqual(set(row), {"key", "files", "file", "start", "end", "split", "expected"})
                for path, text in row["files"].items():
                    package, name = path.removesuffix(".java").split("/")
                    self.assertTrue(text.startswith(f"package {package};"))
                    self.assertRegex(text, rf"public (class|interface) {name}\b")
                source = row["files"][row["file"]].encode()
                start, end = row["start"], row["end"]
                self.assertEqual(start, source.index(b"public void draw("))
                self.assertGreater(start, len(source[:start].decode()))
                self.assertEqual(source[end:], b"\n}\n")
                method = source[start:end].decode()
                self.assertTrue(method.endswith("\n    }"))
                names = []
                for line in method.splitlines()[1:-1]:
                    line = line.strip()
                    if line.startswith(("//", "/*")) or " = " in line:
                        continue
                    match = re.fullmatch(r"(?:(?:new \w+\(\)|\w+)\.)?(\w+)\([^()]*\);", line)
                    self.assertIsNotNone(match, line)
                    names.append(match[1])
                self.assertEqual(names, _INVENTORY[row["split"]][row["key"]].split())
                self.assertEqual(len(row["expected"]), len(names))
                self.assertLessEqual(set(row["expected"]), {"value", "void", "unknown"})

    def test_boundaries(self):
        labels = {r["key"]: r["expected"] for r in cards()}
        self.assertEqual(labels["silk"], ["void", "value", "value"])
        self.assertEqual(labels["palette"], ["value", "value"])
        self.assertEqual(labels["poster"], ["void", "void"])
        self.assertEqual(labels["mural"], ["unknown", "unknown", "value"])
        self.assertEqual(labels["chalk"], ["unknown", "void"])
        for key in ("canvas", "dots", "forest", "cloth", "print", "pigment", "pattern"):
            self.assertEqual(labels[key], ["unknown"])
