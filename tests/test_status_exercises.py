"""Protocol checks without parsing or running classroom code."""
from __future__ import annotations

from collections import Counter
import unittest

from evaluation.quality import status_exercises as panel
from evaluation.quality.status_judge import compare


class StatusExercises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q, cls.y = panel.freeze()

    def pairs(self):
        return zip(self.q, self.y, strict=True)

    def case(self, number, tag):
        return next((q, y) for q, y in self.pairs() if y["cwe"] == number and y["family"] == tag)

    def test_frozen_inventory(self):
        info = panel.manifest()
        self.assertEqual(panel.digest(info), "147649a06daaccd1c8611bc10958ed333b40aedb02a0662aa7e0b38fbae714d1")
        self.assertEqual((info["files"], info["anchors"], info["count"]), (300, 5120, 360))
        self.assertEqual(Counter(y["changed"] for y in self.y), {True: 120, False: 120, None: 120})
        self.assertEqual((info["fullDomainRows"], info["comparedRows"], info["divergentRows"]), (2640, 1920, 320))
        for q, y in self.pairs():
            self.assertEqual(q["id"], y["id"])
            self.assertFalse({"wrong", "changed", "paths"} & q.keys())
            raw = q["source"].encode()
            for key, start, end in q["anchors"]:
                self.assertIn(key, panel.SELECTORS)
                self.assertTrue(raw[start:end].decode().strip())
            self.assertEqual(len(q["anchors"]), len(set(map(tuple, q["anchors"]))))

    def test_hand_labels_and_full_walk(self):
        for q, y in self.pairs():
            self.assertEqual(compare(q["policy"], y["paths"]), y["wrong"], (y["cwe"], y["family"]))
            self.assertIsNone(compare(q["policy"], y["paths"][:-1]))
            if not y["stress"]:
                self.assertEqual([r["row"] for r in y["paths"]], list(range(8)))

    def test_transitions_identify_only_arguments(self):
        for q, y in self.pairs():
            by_leaf = dict(zip(y["order"], q["contract"]["events"], strict=True))
            for i in range(3, len(by_leaf)):
                self.assertEqual(by_leaf[i]["next"], list(range(8)))
            for path in y["paths"]:
                state = q["contract"]["initial"]
                for index in path["trail"]:
                    node = y["blocks"][index]
                    if "leaf" in node:
                        state = by_leaf[node["leaf"]]["next"][state]
                self.assertEqual(state, path["row"])

    def test_missing_report_differs_from_inaccurate_detail(self):
        q, y = self.case(392, "swapped-details")
        self.assertEqual(compare(q["policy"], y["paths"]), [])
        q, y = self.case(392, "shortcut")
        self.assertEqual(compare(q["policy"], y["paths"]), [3, 5, 7])
        q, y = self.case(392, "ambiguous-codes")
        self.assertIsNone(compare(q["policy"], y["paths"]))

    def test_gate_and_continuation_use_positions(self):
        for number, tag, wrong in ((754, "one-missed", [5]), (705, "detour", [4, 5, 6, 7])):
            q, y = self.case(number, tag)
            self.assertEqual(len({p["result"] for p in y["paths"]}), 1)
            self.assertEqual(compare(q["policy"], y["paths"]), wrong)
        q, y = self.case(705, "no-completion")
        self.assertIsNone(compare(q["policy"], y["paths"]))

    def test_unanswered_requests_never_qualify(self):
        answers = {}
        for q in self.q:
            fact = dict(complete=False, reasons=["unavailable"], status="unknown", before=[], after=[],
                        states=[], witnesses=[], target=None)
            row = dict(file=q["file"], **q["function"], facts={"guarded_events": fact})
            answers[q["id"]] = dict(exit=row)
            if q["file"].endswith(".js"):
                answers[q["id"]]["plain"] = row
        hits = {file: [] for file in panel.population(self.q)}
        cells, data = panel.tally(answers, hits)
        self.assertFalse(cells)
        self.assertEqual(data["grades"], {"missing-position": 240, "guard-unresolved": 120})
