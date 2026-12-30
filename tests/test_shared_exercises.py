"""Offline registration, replay and ambiguity controls on inert drawing plans."""
from __future__ import annotations

from collections import Counter
import unittest

from evaluation.quality import shared_exercises as panel
from evaluation.quality.shared_judge import _events, decide


class SharedExercises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q, cls.y = panel.freeze()

    def case(self, tag):
        return next((q, y) for q, y in zip(self.q, self.y, strict=True) if y["family"] == tag)

    def test_inventory_and_scope(self):
        manifest = panel.manifest()
        self.assertEqual(panel.digest(manifest), "c25a042057611a5007d840aeca33bcd7c2e99e33a0f442d450b82967dc2c9384")
        self.assertEqual(Counter(r["changed"] for r in self.y), {True: 120, False: 120, None: 160})
        self.assertEqual((manifest["files"], manifest["anchors"], manifest["invalid"]), (80, 820, 40))
        self.assertEqual((manifest["comparisonWords"], manifest["differingWords"]), (2350, 820))
        self.assertEqual(set(manifest["cells"]), {"362", "821", "1250"})
        self.assertEqual(manifest["named362"], ["c", "cpp", "java", "python"])

    def test_disjoint_syntax_and_locations(self):
        assigned = {}
        for q, y in zip(self.q, self.y, strict=True):
            self.assertEqual(q["id"], y["id"])
            self.assertFalse({"changed", "deviating", "example"} & q.keys())
            self.assertEqual(assigned.setdefault(q["source"], y["cwe"]), y["cwe"])
            self.assertEqual(len(q["anchors"]), len(set(map(tuple, q["anchors"]))))
            for key, start, end in q["anchors"]:
                self.assertIn(key, panel.SELECTORS)
                fragment = q["source"].encode()[start:end].decode()
                self.assertTrue(fragment.strip())
                if key.startswith("mark-"):
                    self.assertEqual(fragment, "dot()")

    def test_hand_classification_and_word_counts(self):
        for q, y in zip(self.q, self.y, strict=True):
            if y["changed"] is None:
                self.assertIsNone(y["deviating"])
                continue
            self.assertIs(bool(y["deviating"]), y["changed"])
            self.assertGreater(y["maximal"], 0)
            self.assertTrue(all(a["status"] == "finish" for a in y["audits"]))
            if y["changed"]:
                left, right = y["pairs"][0]
                c = q["requests"][0]["contract"]
                response = dict(initial=c["initial"], lanes=c["lanes"],
                                target=c["lanes"][0][left], peer=c["lanes"][1][right])
                endpoint, ready = _events(response, y["example"])
                self.assertFalse(ready)
                self.assertIn(endpoint, y["audits"][0]["endpoints"])

    def test_marginals_cannot_be_spliced(self):
        q, y = self.case("marginal-orders")
        self.assertEqual([a["order"] for a in y["audits"]], ["both", "both"])
        replies = []
        for r, pair in zip(q["requests"], y["pairs"], strict=True):
            c = r["contract"]
            lanes = c["lanes"]
            replies.append(dict(status="finish", order="both", initial=c["initial"], lanes=lanes,
                                target=lanes[0][pair[0]], peer=lanes[1][pair[1]],
                                witnesses=[dict(schedule=[1]*5+[2]*4), dict(schedule=[2]*4+[1]*5)]))
        answer, proof = decide(q["policy"], replies, [])
        self.assertIsNone(answer)
        self.assertIn("pairwise", proof["reason"])

    def test_conflicting_shade_at_final_boundary_only(self):
        q, y = self.case("unequal-addition")
        f = dict(status="finish", witnesses=[dict(schedule=[1, 2, 2, 1])])
        self.assertTrue(decide(q["policy"], [f], y["values"])[0])
        q, y = self.case("permutation")
        self.assertFalse(decide(q["policy"], [f], y["values"])[0])
        q, y = self.case("midway-visible")
        self.assertIsNone(decide(q["policy"], [f], y["values"])[0])
        self.assertIsNone(decide(q["policy"], [], y["values"])[0])

    def test_unobserved_is_not_two_sided(self):
        answers = {}
        for q in self.q:
            absent = dict(file=q["file"], **q["locations"][0]["routine"],
                          facts={"control": dict(complete=False, reasons=["not observed"])})
            answers[q["id"]] = dict(schedules=[{}] * len(q["requests"]), graphs=[absent, absent])
        cells, report = panel.tally(answers, {key: [] for key in panel.population(self.q)})
        self.assertEqual(cells, [])
        self.assertEqual(report["grades"], {"guard-unresolved": 160, "missing-position": 240})
