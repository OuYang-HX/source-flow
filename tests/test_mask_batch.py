from unittest import TestCase

from evaluation.quality import mask_batch as study
from evaluation.quality.scaling import read


class MaskParity(TestCase):
    def test_preserve_responses_across_engines_and_systems(self):
        engines, expected = {}, {}
        for prefix in ("prior-", "initial-", ""):
            for label in ("linux", "windows"):
                folder = study.ROOT / (prefix + label)
                times = study.verify(folder)
                self.assertEqual(set(times), {"shared", "disjoint"})
                data = read(folder / "checks.json")
                engine = data["engine"]
                self.assertEqual(engine, engines.setdefault(prefix, engine))
                for key, case in data["cases"].items():
                    reply = case["responses"]
                    self.assertEqual(len(reply), 64)
                    self.assertEqual(reply, expected.setdefault(key, reply))
        self.assertEqual(len(set(engines.values())), 3)
