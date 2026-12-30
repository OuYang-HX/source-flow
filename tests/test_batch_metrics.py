"""Offline protocol tests. Never load an engine."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock

metrics = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                             "evaluation/quality/batch_metrics.py"))


class Protocol(unittest.TestCase):
    def test_manifest(self):
        sources, batches = metrics["corpus"]()
        self.assertEqual(metrics["digest"]([sources, batches]),
                         "877eb9eba7fa016395cc6e7cd9427334251dd6f0ad90d8613d7431c974342fe7")
        self.assertEqual(sum(map(len, batches.values())), 132)
        for batch in batches.values():
            for file, start, end, _ in batch:
                self.assertEqual(sources[file][end], ";")
                self.assertTrue(sources[file][start:end])

    def test_timer_and_parity(self):
        events = []
        rows = [dict(reason="solved", answer=i, diagnostics=[]) for i in range(2)]
        view = Mock()
        view.decide_many.side_effect = lambda q: events.append("call") or [
            Mock(to_dict=lambda r=r: events.append("row") or r) for r in q]

        def clock():
            events.append("tick")
            return len(events)

        sample = metrics["sample"]
        self.assertEqual(sample(view, rows, rows, clock), 2)
        self.assertEqual(events, ["tick", "call", "tick", "row", "row"])
        for bad in (rows[::-1], rows[:1], rows + rows,
                    [rows[0], dict(rows[1], reason="indeterminate")],
                    [rows[0], dict(rows[1], diagnostics=["changed"])],
                    [rows[0], dict(rows[1], answer=True)]):
            with self.assertRaises(ValueError):
                sample(view, bad, rows, clock)

    def test_orders_and_totals(self):
        calls, report = [], {}

        def refs(status):
            return {k: [{"reason": status}] * len(v) for k, v in metrics["corpus"]()[1].items()}

        def read(side, key):
            if key is None:
                return refs("solved")
            calls.append(side)
            return 2 if side == "A" else 1

        metrics["paired"](read, report)
        self.assertEqual("".join(calls), ("AB" + "ABBA" * 4) * 8)
        self.assertEqual(report["total_ns"]["A"], [16] * 8)
        self.assertEqual(report["total_ns"]["median_A_over_B"], 2)
        failed = {}
        with self.assertRaises(ValueError):
            metrics["paired"](lambda side, key: refs(side), failed)
        self.assertEqual(failed["stage"], "B singles")
