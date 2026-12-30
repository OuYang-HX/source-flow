import json
import unittest
from itertools import permutations
from unittest.mock import patch

from evaluation.quality import page_modes as modes


def pages(report, max_bytes):
    yield json.dumps(dict(offset=0, omitted=0, items=report["items"])).encode() + b"\n"


class PageModesTests(unittest.TestCase):
    def test_arguments(self):
        class CLI:
            @staticmethod
            def add_review(commands):
                cmd = commands.add_parser("review")
                cmd.add_argument("--units", action="store_true")
                cmd.add_argument("--format")
                cmd.add_argument("--context-bytes")
                cmd.add_argument("--spool-pages", action="store_true")
                cmd.add_argument("file")

        for arm in modes.ARMS:
            args = modes.arguments(CLI, arm)
            self.assertEqual(args.format, "context-pages")
            self.assertEqual(args.spool_pages, arm == "spool")

    @patch.object(modes.cost, "SIZES", (2,))
    def test_three_way_audit(self):
        cost = modes.cost

        def sample(arm, report, peak):
            metrics = dict(peak_bytes=10) if peak else dict(wall_ns=3, cpu_ns=0)
            return dict(output=cost.expected(report, pages), **metrics)

        with modes.protocol(), patch.object(cost, "measure", side_effect=sample) as measure:
            data = cost.collect({arm: arm for arm in modes.ARMS}, pages, {})
            self.assertEqual(measure.call_count, 3 + 12 * 3 + 3)
            measure.reset_mock()
            case, = data["cases"]
            orders = [tuple(row["arm"] for row in group) for group in case["pairs"]]
            self.assertEqual(orders, list(permutations(("join", "memory", "spool"))) * 2)
            summary, = cost.audit(data, pages, {})["cases"]
            self.assertEqual(summary["memory"]["peak_bytes"], 10)
            case["pairs"][0].reverse()
            with self.assertRaisesRegex(ValueError, "order"):
                cost.audit(data, pages, {})
            case["pairs"][0].reverse()
            case["peaks"][1]["wall_ns"] = 1
            with self.assertRaisesRegex(ValueError, "metric"):
                cost.audit(data, pages, {})
            measure.assert_not_called()
