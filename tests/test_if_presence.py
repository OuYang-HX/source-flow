from unittest import TestCase

from evaluation.quality import if_presence as m


class FieldOccurrenceStudy(TestCase):
    def test_same_locations_all_channels(self):
        result = m.observations()
        counts = result["counts"]
        self.assertEqual((counts["calls"],counts["guarded"],counts["guarded_present"],counts["conflicts"]),
                         (11,3,3,0))
        scores = result["scores"]
        for mode, expected in (("value",(6,1,3,4)),("protected",(8,0,4,6)),("observation",(8,0,4,4))):
            row = scores[mode]["total"]
            self.assertEqual((row["selected"],row["fn"],row["fp"],row["unknown"]),expected)
        new = scores["observation"]["total"]
        self.assertEqual((new["unknownPositive"],new["positiveOnNegative"]),(2,2))

    def test_versions_retain_their_original_answers(self):
        results = m.ROOT.parent
        runs = m.read(results / "if_return_timings" / "checks.json")
        for version, folder in (("120","if_writes"),("121","if_defaults"),("123","if_defaults")):
            prior = m.read(results / folder / "checks.json")
            stamp = m.read(m.ROOT / "checks.json") if version == "123" else prior
            self.assertEqual(runs[version]["engine"],stamp["engine"])
            self.assertEqual(runs[version]["raw"],prior["raw"])
            samples = runs[version]["timesNs"]
            self.assertEqual(len(samples),3)
            for sample in samples:
                self.assertEqual(set(sample),{"fields","effects"})
                self.assertTrue(all(type(x) is int and x > 0 for x in sample.values()))
