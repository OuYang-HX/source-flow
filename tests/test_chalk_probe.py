import unittest
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

from evaluation.quality import chalk_probe as probe


def example():
    name = "board"
    source = "class C { void draw() { assert P.N == 3; } }"
    p = "public class P { public static final int N=3; }"
    provider = dict(file="P.java", source=p, start=p.index("P"), end=p.index("P") + 1)
    goal = [source.index("assert"), source.index(";") + 1]
    test = dict(id=name, language="java", file="C.java", source=source, start=goal[0], end=goal[1],
                group="regular", family="paper", providers=[provider],
                truth=dict(enabled=[["passed", 1, False]], disabled=[["skipped", 1, False]]))
    anchors = {name: dict(file="Unit0.java", sha256=sha256(source.encode()).hexdigest(),
                          declarations=[[source.index("void"), source.index("}") + 1]], assertions=[goal])}
    return [test], anchors


class ChalkProbeTests(unittest.TestCase):
    def test_old_and_new(self):
        cases, anchors = example()
        packet = probe._capture(cases, anchors)
        self.assertEqual(probe.legacy(packet), probe._capture(cases, anchors, baseline=True))
        report = probe._score(cases, packet, (1, 1))
        self.assertEqual(report["providerEvidence"], {"before": 0, "after": 1})
        self.assertEqual(report["overall"]["arms"]["before"]["cases"]["unresolved"], 1)
        self.assertEqual(report["overall"]["arms"]["after"]["cases"]["exact"], 1)
        with patch.object(probe, "boards", return_value=cases):
            jobs, expected, groups = probe.workload(packet)
            self.assertEqual(groups["gained"], ["board"])
            self.assertEqual(jobs[0]["providers"], cases[0]["providers"])
            self.assertEqual(expected["after"]["board"], packet["after"]["board"][0])

    def test_lost_and_corrupt_evidence(self):
        cases, anchors = example()
        packet = probe._capture(cases, anchors)
        for what in ("file", "span", "repeat", "role", "source"):
            bad = deepcopy(packet)
            fact = bad["after"]["board"][0]["answer"]["facts"][probe.FINITE]
            entry = next(e for e in fact["evidence"] if e["file"] == "P.java")
            if what == "file":
                entry["file"] = "Missing.java"
            if what == "span":
                entry["byteOffset"]["start"] += 1
            if what == "role":
                entry["role"] = "static helper"
            if what == "repeat":
                fact["evidence"].append(deepcopy(entry))
            if what == "source":
                bad["anchors"]["board"]["sha256"] = "0" * 64
            with self.subTest(what=what), self.assertRaises(ValueError):
                probe._score(cases, bad, (1, 1))
        anchors["board"]["assertions"] = []
        report = probe._score(cases, probe._capture(cases, anchors), (1, 1))
        self.assertEqual(report["overall"]["arms"]["after"]["cases"]["unlocated"], 1)

    def test_snapshot_must_be_unique(self):
        cases, anchors = example()
        cases[0]["providers"][0]["file"] = "C.java"
        with self.assertRaises(ValueError):
            probe._capture(cases, anchors)
