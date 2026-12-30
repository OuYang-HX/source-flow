"""Pure paper-ledger checks, independent of any analyzed candidate."""
from __future__ import annotations

import unittest
from collections import Counter

from evaluation.quality import ticket_exercises as panel
from evaluation.quality.ticket_judge import _pairs, compare


def _paper_witness(label, path):
    def ticket(i):
        return None if i is None else label["ticketOrder"].index(i)
    w = {}
    for phase in ("before", "after"):
        row = path[phase]
        w[phase] = [row["vector"][i] for i in label["ticketOrder"]]
        w["last" + phase.title()] = [ticket(row["recent"][e]) for e in label["order"]]
        w["bindings" + phase.title()] = list(map(ticket, row["env"]))
    return w


class TicketExercises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q, cls.y = panel.freeze()

    def cases(self):
        return zip(self.q, self.y, strict=True)

    def get(self, code, family):
        return next((q, y) for q, y in self.cases() if y["cwe"] == code and y["family"] == family)

    def test_frozen(self):
        self.assertEqual(panel.digest(panel.manifest()),
                         "6ece1ba1db1019f84d2a37879bc7b5563768be127628d59a0672da9235924b26")
        self.assertEqual(Counter(y["changed"] for y in self.y), {True: 170, False: 130, None: 90})
        for q, y in self.cases():
            self.assertEqual(q["id"], y["id"])
            self.assertNotIn("changed", q)
            raw = q["source"].encode()
            for rule, start, end in q["anchors"]:
                self.assertIn(rule, panel.SELECTORS)
                self.assertTrue(raw[start:end].decode().strip())
            self.assertEqual(len(q["anchors"]), len(set(map(tuple, q["anchors"]))))

    def test_paper_verdict(self):
        for q, y in self.cases():
            answers = [_paper_witness(y, row) for row in y["paths"]]
            self.assertIs(compare(q["policy"], answers), y["changed"], (y["cwe"], y["family"]))

    def test_preserved_and_lost_alias(self):
        for name, live in (("one-copy", True), ("reused", False), ("two-copies", True)):
            _, y = self.get(771, name)
            state = y["paths"][0]["before"]
            self.assertEqual(state["vector"], [1, 0])
            self.assertEqual(0 in state["env"], live)
        _, merged = self.get(771, "merge")
        self.assertEqual(merged["paths"][0]["before"], merged["paths"][1]["before"])
        self.assertNotEqual(merged["paths"][0]["steps"], merged["paths"][1]["steps"])

    def test_distinct_contracts(self):
        _, loan = self.get(771, "forgot")
        _, sheet = self.get(775, "deadline")
        self.assertNotIn(0, loan["paths"][0]["before"]["env"])
        self.assertIn(0, sheet["paths"][0]["before"]["env"])
        self.assertEqual(sheet["paths"][0]["before"]["vector"][0], 2)
        _, branches = self.get(775, "complement")
        self.assertTrue(any(p["missing"] and p["relation"] == "absent" for p in _pairs(branches, "before")))

    def test_both_sides_of_use(self):
        for family, prior, later in (("at-entry", 0, 1), ("at-exit", 1, 0), ("bracketed", 1, 1)):
            _, y = self.get(413, family)
            path = y["paths"][0]
            self.assertEqual((path["before"]["vector"][0], path["after"]["vector"][0]), (prior, later))
            self.assertIsNone(path["before"]["recent"][y["chosen"]])
            self.assertEqual(path["after"]["recent"][y["chosen"]], 0)

    def test_absent_evidence_is_not_coverage(self):
        answers, inputs = {}, panel.population(self.q)
        for q in self.q:
            reply = dict(file=q["file"], **q["site"], facts={"alias_events": dict(
                complete=False, status="unknown", reasons=["not modeled"], states=[], witnesses=[])})
            answers[q["id"]] = dict(ordinary=reply)
            if q["jsBoolean"]:
                answers[q["id"]]["boolean"] = {"rejected": "ValueError"}
        additions, report = panel.tally(answers, {name: [] for name in inputs})
        self.assertEqual(additions, [])
        self.assertEqual(report["grades"], {"guard-unresolved": 90, "missing-position": 300})
        self.assertEqual(sum(v["items"] for v in report["supplemental"].values()), 9)
