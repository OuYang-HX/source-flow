"""Independent validation of statement-to-projection correspondence and transport."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import azurite_probe as p
from tests.test_tint_probe import samples


def cases():
    return [dict(c, cohort="fresh" if i % 2 else "history", split="calibration",
                 selectStart=0, selectEnd=c["end"]) for i, c in enumerate(samples())]


def capture(data, points=None):
    packet = p._capture(data, points or p._points(data))
    seen = {k:v["statement"] for k,v in packet["answers"].items() if "statement" in v}
    packet["transport"] = dict(rows=sum(len(v["statement"]) for v in packet["anchors"].values()),
                               decisions=p.cost._digest(seen))
    return packet


class TransportTests(TestCase):
    def test_term_and_statement_use_the_same_value(self):
        rows = cases()
        packet = capture(rows)
        out = p._score(rows, packet)
        self.assertEqual(out["targets"], 6)
        self.assertEqual(out["differences"], {})
        self.assertEqual(out["total"]["fresh/protection"]["after"]["refused"], 1)
        self.assertTrue(all(v["before"] == v["after"] for v in out["total"].values()))
        self.assertEqual(p.legacy(packet), p._capture(rows, packet["anchors"]))

    def test_independent_misses_and_lost_answers(self):
        rows = cases()
        points = p._points(rows)
        points[rows[0]["id"]]["term"] = []
        points[rows[2]["id"]]["statement"] = []
        points[rows[4]["id"]]["statement"].append([2, 5])
        packet = capture(rows, points)
        result = p._score(rows, packet)
        self.assertEqual(len(result["differences"]), 3)
        self.assertEqual(result["targets"], 4)
        total = result["total"]["history/regular"]
        self.assertEqual((total["before"]["missed"], total["after"]["missed"]), (1, 2))
        self.assertEqual((total["locatedLater"], total["lost"], total["gained"]), (1, 2, 1))

    def test_tampered_evidence_or_missing_transport(self):
        rows = cases()
        original = capture(rows)
        for mode in ("term", "statement"):
            packet = deepcopy(original)
            part = packet["answers"]["q0"][mode]["answer"]["facts"][p.FACT]
            part["evidence"][1]["byteOffset"]["start"] += 1
            with self.assertRaisesRegex(ValueError, "incorrect projection"):
                p._score(rows, packet)
        original["transport"]["rows"] += 1
        with self.assertRaisesRegex(ValueError, "unconfirmed transport"):
            p._score(rows, original)

    def test_invalid_location_is_not_a_successful_protection(self):
        rows = cases()
        points = p._points(rows)
        packet = capture(rows)
        key = rows[-1]["id"]
        packet["answers"][key]["term"] = dict(reason="invalid_input", answer=None, diagnostics=["bad"])
        self.assertEqual(p._score(rows, packet)["total"]["fresh/protection"]["before"]["wrong"], 1)
        points[key]["term"] *= 2
        with self.assertRaisesRegex(ValueError, "repeated hit"):
            p._score(rows, capture(rows, points))

    def test_cost_requires_identical_answers(self):
        rows = cases()
        with patch.object(p, "boards", return_value=rows):
            jobs, expected, groups = p.workload(capture(rows))
        self.assertEqual(set(groups), {"history", "fresh"})
        self.assertTrue({"rows", "checksum"}.isdisjoint(p.TIMER.header(jobs, "a"*64)))
        bad = {k: dict(arm) for k, arm in expected.items()}
        bad["after"]["fresh"] = dict(bad["after"]["fresh"], count=-1)
        with self.assertRaisesRegex(ValueError, "different CLI batch size"):
            p.TIMER.summarize(None, jobs, bad, "a"*64, groups)
        for arm in ("before", "after"):
            summary, decisions = p.TIMER.trial(jobs, arm, "a"*64)
            self.assertEqual(dict(decisions), expected[arm])
            self.assertEqual([len(summary[k]) for k in ("cold", "repeat")], [2, 2])

    def test_outer_whole_statement_and_exact_bytes(self):
        self.assertEqual(p._outer(" \tsElEcT 1 \n;  "), (2, 10))
        self.assertEqual(p._outer("SELECT 7"), (0, 8))
        with self.assertRaises(ValueError):
            p._outer("selector 1")
