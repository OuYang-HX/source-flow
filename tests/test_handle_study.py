from unittest import TestCase

from evaluation.quality import handle_study as study, layers


class HandleStudy(TestCase):
    def test_replay_sites_and_inventory(self):
        seen = study.observations()
        scan = seen["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (240, 240, 1070))
        for mode in study.MODELS:
            for group in seen[mode]["splits"].values():
                self.assertEqual(tuple(group[name] for name in ("tp", "tn", "exact", "guards", "unsupported")),
                                 (20, 20, 40, 20, 20))
                self.assertFalse(sum(group[n] for n in ("fp", "fn", "missing", "guardFailures", "wrong", "unknown")))

    def test_matrix_scopes(self):
        found = {(i, lang) for (i, lang), entries in layers.entries().items()
                 if any(e["report"] == "handle.md" for e in entries)}
        self.assertEqual(found, {(number, lang) for number in study.MODELS.values()
                                 for lang in study.helper_local_cases._EXTENSIONS})
