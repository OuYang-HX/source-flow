import json
import re
import unittest
from collections import Counter
from pathlib import Path

from evaluation.quality.picks_cases import frozen, registration


class Picks(unittest.TestCase):
    def test_identity(self):
        rows = frozen()
        self.assertEqual(rows, frozen())
        self.assertEqual(len(rows), 240)
        for field in ("source", "id"):
            self.assertEqual(len({row[field] for row in rows}), 240)
        for lang in ("java", "javascript", "typescript", "tsx", "arkts", "python"):
            subset = [r for r in rows if r["language"] == lang]
            self.assertEqual(Counter(r["truth"] for r in subset),
                             Counter(must=12, may=12, distinct=12) + Counter({None: 4}))
        for row in rows:
            src = row["source"]
            self.assertEqual(src.encode()[row["start"]:row["end"]].decode(), row["left"])
            self.assertEqual(row["start"], src.encode().rindex(b"return ") + 7)
            if row["group"] == "protection":
                self.assertIsNone(row["truth"])
                continue
            self.assertEqual(row["group"], "regular")
            formal = re.search(r"\(([^)]*)\)", src)[1]
            params = [p.split(":")[0].split()[-1] for p in formal.split(",")]
            slot = params.index(re.search(r"return (\w+)", src)[1])
            assigns = re.findall(r"(\w+)(?:: object)? = ([^;\n]+)", src)
            self.assertEqual(len(assigns), 7)
            actual = re.search(r"\(([^)]*)\)", assigns[-1][1])[1].split(", ")
            self.assertEqual(len(actual), len(params))
            matches = 0
            for start in (2, 4):
                roots = {assigns[i][0]: i for i in range(2)}
                for dst, origin in assigns[start:start + 2]:
                    roots[dst] = roots[origin]
                matches += roots[actual[slot]] == roots[row["right"]]
            self.assertEqual(row["truth"], ("distinct", "may", "must")[matches])

    def test_registration(self):
        path = Path(__file__).resolve().parents[1] / "evaluation/quality/results/picks_cases/registration.json"
        self.assertEqual(json.loads(path.read_text()), registration())
