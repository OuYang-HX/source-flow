from pathlib import Path
from unittest import TestCase

from evaluation.quality import precision_study as study, public_decimals
from evaluation.quality.scaling import HERE, digest, read


class PrecisionStudy(TestCase):
    def test_whole_argument_decisions_and_rounding_paths(self):
        result = study.observations()
        total = result["scan"]["totals"]
        self.assertEqual([total[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [705,420,285,555])
        for split in ("calibration","heldout"):
            for mode in study.MODELS:
                counts = result[mode]["splits"][split]
                n = 10 if mode.endswith("64") else 5
                expected = (11,9,5,4,2) if mode.startswith("exact") else (3,2,1,1,1)
                keys = ("inputs","exact","tp","tn","guards","fn","fp","guardFailures")
                self.assertEqual([counts[k] for k in keys],[*(x*n for x in expected),0,0,0])

    def test_public_reference_and_complete_outputs(self):
        rows = []
        for host in ("linux","windows"):
            x = read(HERE/"results"/"public_decimals"/(host+".json"))
            self.assertTrue(x.pop("timeNs")>0)
            ref = x["registration"]
            self.assertEqual(x["engine"],read(study.ROOT/"checks.json")["engine"])
            self.assertEqual(ref["script"],digest(Path(public_decimals.__file__)))
            self.assertEqual(ref["source"],public_decimals.SHA)
            self.assertEqual(ref["policy"],public_decimals.OPTIONS)
            self.assertEqual([ref[k] for k in ("inputs","distinct","exact")],[1016,1013,19])
            self.assertEqual(x["counts"],dict(policyCorrect=1016,valueCorrect=1016))
            rows.append(x)
        self.assertEqual(*rows)
