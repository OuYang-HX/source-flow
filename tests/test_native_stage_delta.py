from unittest import TestCase

from evaluation.quality import native_stage_delta as study


class ReplayCppArrays(TestCase):
    def test_no_reselection_or_dropped_guards(self):
        obs = study.observations()
        self.assertEqual(obs["reused"], 120)
        self.assertEqual(obs["transitions"], {"unknown-unknown":8, "changes-changes":4, "stable-stable":4,
                                             "unknown-changes":4, "unknown-stable":4})
        for side, expected in (("before", (88, 8, 4, 100)), ("after", (96, 0, 0, 96))):
            total = obs[side]["total"]
            self.assertEqual(tuple(total[k] for k in ("exact", "unknown", "fp", "selected")), expected)
            self.assertFalse(sum(total[k] for k in ("fn", "wrong", "missing", "structuralWrong", "guardFailures")))
            self.assertEqual(obs[side]["affected"]["inputs"], 24)

    def test_reject_cherry_picking(self):
        packet, candidates = study._seed()
        data = {k: {key: packet[k][key] for key in candidates} for k in ("graphs", "answers")}
        data["answers"].pop(next(iter(candidates)))
        with self.assertRaisesRegex(ValueError, "entire affected stratum"):
            study.compare(packet, candidates, data)
