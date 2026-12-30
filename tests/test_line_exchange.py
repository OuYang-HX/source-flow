"""The previous batch receipts and the new subprocess must agree."""
from unittest import TestCase

from evaluation.quality import line_cost, line_exchange


class LineProtocolTests(TestCase):
    def test_receives_a_line_before_sending_the_next(self):
        answer = line_exchange.observe()
        self.assertEqual(answer["rows"], 38)
        self.assertEqual([r["window"] for r in answer["streams"]], [1, 32, 256])
        self.assertEqual(answer["reasons"], dict(solved=34, invalid_input=3, unsupported=1))
        self.assertEqual(len({r["answers"] for r in answer["streams"]}), 1)

    def test_fixed_inputs(self):
        jobs = line_cost._jobs()
        self.assertEqual([item["id"] for item in jobs], [
            "batch/38", "batch/1216", "match/3", "stale/256", "stale/131072", "stale/8388608"])
        self.assertEqual([item["rows"] for item in jobs[2:]], [64] * 4)
        trial = line_cost._trial(jobs[0], "ns")
        self.assertEqual(trial["answers"], jobs[0]["answers"])
        self.assertNotEqual(line_cost._trial(jobs[2], "ns")["answers"],
                            line_cost._trial(jobs[3], "ns")["answers"])
        with self.assertRaises(ValueError):
            line_cost._trial(dict(jobs[0], answers="0"*64), "ns")
