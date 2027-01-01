from unittest import TestCase

from evaluation.quality import typestate_study as study, layers


class TypestateStudy(TestCase):
    def test_registered_state_transitions(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (720, 720, 2370))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["exact"], split["guards"], split["selected"]), (40, 20, 40))
                self.assertEqual((split["tp"], split["tn"]), (20, 20))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))

    def test_scoped_classroom_results(self):
        self.assertEqual({key for key, entries in layers.entries().items()
                          if any(r["report"] == "typestate.md" for r in entries)},
                         {(n, lang) for n in (408, 841, 573, 843, 704, 351) for lang in study.helper_local_cases._EXTENSIONS})
