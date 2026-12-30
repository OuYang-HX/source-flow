"""Unregistered paper examples check denominator, truth and evidence handling."""
from copy import deepcopy
import unittest

from evaluation.quality import papyrus_probe as p


def mini():
    rows = []
    for split, cast in (("calibration", "byte"), ("holdout", "short")):
        for group, delta in (("regular", 2), ("protection", 5)):
            end = "b - x"
            source = f"class Paper {{ static long draw(byte x) {{ int b=({cast})(x+{delta}); return {end}; }} }}"
            start = source.index(end)
            values = [delta - 256, delta] if cast == "byte" else [delta]
            item = dict(id=f"{split}_{group}", family=cast, group=group, split=split, inputs=256,
                        target=[start, start + len(end)], values=values, source=source, storage="int")
            rows.append(p._select(item))
    return rows


class PapyrusProbeTests(unittest.TestCase):
    def setUp(self):
        self.cases = mini()
        self.packet = p._capture(self.cases, None)

    def test_split_and_support(self):
        result = p._score(self.cases, self.packet)
        self.assertEqual((result["inputs"], result["positions"], result["targets"]), (1024, 8, 4))
        for split in result["splits"].values():
            for group in split.values():
                self.assertEqual(group["size"], 1)
                self.assertEqual(group["after"]["strictSuccess"], 1)
                self.assertEqual(group["after"]["invalid"], 0)
                self.assertEqual(group["after"]["valuesExclude"], 0)
        self.assertEqual(p._first(self.packet), p._capture(self.cases, None, baseline=True))

    def test_tampering(self):
        packet = deepcopy(self.packet)
        key = self.cases[0]["id"]
        del packet["answers"][key]
        with self.assertRaises(ValueError):
            p._score(self.cases, packet)
        self.packet["anchors"][key].pop()
        with self.assertRaises(ValueError):
            p._score(self.cases, self.packet)

    def test_omitted_value_is_not_exact(self):
        self.cases[0]["values"].append(3)
        result = p._score(self.cases, self.packet)
        stats = result["splits"]["calibration"]["regular"]["after"]
        self.assertEqual((stats["strictSuccess"], stats["valuesExclude"]), (0, 1))

    def test_out_of_bounds(self):
        for change in ({"target": [0, 8000]}, {"inputs": 0}, {"storage": "byte"}):
            with self.assertRaises(ValueError):
                p._select(dict(self.cases[0], **change))
