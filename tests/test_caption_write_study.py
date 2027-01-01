"""Same old selection, answers and queue bytes before enabling helper effects."""
from unittest import TestCase

from evaluation.quality import atlas, branch_probe, caption_write_study as study
from evaluation.quality.scaling import read


class WriterStudy(TestCase):
    def test_fixed_profile_and_paired_changes(self):
        data = study.observations()
        checks = read(study.ROOT/"checks.json")
        packet = branch_probe.load(study.ROOT/"replies.json.gz",checks["raw"])
        # The independent pre-change run recorded the selected queue encoding only.
        baseline = dict(hits=packet["hits"],answers={k:{key:value for key,value in a["old"].items()
                        if key!="plain"} for k,a in packet["answers"].items()})
        self.assertEqual(atlas._hash(baseline),"36e7ec54a4f9e6ec53c26efa7bd815dd9d28ceb4fec2d817ec14a1af9982768c")
        self.assertEqual(checks["raw"],"640c90b419270e07ee25a7e5550ad03d911b8d60f834fee885631ad42d20c598")
        self.assertEqual(data["scan"]["totals"],dict(candidates=471,unlabelled=327,inputs=144,reached=144))
        self.assertEqual(len(data["cells"]),6)
        for lang in data["cells"].values():
            self.assertEqual(set(lang),{"calibration","heldout"})
            for split in lang.values():
                self.assertEqual([split[k] for k in ("old_unknown","new_exact","old_kept","new_kept","guards",
                                                     "new_tp","new_tn")],[10,10,12,7,2,5,5])
                for k in ("lostAnswers","lostRequired","new_guardFailures","old_guardFailures","new_unknown",
                          "new_wrong","missing","new_fp","new_fn"):
                    self.assertEqual(split[k],0)
