"""Inspect only the generated text, without running drawing snippets."""

import re
import unittest
from collections import Counter

from evaluation.quality.reentry_cases import cases


class ReentryCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 96)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 96)
        self.assertEqual({r["model"] for r in rows}, {"reentry"})
        families = {}
        for split in ("calibration", "heldout"):
            part = [r for r in rows if r["split"] == split]
            families[split] = {r["family"] for r in part}
            self.assertEqual(len(families[split]), 6)
            for lang in "java javascript typescript tsx arkts python go rust".split():
                subset = [r for r in part if r["language"] == lang]
                self.assertEqual({r["family"] for r in subset}, families[split])
                self.assertEqual(Counter((r["group"], r["expected"]) for r in subset), {
                    ("regular", "present"): 2, ("regular", "absent"): 2,
                    ("protection", "unknown"): 2,
                })
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))

    def test_selected_edges(self):
        header = re.compile(rb" *(?:static void|function|def|func|fn) ([a-z]+)\("
                            rb"(?:int v|v int|v: i32|v: number|v)\)(?:: void)?(?: \{|:)$")
        call = re.compile(rb" +(([a-z]+)\(v - 1\));?$")
        for row in cases():
            with self.subTest(case=row["id"]):
                edges = {}
                selected = []
                offset = 0
                for line in row["source"].encode().splitlines(keepends=True):
                    if match := header.fullmatch(line.rstrip()):
                        owner = match[1]
                        self.assertNotIn(owner, edges)
                        edges[owner] = set()
                    if match := call.fullmatch(line.rstrip()):
                        self.assertNotEqual(owner, match[2])
                        edges[owner].add(match[2])
                        span = tuple(offset + pos for pos in match.span(1))
                        if span == (row["start"], row["end"]):
                            selected.append((owner, match[2]))
                    offset += len(line)
                self.assertEqual(len(selected), 1)
                caller, target = selected[0]
                missing = {b"tick"}.union(*edges.values()).difference(edges)
                if missing:
                    self.assertEqual(len(missing), 1)
                    self.assertTrue(missing <= {b"tick", target})
                    self.assertEqual(row["expected"], "unknown")
                    continue

                # Explore the graph with one bit recording whether target is on the path.
                pending = [(b"tick", False)]
                seen = set()
                while pending:
                    node, active = pending.pop()
                    active = active or node == target
                    if (node, active) in seen:
                        continue
                    seen.add((node, active))
                    pending.extend((child, active) for child in edges[node])
                expected = "present" if (caller, True) in seen else "absent"
                self.assertEqual(row["expected"], expected)
