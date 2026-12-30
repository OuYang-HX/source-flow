"""Synthetic timing packets only. No external tool, corpus, or input archive."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import assertion_cost as cost


class AssertionCostTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "cost.json"
        rows = []
        for pair in range(2):
            for panel, (_, files, sites) in cost.PANELS.items():
                anchor, old, new = cost.SNAPSHOTS[panel]
                arms = [dict(fact=f, coldNs=t, repeatNs=1, reasons=cost._reasons(panel, f),
                             coldSha256=h, repeatSha256=h)
                        for f, t, h in zip(cost.FACTS, (8, 4), (old, new), strict=True)]
                rows.append(dict(pair=pair, panel=panel, locateNs=12, anchorsSha256=anchor,
                                 files=files, sites=sites, arms=arms[::-1] if pair else arms))
        self.data = dict(meta=cost._metadata(), runtime=cost._runtime(), pairs=2, rows=rows)

    def read(self, data):
        self.file.write_bytes(cost._json(dict(data=data, sha256=cost._hash(data))))
        return cost.summarize(self.file)

    def test_paired_and_incomparable(self):
        report = self.read(self.data)
        self.assertIsNone(report["lessonJava"]["coldNs"]["medianPairedAfterOverBefore"])
        for panel in ("boardJava", "boardPython"):
            self.assertEqual(report[panel]["coldNs"]["medianPairedAfterOverBefore"], .5)
            self.assertEqual(report[panel]["repeatNs"]["medianPairedAfterOverBefore"], 1)

    def test_reject_even_after_recomputing_checksum(self):
        for edit in (
            lambda r: r.pop(),
            lambda r: r.append(r[0]),
            lambda r: r.__setitem__(1, r[0]),
            lambda r: r.reverse(),
            lambda r: r[3]["arms"].reverse(),
            lambda r: r[0].update(pair=False),
            lambda r: r[0].update(locateNs=0),
            lambda r: r[0].update(anchorsSha256="0" * 64),
            lambda r: r[0]["arms"][0].update(reasons={"solved": 98}),
            lambda r: r[1]["arms"][1].update(coldSha256="0" * 64),
            lambda r: r[2]["arms"][0].update(repeatSha256="0" * 64),
        ):
            data = deepcopy(self.data)
            edit(data["rows"])
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.read(data)

    def test_invalid_time(self):
        for t in (True, -1, 0, 2**63, 1.0, float("nan"), float("inf"), "1", None):
            self.data["rows"][0]["arms"][1]["repeatNs"] = t
            with self.subTest(t=t), self.assertRaises(ValueError):
                self.read(self.data)

    def test_unsealed_change_and_duplicate_key(self):
        self.read(self.data)
        raw = self.file.read_bytes()
        for replacement in (b'"pairs": 3', b'"pairs": 2, "pairs": 2'):
            self.file.write_bytes(raw.replace(b'"pairs": 2', replacement))
            with self.assertRaises(ValueError):
                cost.summarize(self.file)
