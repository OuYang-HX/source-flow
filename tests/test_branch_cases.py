import json
import re
import unittest
from pathlib import Path

from evaluation.quality.branch_cases import frozen, registration


class FrozenPages(unittest.TestCase):
    def test_registration(self):
        file = Path(__file__).resolve().parents[1] / "evaluation/quality/results/branch_cases/registration.json"
        data = json.loads(file.read_text(encoding="utf8"))
        self.assertEqual(data, registration())
        self.assertEqual(data["sha256"], "310ea6672def5b1196734940cb65ffa9d4e9e2c368718e3d032bd4295ae34212")
        self.assertEqual((data["total"], data["protected"], data["vectors"]), (136, 8, 728))
        self.assertEqual(len(data["members"]), 136)
        self.assertEqual(sorted(data["groups"].values()), [4] * 2 + [8] * 16)
        self.assertEqual(data["arities"], {"0": 8, "1": 16, "2": 48, "3": 64})
        self.assertEqual(set(data["enabled"]), {"pass", "fail", "return", "prior", "bypass"})
        self.assertEqual(set(data["disabled"]), {"return", "skip", "bypass"})

    def test_sources(self):
        cases = frozen()
        self.assertEqual(len({c["source"].partition("\n")[2] for c in cases}), len(cases))
        self.assertEqual(len({c["file"] for c in cases}), len(cases))
        for c in cases:
            with self.subTest(member=c["id"]):
                self.assertEqual(c["language"], "java")
                source = c["source"]
                self.assertEqual(re.findall(r"class (\w+)", source), [Path(c["file"]).stem])
                params = re.findall(r"static void draw\((.*?)\)", source)
                self.assertEqual(params, [", ".join("boolean " + n for n in
                                                    ["red", "blue", "gold"][:c["arity"]])])
                stack = []
                for token in re.findall(r"[{}()]", source):
                    if token in "({":
                        stack.append(token)
                    else:
                        self.assertEqual(stack.pop(), {"}": "{", ")": "("}[token])
                self.assertFalse(stack)
                spans = [m.span() for m in re.finditer(rb"\bassert [^;{}\n]+;", source.encode())]
                self.assertIn((c["start"], c["end"]), spans)
                self.assertEqual(source.encode()[c["end"]:c["end"] + 1], b"\n")

    def test_vectors(self):
        for c in frozen():
            with self.subTest(member=c["id"]):
                rows = c["outcomes"]
                if c["group"].startswith("guard_"):
                    self.assertIsNone(rows)
                    continue
                self.assertEqual([r["bits"] for r in rows], list(range(1 << c["arity"])))
                for r in rows:
                    if r["enabled"] != "prior":
                        self.assertEqual(r["disabled"], "skip" if r["enabled"] in
                                         {"pass", "fail"} else r["enabled"])


if __name__ == "__main__":
    unittest.main()
