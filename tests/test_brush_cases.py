import json
from pathlib import Path
import unittest
from evaluation.quality import brush_cases as cases


class TestBrush(unittest.TestCase):
    def test_registration(self):
        path = Path(cases.__file__).parent / "results/brush_cases/registration.json"
        self.assertEqual(json.loads(path.read_text()), cases.registration())
        self.assertEqual(cases.frozen(), cases.frozen())

    def test_contract(self):
        rows = cases.frozen()
        self.assertEqual(len(set(r["id"] for r in rows)), len(rows))
        self.assertEqual(sum(r["group"] == "regular" for r in rows), 160)
        self.assertEqual(sum(r["group"] == "protection" for r in rows), 4)
        outcomes = set()
        later = False
        for r in rows:
            raw = r["source"].encode()
            token = raw[r["start"]:r["end"]].decode()
            self.assertRegex(token, r"^assert [^;\n]+;$")
            self.assertEqual(r["source"].count(token), 1)
            if r["group"] == "protection":
                self.assertIsNone(r["truth"])
                continue
            n = r["source"].split("void paint(")[1].split(")")[0].count("boolean")
            self.assertLessEqual(n, 3)
            yes, no = (r["truth"][k] for k in ("enabled", "disabled"))
            self.assertEqual((len(yes), len(no)), (2**n, 2**n))
            for (a, v, f), (b, w, g) in zip(yes, no):
                outcomes.update([a, b])
                self.assertIs(g, False)
                self.assertIs(type(f), bool)
                self.assertTrue(0 <= v <= w <= 10)
                self.assertIn(b, {"skipped"} if w else {"returned", "bypassed"})
                self.assertIn(a, {"passed", "stopped"} if v else
                              {"returned", "bypassed", "earlierStop"})
                self.assertEqual(a == "stopped", f and v == 1)
                if f:
                    self.assertGreater(v, 0)
                    later |= v > 1
                if a in ("returned", "bypassed"):
                    self.assertEqual(a, b)
                if "assert " not in raw[:r["start"]].decode() and not f:
                    self.assertEqual(v, w)
        self.assertTrue(later)
        self.assertEqual(outcomes, {"passed", "stopped", "skipped", "returned",
                                    "bypassed", "earlierStop"})


if __name__ == "__main__":
    unittest.main()
