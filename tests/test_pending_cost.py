"""Synthetic trials only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.quality import pending_cost as cost


class PendingCostTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "run"
        self.work = [dict(id=f"{kind}/512/{n}", spans=[0] * 512)
                     for kind in ("distinct", "repeated") for n in (0, 1, 512)]
        self.engine = "a" * 64
        for mock in (patch.object(cost, "_jobs", return_value=self.work),
                     patch.object(cost, "engine_digest", return_value=self.engine),
                     patch.object(cost.subprocess, "check_output", self.child)):
            mock.start()
            self.addCleanup(mock.stop)

    def child(self, cmd, *, cwd, input, timeout):
        self.assertEqual(cmd[1:3], ["-I", "-B"])
        job, meta = json.loads(input)
        n = int(job["id"].split("/")[-1])
        answer = dict(total=512, needsReview=n, filtered="b"*64, pages=["c"*64])
        value = (meta["pair"] + 1) * (1 if meta["pending"] else 2)
        return cost._compact(dict(meta, engine=self.engine, sample=value, answer=answer,
                                  report=cost._digest(meta["pending"])))

    def test_summary(self):
        cost.measure(self.path)
        data = cost.summarize(self.path, self.engine)
        group = data["groups"]["distinct/512/1"]
        self.assertEqual(group["ns"]["full"], dict(median=13, p95=24))
        self.assertEqual(group["peakBytes"]["pairedRatios"], [0.5]*4)
        trials = json.loads(self.path.read_bytes())["trials"]
        self.assertEqual(len(trials), 192)
        self.assertEqual([r["pending"] for r in trials if r["id"] == "distinct/512/1"],
                         [False, True, True, False]*8)
        with self.assertRaises(ValueError):
            cost.summarize(self.path, "d"*64)

    def test_corruption(self):
        cost.measure(self.path)
        original = self.path.read_bytes()
        for change in (dict(sample=True), dict(pair=False), dict(engine="f"*64),
                       dict(report="a"*64), dict(extra=1), dict(answer={}), dict(work="0"*64)):
            data = json.loads(original)
            data["trials"][0].update(change)
            del data["checksum"]
            data["checksum"] = cost._digest(data)
            self.path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                cost.summarize(self.path, self.engine)

    def test_filter(self):
        row = dict(needsReview=True)
        report = dict(summary=dict(total=2, needsReview=1), items=[dict(needsReview=False), row])
        pending = dict(report, items=[row], pendingOnly=True)
        pages = [b'{"offset":0,"omitted":0,"items":[{}]}\n']
        self.assertEqual(cost._answer(report, pages, False, 2), cost._answer(pending, pages, True, 2))
        with self.assertRaises(ValueError):
            cost._answer(dict(report, pendingOnly=True), pages, True, 2)
        with self.assertRaises(ValueError):
            cost._answer(pending, [], True, 2)
