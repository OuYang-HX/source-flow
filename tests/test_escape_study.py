from statistics import median
from unittest import TestCase

from evaluation.quality import escape_study as study, exit_batch
from evaluation.quality.scaling import HERE, read


class EscapeStudy(TestCase):
    def test_selective_escape_on_both_splits(self):
        result = study.observations()
        totals = result["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [760,312,448,630])
        for split in ("calibration","heldout"):
            counts = result["origin"]["splits"][split]
            keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
            self.assertEqual([counts[k] for k in keys],[156,130,65,65,26,0,0,0])

    def test_complete_answers_and_paired_medians(self):
        bench = exit_batch.Batch(None,exit_batch.workloads,
                                 (exit_batch.__file__,exit_batch.escape_sources.__file__))
        expected = bench.register(exit_batch.workloads())
        outputs = []
        for host in ("linux","windows"):
            data = read(HERE/"results"/"exit_batch"/(host+".json"))
            self.assertEqual(data["registration"],expected)
            self.assertEqual(data["engine"],read(study.ROOT/"checks.json")["engine"])
            outputs.append(data["answers"])
            self.assertEqual(set(data["answers"]),set(expected["inputs"]))
            for k,v in data["answers"].items():
                self.assertEqual(v,data["answers"][k.replace("-batch","-single")])
                samples = data["samplesNs"][k]
                self.assertEqual(len(samples),5)
                self.assertTrue(all(type(x) is int and x>0 for x in samples))
                self.assertEqual(data["timesNs"][k],median(samples))
        self.assertEqual(*outputs)
