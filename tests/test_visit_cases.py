import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "quality"
SPEC = importlib.util.spec_from_file_location("visit_cases", ROOT / "visit_cases.py")
cases = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cases)


class VisitTest(unittest.TestCase):
    def test_registration(self):
        path = ROOT / "results" / "visit_cases" / "registration.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf8")), cases.registration())

    def test_structure(self):
        suite = cases.frozen()
        self.assertEqual(len(suite), 124)
        self.assertEqual(len({c["file"] for c in suite}), 124)
        self.assertEqual(len({c["source"].split("\n", 1)[1] for c in suite}), 124)
        for c in suite:
            span = c["source"].encode()[c["start"]:c["end"]].decode()
            self.assertRegex(span, r"^assert [^;]+;$")
            if c["group"] == "control":
                self.assertIsNone(c["outcomes"])
            else:
                self.assertEqual([r["bits"] for r in c["outcomes"]],
                                 list(range(2 ** c["arity"])))

    def test_paths(self):
        kinds = set()
        later = False
        for c in cases.frozen():
            for row in c["outcomes"] or []:
                on, off = row["enabled"], row["disabled"]
                kinds.update((on["first"], off["first"]))
                self.assertFalse(off["failed"])
                self.assertEqual(off["first"] == "skip", off["visits"] > 0)
                self.assertLessEqual(on["visits"], off["visits"])
                self.assertLessEqual(off["visits"], 10)
                self.assertEqual(on["first"] in {"pass", "fail"}, on["visits"] > 0)
                if on["first"] == "fail":
                    self.assertEqual((on["visits"], on["failed"]), (1, True))
                if on["failed"] and on["first"] == "pass":
                    self.assertGreater(on["visits"], 1)
                    later = True
        self.assertTrue(later)
        self.assertEqual(kinds, {"pass", "fail", "prior", "return", "skip", "bypass"})

    def test_state_transitions(self):
        for g in range(6):
            for n in range(20):
                arity, count, _, _, reverse = cases.settings(g, n)
                for bits in range(1 << arity):
                    flags = [(bits if i < arity else n+g) >> i & 1 for i in range(4)]
                    dark, blue, gold, white = flags
                    ink = 0
                    trace = []
                    if g == 4 and white:
                        trace.append(("return", False))
                    else:
                        for k in range(count):
                            left = count-k-1
                            if g == 0:
                                ink += 2 if dark else -1
                                dark = not dark
                            elif g == 1:
                                ink += -2 if blue else 1
                                dark = not dark
                                if dark:
                                    continue
                            elif g == 2:
                                for _ in range(2):
                                    for tile in reversed(range(count)):
                                        ink += 1 if dark else -1
                                        if blue and tile == 1:
                                            break
                                        trace.append(("target", ink))
                                    dark = not dark
                                break
                            elif g == 3:
                                if reverse+k == 0:
                                    ink += 2
                                if reverse+k <= 1:
                                    ink -= 1
                                    if dark:
                                        continue
                                ink += 1
                            elif g == 4:
                                if blue and left == 1:
                                    trace.append(("return", False))
                                    break
                                trace.append(("other", not dark or left != reverse))
                                ink += 1
                                if gold and not left:
                                    continue
                            else:
                                ink += 2 if blue else 1
                                trace.append(("other", not dark or left+1 > reverse+1))
                            trace.append(("target", ink))
                            if g == 5:
                                trace.append(("other", not gold or ink < 3))
                                if white:
                                    trace.append(("return", False))
                                    break
                    self.assertEqual(trace, list(cases.events(g, n, bits)))


if __name__ == "__main__":
    unittest.main()
