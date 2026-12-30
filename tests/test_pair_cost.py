import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import pair_cost as cost
from evaluation.quality.pending_cost import _ROOT, engine_digest


class PairCostTests(unittest.TestCase):
    def test_rotation(self):
        work = list(cost._jobs())
        rows = [meta for _, meta in cost._schedule(work)]
        self.assertEqual(len(rows), 9 * 2 * (12 + 4))
        self.assertEqual([r["side"] for r in rows[18:20]], ["after", "before"])
        self.assertEqual(rows[18]["id"], "paired/512/1")
        self.assertEqual(rows[216]["metric"], "peakBytes")
        self.assertEqual(rows[216]["id"], "paired/512/0")

    def test_contract(self):
        work = list(cost._jobs())
        with TemporaryDirectory() as tmp, patch.object(cost, "_PAIRS", {"ns": 1}), \
                patch.object(cost, "_jobs", return_value=work[1:2] + work[4:5] + work[-1:]):
            path = Path(tmp) / "sample.json"
            cost.measure(path, _ROOT, _ROOT)
            data = json.loads(path.read_bytes())
            engine = engine_digest()
            groups = cost.summarize(path, engine, engine)["groups"]
            self.assertEqual(groups["paired/512/1"]["methods"], {"mapped": 511, "scope": 1})
            self.assertEqual(groups["ambiguous/512/1"]["methods"], {"mapped": 509, "unpaired": 6})
            self.assertEqual(groups["units/512/512"]["methods"], {"scope": 512})
            with self.assertRaises(ValueError):
                cost.summarize(path, engine, "f" * 64)
            trials = data["trials"]
            for row, key, bad in [(trials[1], "side", "before"), (trials[0], "sample", True),
                                  (trials[1], "work", "e" * 64), (trials[0], "engine", "e" * 64),
                                  (trials[1]["answer"], "pages", ["e" * 64]),
                                  (trials[1]["answer"], "report", "e" * 64),
                                  (trials[1]["answer"], "methods", {"mapped": 512})]:
                with patch.dict(row, {key: bad}), self.assertRaises(ValueError):
                    cost._validate(cost._jobs(), trials, data["engines"])
