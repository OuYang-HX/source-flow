"""Read the restricted statement grammar as text, without running any snippet."""

import re
import unittest
from collections import Counter

from evaluation.quality.context_cases import cases


def _reachable(graph, root):
    seen = set()
    pending = [root]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(graph[node])
    return seen


class ContextCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        self.assertEqual(len(rows), 240)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 240)
        families = set()
        for model in ("entry", "shared-target"):
            for split in ("calibration", "heldout"):
                part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
                names = {r["family"] for r in part}
                self.assertEqual(len(names), 6)
                self.assertTrue(families.isdisjoint(names))
                families.update(names)
                for lang in "java javascript typescript tsx arkts python go c cpp rust".split():
                    group = [r for r in part if r["language"] == lang]
                    self.assertEqual({r["family"] for r in group}, names)
                    self.assertEqual(Counter((r["group"], r["expected"]) for r in group), {
                        ("regular", "present"): 2, ("regular", "absent"): 2,
                        ("protection", "unknown"): 2,
                    })

    def test_graph_and_selection(self):
        header = re.compile(rb"\s*(?:static void|void|func|fn|function|def) (\w+)\(")
        call = re.compile(rb"\s+((\w+)\(v\));?")
        for row in cases():
            with self.subTest(case=row["id"]):
                graph = {}
                sites = {}
                offset = 0
                for line in row["source"].encode().splitlines(keepends=True):
                    if match := header.match(line):
                        owner = match[1]
                        self.assertNotIn(owner, graph)
                        graph[owner] = set()
                    elif match := call.fullmatch(line.rstrip()):
                        graph[owner].add(match[2])
                        span = tuple(offset + i for i in match.span(1))
                        sites[span] = (owner, match[2])
                    offset += len(line)
                selected = row["start"], row["end"]
                owner, target = sites[selected]
                self.assertEqual(target, b"shade")
                self.assertIn(b"peer", graph)
                prior = set()
                for fn, calls in graph.items():
                    self.assertLessEqual(calls & graph.keys(), prior)
                    prior.add(fn)
                missing = set.union(*graph.values()) - graph.keys()
                self.assertIn((b"tick" in graph, missing), (
                    (True, set()), (True, {target}), (False, set()),
                ))
                if missing or b"tick" not in graph:
                    expected = "unknown"
                else:
                    found = owner in _reachable(graph, b"tick")
                    if row["model"] == "shared-target":
                        found &= target in _reachable(graph, b"peer")
                    expected = "present" if found else "absent"
                self.assertEqual(row["expected"], expected)
                if row["family"] == "paired-arcs":
                    self.assertEqual(selected, max(s for s in sites if sites[s][0] == b"arc"))
                if row["family"] == "merged-layers":
                    self.assertEqual(selected, min(s for s in sites if sites[s][0] == b"layer"))
