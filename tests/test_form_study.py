from collections import Counter
from pathlib import Path
from unittest import TestCase

from evaluation.quality import form_study as study, public_form
from evaluation.quality.scaling import HERE, digest, read


class FormStudy(TestCase):
    def test_arriving_rows_and_kept_unknowns(self):
        result = study.observations()
        total = result["scan"]["totals"]
        self.assertEqual([total[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [608,528,80,432])
        for split in ("calibration","heldout"):
            for mode in study.MODELS:
                counts = result[mode]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[66,55,33,22,11,0,0,0])

    def test_raw_wpt_table_keeps_one_go_source_unknown(self):
        results = []
        for host in ("linux","windows"):
            result = read(HERE/"results"/"public_form"/(host+".json"))
            self.assertGreater(result.pop("timeNs"),0)
            self.assertEqual(result["engine"],read(study.ROOT/"checks.json")["engine"])
            ref = result["registration"]
            self.assertEqual(ref["source"],public_form.SHA)
            self.assertEqual(ref["scripts"]["public_form.py"],digest(Path(public_form.__file__)))
            self.assertEqual([ref[k] for k in ("inputs","original","pairs")],[385,35,44])
            flags = result["outcomes"]
            self.assertEqual(Counter(flags),dict(Y=384,U=1))
            for i,lang in enumerate(ref["languages"]):
                self.assertEqual(result["counts"][lang],Counter(flags[i::11]))
            self.assertEqual(result["counts"]["go"],dict(Y=34,U=1))
            results.append(result)
        self.assertEqual(*results)
