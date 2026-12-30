import sys
from pathlib import Path
import unittest
from collections import Counter
from itertools import product

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation" / "quality"))
import dispatch_groups as dg
sys.path.pop(0)


class DispatchTests(unittest.TestCase):
    def test_oracle(self):
        panel = dg.cases()
        self.assertEqual(Counter(q["policy"] for q in panel), dict(finite=76, open=4, incomplete=4, limit=4))
        self.assertEqual(len({q["selection"]["file"] for q in panel}), 88)
        for q in panel:
            def read(point):
                self.assertTrue(dg.valid(q, point))
                off = point["byteOffset"]
                return q["files"][point["file"]].encode()[off["start"]:off["end"]].decode()
            self.assertIn(read(q["selection"]), ("p.width(x)", "p.color(x)"))
            self.assertEqual(read(q["receiver"]), "p")
            self.assertEqual(bool(q["witnesses"]), q["policy"] == "finite")
            for w in q["witnesses"]:
                delta = dict(Brush=3, Red=1, Green=12, Blue=1 if q["style"] == "equal" else 6)[w["owner"]]
                self.assertEqual(w["value"], w["argument"] + delta)
                self.assertEqual(read(w["result"]), f"n + {delta}")
                self.assertIn("return " + read(w["result"]) + ";", read(w["callee"]))
                start = w["callee"]["byteOffset"]["start"]
                self.assertEqual(q["files"]["Brush.java"].encode()[:start].decode().split("class ")[-1].split()[0],
                                 w["owner"])
        for a, b in product((False, True), repeat=2):
            choice = "B" if a else "R"
            targets = [
                (choice, 7 if a else 2), (choice, 2 if a else 7), (choice, 7 if b else 2),
                (choice, 7 if a else 4), (choice, 7 if a else 2), ("R" if b else choice, 4 if a else 2),
                ("G" if b and not a else "R", 4 if b else 2),
                ("B" if b else "G" if a else "R", 4 if a else 7 if b else 2),
                None if a else ("R", 4 if b else 2), ("B", 7 if b else 2) if a else None,
                ("R" if not a else "B" if b else "G", 7 if b else 2),
                (choice, 4 if a else 2), (choice, 4 if b else 2),
                ("G" if a else "R", 2 if b else 7), (choice, 4 if b else 2) if a == b else None,
                (choice, 2 if not b else 4 if a else 7), (choice, 4),
                ("G" if b else choice, 2 if a else 7)]
            for i, q in enumerate(panel[:72]):
                t = targets[i % 18]
                expected = [] if not t else [("R" if i < 18 else t[0], t[1])]
                actual = [(w["receiver"][0], w["argument"]) for w in q["witnesses"]
                          if (a, b) == (w["a"], w["b"])]
                self.assertEqual(actual, expected)

    def test_scores(self):
        panel = dg.cases()
        q = panel[54]
        f = dict(complete=True, interval=dict(lower=3, upper=13))
        self.assertEqual(dg.classify(q, f), "wider")
        f["values"] = [3, 12]
        self.assertEqual(dg.classify(q, f), "excluded")
        f["values"] = [3, 13]
        self.assertEqual(dg.classify(q, f), "exact")
        self.assertEqual([dg.classify(x, f) for x in panel[-3:]], ["overclaim", "overclaim", "assertion_ungraded"])
        self.assertEqual(dg.classify(q, dict(complete=False)), "unknown")
        self.assertEqual(dg.classify(q, {}), "missing")
        q = panel[36 + 16]
        rows = [dict(q["selection"], role="call"), dict(q["receiver"], role="receiver")]
        for w in q["witnesses"]:
            rows.extend([dict(w["callee"], role="callee"), dict(w["result"], role="return")])
        f = dict(complete=True, values=[5], evidence=rows, storageType="int", reasons=[])
        r = dict(q["selection"], facts=dict(test=f))
        self.assertTrue(dg.grade(q, r, "test")["joint"])
        del rows[-4:]
        self.assertEqual(dg.grade(q, r, "test")["missing_callee"], 1)
        rows[3]["line"] += 1
        self.assertFalse(dg.grade(q, r, "test")["validCoordinates"])
        calls = [dict(id=q["id"], repeat=repeat, answer=dict(r, different=repeat)) for repeat in (False, True)]
        report = dg.summarize([q], dict(fact="test", forward=calls, reverse=calls))
        self.assertEqual(report["totals"]["finite"]["unstable"], 1)


if __name__ == "__main__":
    unittest.main()
