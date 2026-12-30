"""Check metadata and handwritten answers without executing the exercises."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unittest

from evaluation.quality.ivory_cases import cases

REG = Path(__file__).resolve().parents[1] / "evaluation/quality/results/ivory_cases/registration.json"


def digest(items):
    return sha256((json.dumps(items, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=False) + "\n").encode()).hexdigest()


def registration():
    records = cases()
    return dict(cases_sha256=digest(records),
                inputs_sha256=digest([{k: v for k, v in item.items()
                                       if k not in ("rows", "expected")} for item in records]),
                labels_sha256=digest([{k: item[k] for k in ("id", "rows", "expected")}
                                      for item in records]))


class IvoryTests(unittest.TestCase):
    def test_registration(self):
        self.assertEqual(json.loads(REG.read_text(encoding="utf8")), registration())

    def test_distribution(self):
        records = cases()
        for field in ("file", "id"):
            self.assertEqual(len({item[field] for item in records}), 60)
        families = Counter((i["family"], i["split"]) for i in records)
        self.assertEqual(len(families), 30)
        self.assertEqual(set(families.values()), {2})
        for language in ("java", "python"):
            subset = [i for i in records if i["language"] == language]
            self.assertEqual(len({i["family"] for i in subset}), 30)
            for split, n in (("calibration", 5), ("heldout", 3)):
                self.assertEqual(Counter(i["expected"] for i in subset if i["split"] == split),
                                 dict(all=n, some=n, none=n, unknown=3))

    def test_answers_and_spans(self):
        for item in cases():
            source = item["source"].encode()
            self.assertNotIn(b"\r", source)
            java = item["language"] == "java"
            for field, name in (("entry", "draw"), ("component", "dot")):
                lo, hi = item[field]
                fragment = source[lo:hi].decode()
                self.assertTrue(fragment.startswith(("static void " if java else "def ") + name + "("))
                self.assertEqual(source[hi:hi+1], b"\n")
                self.assertEqual(fragment, fragment.strip())
                if java:
                    self.assertTrue(fragment.endswith("}"))
                else:
                    self.assertFalse(source[hi+1:].startswith(b" "))
            family = item["family"]
            if family in "glow curl dash halo swirl stroke".split():
                self.assertEqual((item["group"], item["expected"], item["rows"]),
                                 ("protection", "unknown", None))
                continue
            self.assertEqual(item["group"], "regular")
            positive = []
            for i in range(1 << item["inputs"]):
                a, b, c, d = [bool(i & (1 << j)) for j in range(4)]
                if (family in "point frame tile ray line prism bridge ring".split() or
                    {"grid": a and b, "arch": not a, "wave": c and not a,
                     "mesh": a != b, "fan": a or b, "spire": i.bit_count() >= 3,
                     "kite": i.bit_count() % 2, "loom": a != c and b != d}.get(family)):
                    positive.append(i)
            self.assertEqual(item["rows"], positive, family)
