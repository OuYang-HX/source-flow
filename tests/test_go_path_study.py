import unittest

from evaluation.quality import go_path_study as study


class GoReference(unittest.TestCase):
    def test_all_reference_inputs_and_shadow_controls(self):
        reports = study.observations()
        intermediate = study.read(study.ROOT/"intermediate.json")
        base = study.read(study.ROOT/"linux-before.json")
        self.assertEqual(intermediate["inputs"], base["inputs"])
        self.assertNotEqual(intermediate["engine"], base["engine"])
        partial = study.summarize(intermediate)
        for method, total in study.SIZE.items():
            with self.subTest(method=method):
                before, after = (reports[k][method] for k in ("before", "after"))
                self.assertEqual(before["unknown"], total)
                self.assertEqual(partial[method]["unknown" if method == "Split" else "exact"], total)
                self.assertEqual(after["exact"], total)
                for stage in (before, partial[method], after):
                    self.assertEqual(stage["guardFailures"], 0)
