"""Offline audit. Timing is descriptive, never a pass threshold."""
from unittest import TestCase

from evaluation.quality import observation_batch_cost as study
from evaluation.quality.scaling import HERE, read


class ObservationCost(TestCase):
    def test_two_systems_both_versions(self):
        root = HERE / "results" / "observation_batch"
        reference, engines = {}, {}
        for pair in ("initial-", ""):
            for label in ("linux", "windows"):
                folder = root / (pair + label)
                data = study.verify(folder)
                engine = read(folder / "checks.json")["metadata"]["engine"]
                self.assertEqual(engine, engines.setdefault(pair, engine))
                for name, summary in data.items():
                    expected = summary["registration"], summary["result_sha256"]
                    self.assertEqual(expected, reference.setdefault(name, expected))
        self.assertNotEqual(engines[""], engines["initial-"])
        self.assertEqual(set(reference), {"shape", "handle", "scattered"})
