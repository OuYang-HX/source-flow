import re
import sys
import unittest
from pathlib import Path
from itertools import product
from random import Random

BASE = Path(__file__).resolve().parents[1] / "evaluation/quality"
sys.path.insert(0, str(BASE))
import pastel_cases as p


class PastelTests(unittest.TestCase):
    def test_stability(self):
        cases = p.frozen()
        self.assertEqual(cases, p.frozen())
        self.assertEqual(len({c["id"] for c in cases}), 280)
        self.assertEqual((BASE / "results/pastel_cases/registration.json").read_bytes(),
                         p.encode(p.registration()))

    def test_positions(self):
        for c in p.frozen():
            data = c["source"].encode()
            body = data[c["start"]:c["end"]]
            self.assertEqual(body.strip(), body)
            self.assertIn(b"draw(", body.splitlines()[0])
            self.assertEqual(data[c["end"]:].strip(), b"}" if c["language"] == "java" else b"")
            meta = c["contract"]
            self.assertEqual("booleanInputs" in meta, c["language"] == "javascript")
            tickets = [data[t["start"]:t["end"]] for t in meta["tickets"]]
            self.assertEqual(len(tickets), 2)
            self.assertEqual(len(set(tickets)), 2)
            for var, number in zip((b"a", b"b"), tickets):
                self.assertGreater(int(number), 0)
                self.assertRegex(body, var + rb"(?: int|: i32|: number)? = " + number + rb"\b")
            calls = list(re.finditer(rb"(stroke|finish)\([abxy]\)", body))
            self.assertEqual(len(calls), len(meta["events"]))
            for call, event in zip(calls, meta["events"]):
                self.assertEqual(event, dict(start=c["start"] + call.start(),
                    end=c["start"] + call.end(), next=[2 if call[1] == b"stroke" else 1]*3))

    def test_plan(self):
        for lang in p.LANGS:
            classes = set()
            for n in range(28):
                c = p.exercise(lang, n)
                if n >= 24:
                    self.assertIsNone(c["rows"])
                    self.assertEqual(c["group"], "protection")
                    continue
                self.assertEqual(c["group"], "regular")
                rng = Random(f"pastel/{lang}/{n}")
                widths, leaf, maps = p.chain(rng, n)
                steps = p.lesson(rng, n, widths[-1])
                for row, pair in zip(c["rows"], product((False, True), repeat=2), strict=True):
                    flags = dict(zip("fg", pair))
                    values = dict(a="left", b="right")
                    last = dict(left=0, right=0)
                    pending = steps[:]
                    while pending:
                        op, name, *args = pending.pop(0)
                        if op == "if":
                            pending[:0] = args[0] if flags[name] else args[1]
                        elif op in ("stroke", "finish"):
                            last[values[name]] = 2 if op == "stroke" else 1
                        elif op in ("copy", "set"):
                            values[name] = values[args[0]]
                        else:
                            vals = [values[v] for v in args[0]]
                            for mapping in reversed(maps):
                                vals = [vals[j] for j in mapping]
                            values[name] = vals[leaf]
                    self.assertEqual(row, list(last.values()))
                valid = sum(2 not in r for r in c["rows"])
                classes.add(valid if valid in (0, 4) else 1)
            self.assertEqual(classes, {0, 1, 4})


if __name__ == "__main__":
    unittest.main()
