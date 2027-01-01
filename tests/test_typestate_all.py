from unittest import TestCase

from evaluation.quality import typestate_all as study


class AllCandidates(TestCase):
    def test_denominators_queue_and_platform_results(self):
        reference = None
        for name in ("before", "after"):
            folder = study.ROOT / name
            counts = study.observations(folder)
            linux, windows = (study.read(folder / f) for f in ("checks.json", "windows.json"))
            for row in (linux, windows):
                samples = row.pop("timesNs")
                self.assertEqual(set(samples), {"review", "plain", "queue"})
                for values in samples.values():
                    self.assertEqual(len(values), 3)
                    self.assertTrue(all(type(n) is int and n > 0 for n in values))
            self.assertEqual(linux, windows)
            if reference:
                self.assertEqual(linux["decisions"], reference["decisions"])
                self.assertEqual(linux["registration"], reference["registration"])
            reference = linux
            self.assertEqual((counts["all"]["inputs"], counts["all"]["selected"]), (3090, 2850))
            self.assertEqual(counts["regular"]["deferred"], 240)
            self.assertEqual(counts["guards"]["selected"], 240)
            self.assertEqual(counts["unlabelled"]["unknown"], 2370)
