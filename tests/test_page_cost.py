import unittest
from unittest.mock import patch

import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / "evaluation" / "quality" / "page_cost.py"
_spec = importlib.util.spec_from_file_location("page_cost", _path)
cost = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cost)
from jstring import review_cli
from jstring.review_context import context_pages


class PageCostTests(unittest.TestCase):
    def test_sink_and_cli_match_small_join(self):
        report = cost.fixture(9)
        with patch.object(cost, "BUDGET", 360):
            reference = b"".join(context_pages(report, max_bytes=360))
            sink = cost.Sink()
            sink.write(reference)
            self.assertGreater(sink.pages, 1)
            self.assertIn("画布".encode(), reference)
            for peak in (True, False):
                result = cost.measure(review_cli, report, peak)
                self.assertEqual(result["output"], sink.result())
                self.assertEqual(peak, "peak_bytes" in result)
                self.assertEqual(not peak, "wall_ns" in result)

    @patch.object(cost, "SIZES", (3,))
    def test_audit_checks_order_output_and_metrics(self):
        # Exercise protocol validation with the same CLI on both sides.
        data = cost.collect(dict.fromkeys(cost.ARMS, review_cli), context_pages, {})
        case, = data["cases"]
        cost.audit(data, context_pages, {})
        self.assertEqual(len(case["pairs"]), 8)
        case["pairs"][1].reverse()
        with self.assertRaisesRegex(ValueError, "order"):
            cost.audit(data, context_pages, {})
        case["pairs"][1].reverse()
        case["peaks"][0]["peak_bytes"] = -1
        with self.assertRaisesRegex(ValueError, "measurement"):
            cost.audit(data, context_pages, {})
        case["pairs"][0][0]["output"]["pages"] = 0
        with self.assertRaisesRegex(ValueError, "output"):
            cost.audit(data, context_pages, {})
