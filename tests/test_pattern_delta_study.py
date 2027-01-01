from unittest import TestCase
from evaluation.quality import pattern_delta_study as study


class PatternDeltaStudy(TestCase):
    def test_whole_languages_and_original_registration(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[2180,220,1960,2092])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(88,22,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(44,44,0,0,0))
        from evaluation.quality.scaling import read
        old,new = (read(study.ROOT/file) for file in ("capture.json","checks.json"))
        self.assertTrue(new["reportOnly"])
        self.assertEqual(old,{k:new[k] if k!="registration" else old[k] for k in old})
        first,last = (x["registration"] for x in (old,new))
        key = "pattern_delta_study.py"
        self.assertEqual(first["scripts"][key],"879fca1cf9bc30a9b04ff37d546365f89cd3f312d6c6a7dd6e479d0ae10ed0e9")
        self.assertEqual(first,dict(last,scripts=dict(last["scripts"],**{key:first["scripts"][key]})))
        entries = read(study.ROOT/"layer.json")
        self.assertEqual(len(entries),11)
        self.assertEqual({k:v for cell in entries for k,v in cell["contract"]["byCase"].items()},
                         {k:v["options"] for k,v in study.tasks().items()})
