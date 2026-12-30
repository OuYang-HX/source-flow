"""Independent text checks, with no subject imports or compilation."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unittest

from evaluation.quality import chapter_cases as cases


def span(file, data, start, end):
    return [file, len(data[:start].encode()), len(data[:end].encode())]


class ChapterTest(unittest.TestCase):
    def test_links(self):
        for row in cases.frozen():
            with self.subTest(case=row["id"]):
                self.check_links(row)

    def check_links(self, row):
        java = row["language"] == "java"
        sources = row["sources"]
        self.assertIn(len(sources), range(1, 4))
        defs, imports = {}, {}
        header = (r"public static int (\w+)\(int x\) \{\n        return [^;]+;\n    \}"
                  if java else r"def (\w+)\(x\):\n    return [^\n]+")
        for file, data in sources.items():
            self.assertTrue(file.endswith(".java" if java else ".py"))
            if java:
                self.assertIn("public class " + file[:-5] + " {", data)
            for match in re.finditer(header, data):
                key = (file, match[1])
                self.assertNotIn(key, defs)
                defs[key] = span(file, data, *match.span())
            for mod, name, alias in re.findall(r"from (\w+) import (\w+)(?: as (\w+))?", data):
                imports[alias or name] = (mod + ".py", name)
        self.assertEqual(len(row["documented"]), len(set(map(tuple, row["documented"]))))
        for item in row["documented"]:
            self.assertIn(item, defs.values())
        file, start, end = row["caller"]
        self.assertEqual(defs[file, "frame"], row["caller"])
        data = sources[file]
        body = data.encode()[start:end].decode()
        base = len(data.encode()[:start].decode())
        found = []
        for match in re.compile(r"(?:(\w+)\.)?(\w+)\(").finditer(body, body.index("return ")):
            mod, name = match.groups()
            key = (mod + ".java", name) if mod else imports.get(name, (file, name))
            if key not in defs:
                self.assertEqual(key, ("Brush.java" if java else "brush.py", "margin"))
            level = 1
            j = match.end()
            while level:
                level += (body[j] == "(") - (body[j] == ")")
                j += 1
            found.append(dict(span=span(file, data, base + match.start(), base + j),
                              target=defs.get(key)))
        self.assertEqual(found, row["sites"])

    def test_counts(self):
        rows = cases.frozen()
        self.assertEqual(len(set(r["id"] for r in rows)), 72)
        counts = Counter()
        shapes = {}
        for row in rows:
            self.assertRegex(row["id"], r"^[a-z0-9_]+$")
            self.assertEqual(set(row), set("id language group split sources caller documented sites".split()))
            targets = [s["target"] for s in row["sites"]]
            self.assertEqual(targets.count(None), int(row["group"] == "protection"))
            deviation = any(t and t not in row["documented"] for t in targets)
            counts[row["language"], row["split"], row["group"], deviation] += 1
            pattern = tuple(t and targets.index(t) for t in targets)
            nesting = tuple(sum(a["span"][1] < s["span"][1] < a["span"][2]
                                for a in row["sites"]) for s in row["sites"])
            key = row["language"], pattern, nesting
            self.assertEqual(shapes.setdefault(key, row["split"]), row["split"])
        for lang in ("python", "java"):
            for split in ("calibration", "holdout"):
                for flag in (False, True):
                    self.assertEqual(counts[lang, split, "regular", flag], 8)
                self.assertEqual(counts[lang, split, "protection", False], 2)

    def test_registration(self):
        rows = cases.frozen()
        expected = {"count": 72}
        for key, want in (("input_sha256", False), ("labels_sha256", True)):
            values = [r["sites"] if want else {k: v for k, v in r.items() if k != "sites"}
                      for r in rows]
            encoded = json.dumps(values, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            expected[key] = hashlib.sha256(encoded.encode("utf8")).hexdigest()
        self.assertEqual(expected, cases.registration())
        path = Path(cases.__file__).parent / "results/chapter_cases/registration.json"
        content = json.dumps(expected, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        self.assertEqual(path.read_text(), content)
