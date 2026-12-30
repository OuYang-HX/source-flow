"""Sanity checks of the fixed questions, independent of solver answers."""
from unittest import TestCase

from evaluation.quality import fresco_probe as probe, fresco_study as study, receipt_cost
from evaluation.quality.scaling import read


class FrozenSelectionTests(TestCase):
    def test_registration(self):
        self.assertEqual(study.register(), read(probe.REGISTER))
        for name, n in zip(probe.SCENARIOS, [36, 64, 462], strict=True):
            self.assertEqual(len(probe.boards(name)), n)
            self.assertTrue(probe.selectors(name))

    def test_overlap_and_unknown_handling(self):
        records = []
        for i, (answer, sent) in enumerate((("always-false", True), ("always-true", True), ("mixed", False))):
            records.append(dict(id=str(i), group="regular", expected=answer, positive=sent,
                                before=dict(outcome="unknown", sent=True),
                                after=dict(outcome="exact", sent=sent, verdict=answer),
                                audit="confirmed", split="heldout", language="go"))
        all_results = probe.summarize("toggle", records, 3, 3)["total"]
        self.assertEqual(all_results["before"]["FP"], 1)
        self.assertEqual(all_results["after"]["TP"], 2)
        for code in ("570", "571"):
            row = all_results["byPredicate"][code]
            self.assertEqual((row["before"]["TP"], row["before"]["FP"]), (1, 2))
            self.assertEqual((row["after"]["TP"], row["after"]["TN"]), (1, 2))

    def test_essential_positions_and_first_witness(self):
        sample = dict(inputs=["a", "b"], rows=[True, True, False, False])
        answer = probe.truth(sample)
        self.assertEqual(answer["essential"], [0])
        self.assertEqual(answer["counts"], {"true": 2, "false": 2, "null": 0})
        self.assertEqual(answer["witnesses"]["false"], [True, False])
        self.assertEqual(answer["witnesses"]["true"], [False, False])

    def test_input_fixture_is_bounded(self):
        info, _, raw, token = receipt_cost.fixture("many")
        self.assertEqual((info["files"], info["records"], info["sourceBytes"]), (256, 2048, 8 * 1024**2))
        self.assertLess(len(token) + sum(map(len, raw)), 8 * 1024**2)
