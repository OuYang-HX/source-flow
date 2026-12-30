"""Paper checks of the transfer protocol, independent of candidate replies."""
from __future__ import annotations

from collections import Counter
import unittest

from evaluation.quality import contract_exercises as panel
from evaluation.quality.contract_judge import compare, schedules


def paper_rows(q, y):
    rows = []
    for label in y["parts"]:
        if y["cwe"] == 1058:
            rows.append([dict(slot=label["field"], volatile=label["volatile"],
                              initial=label["start"], direct=label["stores"]),
                         dict(operator=label["op"], right=label["operand"])])
        else:
            calls = [dict(args=[i["value"] for i in args], result=result, declaration=label["target"])
                     for args, result in zip(label["arguments"], label["results"], strict=True)]
            for i, leaf in enumerate(label.get("leaves", [])):
                calls.append(dict(leaf=leaf["value"]))
                if i == 1:
                    calls[-1]["support"] = len(label["reached"])
            rows.append(calls)
    return rows


class ContractExercises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions, cls.labels = panel.freeze()

    def cases(self):
        return zip(self.questions, self.labels, strict=True)

    def test_inventory(self):
        self.assertEqual(panel.digest(panel.manifest()),
                         "57b9c4c46e5dea158958848b95a16ae05dd78eb8e5961894e100982d933f4f85")
        self.assertEqual(Counter(y["changed"] for y in self.labels), {True: 49, False: 56, None: 55})
        for q, y in self.cases():
            self.assertEqual(q["id"], y["id"])
            self.assertNotIn("changed", q)
            self.assertNotIn("cwe", q)
            for part in q["parts"]:
                raw = part["source"].encode()
                for req in part["requests"]:
                    loc = req["site"]
                    lo, hi = (loc["byteOffset"][k] for k in ("start", "end"))
                    self.assertEqual(loc["line"], 1 + raw[:lo].count(b"\n"))
                    token = raw[lo:hi].decode()
                    self.assertTrue(token and token == token.strip())

    def test_hand_labels(self):
        for q, y in self.cases():
            if y["family"] == "synchronized":
                continue
            actual, proof = compare(q["policy"], paper_rows(q, y))
            self.assertIs(actual, y["changed"], (y["cwe"], y["family"]))
            if y["cwe"] == 670:
                self.assertEqual(proof["kind"], y["detail"])

    def test_preserve_input_correspondence(self):
        q, y = next((q, y) for q, y in self.cases() if y["family"] == "permutation")
        a, b = paper_rows(q, y)
        self.assertEqual(sorted(r["result"] for r in a), sorted(r["result"] for r in b))
        changed, proof = compare(q["policy"], [a, b])
        self.assertTrue(changed)
        self.assertEqual(proof["differences"], [0, 1, 3, 4])
        self.assertIsNone(compare(q["policy"], [a, b[:-1]])[0])

    def test_all_shuffles_and_shadow(self):
        for _, y in self.cases():
            if y["cwe"] != 1058 or y["changed"] is None:
                continue
            label = y["parts"][0]
            rows = schedules(label["start"], label["op"], label["operand"], label["stores"])
            self.assertEqual(len({tuple(p["order"]) for p in rows}), 6)
            for row in rows:
                self.assertEqual(sorted(row["order"]), [0, 0, 1, 1])
                expect = label["serial"] if row["order"][0] == row["order"][1] else label["overlapping"]
                self.assertEqual(row["final"], expect)
        with self.assertRaises(ValueError):
            schedules(10, "/=", 5, True)

    def test_all_refusals_are_retained(self):
        inputs = panel.population(self.questions)
        hits = {name: [] for name in inputs}
        raw = {uid: [dict(unavailable="no proof") for _ in p["requests"]]
               for uid, p in panel.unique(self.questions).items()}
        additions, report = panel.tally(raw, hits)
        self.assertFalse(additions)
        self.assertEqual(report["grades"], {"missing-position": 105, "guard-unresolved": 55})
        for langs in report["stats"].values():
            for row in langs.values():
                self.assertEqual(row["unknown"], row["positive"] + row["negative"])
                self.assertEqual(row["negative"], row["negativeRetained"])
                self.assertEqual(row["positiveMissed"], 0)
