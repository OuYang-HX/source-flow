"""Synthetic samples only. Never launch an engine."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import isolation_memory as mem


class MemoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "samples"
        self.work = [dict(id=k) for k in ("distinct/512", "repeated/512")]
        self.answers = {job["id"]: mem._digest(job["id"]) for job in self.work}
        self.engines = {"old": "a" * 64, "new": "b" * 64}
        self.order = []
        mock = patch.object(mem, "_jobs", return_value=self.work)
        mock.start()
        self.addCleanup(mock.stop)
        with patch.object(mem.subprocess, "check_output", self.child):
            mem.measure(self.path, "old", "new")

    def child(self, cmd, *, cwd, input, timeout):
        self.assertEqual(cmd[1:3], ["-I", "-B"])
        job, mode = json.loads(input)
        n = len(self.order) % 8 // 2
        self.order.append((job["id"], mode, cwd.name))
        return mem._compact(dict(engine=self.engines[cwd.name], work=mem._digest(job),
                                 mode=mode, counts=[512] * (3 if mode == "hold" else 4),
                                 answers=[self.answers[job["id"]]] * (3 if mode == "hold" else 1),
                                 liveBytes=[1, 2, 3+n], cumulativePeakBytes=[7, 8, 10+n]))

    def summary(self):
        return mem.summarize(self.path, self.engines["old"], self.engines["new"], self.answers)

    def test_order_and_medians(self):
        self.assertEqual(self.order, [(job["id"], mode, arm)
                                      for job in self.work for mode in ("drop", "hold")
                                      for arm in ("old", "new", "new", "old") * 2])
        groups = self.summary()["groups"]
        for key, mode, arm in self.order:
            self.assertEqual(groups[key][mode][arm],
                             dict(medianLiveBytes=[1, 2, 4.5], medianPeakBytes=11.5))

    def test_invalid_evidence(self):
        original = self.path.read_bytes()
        self.path.write_bytes(original + b" ")
        with self.assertRaises(ValueError):
            self.summary()
        for change in (dict(pair=False), dict(arm="new"), dict(engine="f"*64),
                       dict(work="e"*64), dict(answers=["c"*64]), dict(counts=[512]*3),
                       dict(liveBytes=[1, True, 2]), dict(liveBytes=[1, 2, 100]),
                       dict(cumulativePeakBytes=[8, 7, 10]), dict(extra=1), None):
            with self.subTest(change=change):
                data = json.loads(original)
                data.pop("checksum")
                if change is None:
                    data["rows"].pop()
                else:
                    data["rows"][0].update(change)
                data["checksum"] = mem._digest(data)
                self.path.write_bytes(mem._compact(data))
                with self.assertRaises(ValueError):
                    self.summary()
