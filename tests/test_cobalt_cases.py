"""Check source bytes only. No sample is loaded as code."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unittest

from evaluation.quality.cobalt_cases import frozen, registration


class DrawingCases(unittest.TestCase):
    rows = frozen()

    def test_unique(self):
        self.assertEqual(len(self.rows), 280)
        for field in ("id", "file", "source"):
            self.assertEqual(len({r[field] for r in self.rows}), 280)
        for r in self.rows:
            self.assertEqual(Path(r["file"]).name, r["file"])

    def test_counts(self):
        counts = Counter((r["language"], r["split"], r["group"], r["expected"]) for r in self.rows)
        for lang in "java javascript typescript tsx arkts python go c cpp rust".split():
            for split, size in (("calibration", 8), ("holdout", 4)):
                self.assertEqual(counts[lang, split, "protection", "unknown"], 2)
                for cls in ("literal-only", "parameter-component"):
                    self.assertEqual(counts[lang, split, "regular", cls], size)

    def test_offsets(self):
        for r in self.rows:
            b = r["source"].encode()
            self.assertEqual(b[r["start"]:r["end"]], b"tone")
            self.assertEqual(r["start"], b.rindex(b"return tone") + 7)
            for field in ("origins", "hops"):
                self.assertEqual(r[field], list(map(list, sorted(set(map(tuple, r[field]))))))
            if r["group"] == "protection":
                self.assertFalse(r["origins"] or r["hops"])
                continue
            self.assertTrue(r["origins"])
            self.assertEqual(any(t == "parameter" for _, _, t in r["origins"]),
                             r["expected"] == "parameter-component")
            for a, z, typ in r["origins"]:
                if typ == "parameter":
                    self.assertEqual(b[a:z], b"n")
                    self.assertEqual(a, re.search(rb"paint\((?:int )?(n)\b", b).start(1))
                else:
                    self.assertEqual(typ, "literal")
                    self.assertIn((a, z), [m.span() for m in re.finditer(rb"\b[1-9][0-9]*\b", b)])
                    self.assertGreater(a, b.index(b"\n"))

    def test_call_sites(self):
        for r in self.rows:
            if r["group"] != "regular":
                continue
            b = r["source"].encode()
            definitions = {}
            calls = []
            for line in re.finditer(rb"[^\n]+", b):
                raw = line.group()
                if b"return " in raw or b" = " in raw:
                    for m in re.finditer(rb"\b([a-z]+)\([a-z0-9, ]+\)", raw):
                        calls.append([line.start()+m.start(), line.start()+m.end(), *definitions[m[1]]])
                elif b"(" in raw:
                    name = re.search(rb"([a-z]+)\(", raw)[1]
                    body = re.compile(rb"return ([^;\n]+)").search(b, line.end())
                    definitions[name] = body.span(1)
            self.assertEqual(calls, r["hops"])

    def test_registration(self):
        dest = Path(__file__).resolve().parents[1] / "evaluation/quality/results/cobalt_cases/registration.json"
        reg = json.loads(dest.read_text())
        self.assertEqual(reg, registration())
        self.assertEqual(self.rows, frozen())
        labels = {"expected", "origins", "hops"}
        for key, subset in [("input_sha256", set(self.rows[0])-labels), ("labels_sha256", labels | {"id"})]:
            lines = [json.dumps({k:r[k] for k in subset}, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")) for r in self.rows]
            self.assertEqual(reg[key], hashlib.sha256(("\n".join(lines)+"\n").encode()).hexdigest())
