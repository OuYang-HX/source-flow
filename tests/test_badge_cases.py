"""Only the generator is loaded. Lesson sources remain opaque bytes."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "quality"
SPEC = importlib.util.spec_from_file_location("badges", ROOT / "badge_cases.py")
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)


def replay(slot, steps, f, g):
    # Represent readiness as a set of original ticket names.
    names = dict(a="a", b="b")
    active = set()
    for guard, op, expr in steps:
        if guard and guard not in ("f" if f else "F", "g" if g else "G"):
            continue
        if op == "prime":
            active.add(names[expr])
        elif op == "reset":
            active.discard(names[expr])
        elif op == "paint":
            return [1 if key in active else 2 if key == names[expr] else 0 for key in "ab"]
        else:
            names[op] = names[expr[1:][slot] if expr[0] == "@" else expr]
    raise AssertionError("missing paint")


class Badges(unittest.TestCase):
    def test_corpus(self):
        cases = B.frozen()
        self.assertEqual(len(set(c["id"] for c in cases)), 280)
        for language in B.EXT:
            batch = [c for c in cases if c["language"] == language]
            self.assertEqual(len(batch), 28)
            for k in ("source", "start"):
                self.assertEqual(len(set(c[k] for c in batch)), 28)
            classes = []
            for i, case in enumerate(batch):
                data = case["source"].encode()
                contract = case["contract"]
                self.assertEqual("booleanInputs" in contract, language == "javascript")
                def extract(span):
                    return data[span["start"]:span["end"]]
                self.assertEqual([int(extract(t)) for t in contract["tickets"]], [i+1, i+31])
                last = 0
                for e in contract["events"]:
                    self.assertGreater(e["start"], last)
                    last = e["end"]
                    self.assertRegex(extract(e), rb"^(prime|reset|paint)\([abxyzt]\)$")
                    self.assertEqual(e["next"], B.TRANSITIONS[extract(e).split(b"(")[0].decode()])
                self.assertEqual(extract(case), b"paint(z)")
                self.assertEqual(last, case["end"])
                if i >= 24:
                    self.assertIsNone(case["rows"])
                    self.assertEqual(case["group"], "protection")
                    continue
                width, slot, steps = B.plan(i)
                self.assertTrue(any(v.startswith("@") for _, _, v in steps))
                self.assertLess(slot, width)
                expected = [replay(slot, steps, n // 2, n % 2) for n in range(4)]
                self.assertEqual(case["rows"], expected)
                classes.append(sum(2 in r for r in expected))
            for count in (classes.count(0), classes.count(4), sum(0 < n < 4 for n in classes)):
                self.assertGreaterEqual(count, 5)

    def test_registration(self):
        path = ROOT / "results/badge_cases/registration.json"
        self.assertEqual(json.loads(path.read_text()), B.registration())


if __name__ == "__main__":
    unittest.main()
