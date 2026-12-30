from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unittest

from evaluation.quality.sketch_cases import cases


class SketchCasesTest(unittest.TestCase):
    def test_registration(self):
        rows = cases()
        path = Path(__file__).resolve().parents[1] / (
            "evaluation/quality/results/sketch_cases/registration.json")
        registration = json.loads(path.read_text(encoding="utf-8"))
        inputs = [dict(row) for row in rows]
        labels = [{"id": row["id"], "kind": row.pop("kind")} for row in inputs]
        for key, data in (("cases", rows), ("inputs", inputs), ("labels", labels)):
            raw = json.dumps(data, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")
            self.assertEqual(registration[key + "_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(registration["case_count"], len(rows))
        self.assertEqual(registration["family_count"], 60)
        for key in ("split", "family"):
            self.assertEqual(registration[key + "_counts"], Counter(r[key] for r in rows))
        self.assertEqual(registration["split_family_counts"], {"calibration": 40, "heldout": 20})

    def test_groups(self):
        rows = cases()
        self.assertEqual(len(rows), 240)
        self.assertEqual(len({r["id"] for r in rows}), 240)
        languages = "java python javascript typescript tsx arkts c cpp go rust".split()
        self.assertEqual(Counter(r["language"] for r in rows), dict.fromkeys(languages, 24))
        groups = defaultdict(list)
        for row in rows:
            self.assertEqual(set(row), set("id language file before after kind split family".split()))
            groups[row["family"]].append(row)
        self.assertEqual(len(groups), 60)
        for lang in languages:
            splits = [group[0]["split"] for group in groups.values() if group[0]["language"] == lang]
            self.assertEqual(splits, ["calibration"] * 4 + ["heldout"] * 2)
        for group in groups.values():
            for field in ("language", "file", "before", "split"):
                self.assertEqual(len({r[field] for r in group}), 1)
            self.assertCountEqual([r["kind"] for r in group], ["same", "move", "redirect", "opaque"])
            versions = {r["kind"]: r["after"] for r in group}
            before = group[0]["before"]
            self.assertEqual(versions["same"], before)
            self.assertEqual(versions["move"], "\n" + before)
            for source in versions.values():
                self.assertEqual(source.count("picked"), 2)
                self.assertIn(source[source.rindex("picked"):].strip(" ;\n}"), ("picked",))
                call = re.search(r"picked.*?= \w+\((\d+), (\d+)\)", source)
                self.assertIsNotNone(call)
                self.assertNotEqual(*call.groups())
            for kind in ("redirect", "opaque"):
                old, new = before.splitlines(), versions[kind].splitlines()
                self.assertEqual(len(old), len(new))
                differences = [(x, y) for x, y in zip(old, new) if x != y]
                self.assertEqual(len(differences), 1)
                original, edited = differences[0]
                self.assertLess(before.index(original), before.index("draw("))
                pattern = r"^\s*(?:return )?([a-z]+);?$"
                first = re.fullmatch(pattern, original).group(1)
                if kind == "redirect":
                    self.assertNotEqual(first, re.fullmatch(pattern, edited).group(1))
                else:
                    self.assertRegex(edited, r"^\s*(?:return )?[a-z]+ [*+-] [a-z]+;?$")
