"""Check only corpus metadata and text boundaries."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import unittest

from evaluation.quality.tempera_cases import cases


def digest(data):
    blob = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((blob + "\n").encode()).hexdigest()


class Registration(unittest.TestCase):
    def test_tempera(self):
        rows = cases()
        self.assertEqual(len(rows), 144)
        self.assertEqual(len({r["id"] for r in rows}), 144)
        self.assertEqual(len({r["file"] for r in rows}), 144)
        ext = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
                   arkts="ets", python="py")
        families = {}
        counts = Counter()
        for r in rows:
            lang, family = r["language"], r["family"]
            self.assertEqual(r["file"], family + "." + ext[lang])
            self.assertRegex(family, r"^[A-Za-z0-9]+$")
            self.assertEqual(r["id"], family + "-" + lang)
            src = r["source"].encode("ascii")
            self.assertNotIn(b"\r", src)
            self.assertTrue(src.endswith(b"\n"))
            self.assertEqual(src[r["start"]:r["end"]], b"label")
            self.assertEqual(src.rindex(b"return ") + 7, r["start"])
            n, out = r["inputs"], r["outputs"]
            self.assertIn(n, range(1, 5))
            if r["group"] == "regular":
                self.assertEqual(len(out), 2 ** n)
                values = set(out) - {None}
                self.assertTrue(values)
                for v in values:
                    self.assertRegex(v, r"^[a-z]+$")
                self.assertEqual(r["expected"], "fixed" if len(values) == 1 else "varies")
            else:
                self.assertEqual(r["group"], "protection")
                self.assertIsNone(out)
                self.assertEqual(r["expected"], "unknown")
            common = (r["split"], r["group"], n, r["expected"], out)
            self.assertEqual(families.setdefault(family, common), common)
            counts[lang, r["split"], r["expected"]] += 1
        self.assertEqual(len(families), 24)
        for lang in ext:
            for split, num in [("calibration", 6), ("heldout", 4)]:
                for expected in ("fixed", "varies", "unknown"):
                    self.assertEqual(counts[lang, split, expected],
                                     2 if expected == "unknown" else num)
        path = Path(__file__).parents[1] / "evaluation/quality/results/tempera_cases/registration.json"
        reg = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(reg["cases_sha256"], digest(rows))
        self.assertEqual(reg["inputs_sha256"], digest([
            {k:v for k,v in r.items() if k not in ("expected", "outputs")} for r in rows]))
        self.assertEqual(reg["labels_sha256"], digest([
            {k:r[k] for k in ("id", "expected", "outputs")} for r in rows]))
