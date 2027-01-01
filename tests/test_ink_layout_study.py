from collections import Counter
from unittest import TestCase
from evaluation.quality import ink_layout_study as study
from evaluation.quality.scaling import read


class LayoutEvidence(TestCase):
    def test_keep_every_outside_hit_and_all_opaque_values(self):
        results = study.observations()
        scan = results["scan"]["totals"]
        self.assertEqual((scan["required"],scan["reached"],scan["unlabelled"],scan["keptAll"]),
                         (360,360,871,1087))
        self.assertEqual(len(read(study.ROOT/"layer.json")),36)
        for model in study.MODELS:
            for language,groups in results[model]["cells"].items():
                self.assertIn(language,study.LANGS.values())
                for split in ("calibration","heldout"):
                    totals = Counter(groups[split])
                    self.assertEqual((totals["tp"],totals["tn"],totals["exact"],totals["guards"]),(2,2,4,1))
                    self.assertEqual(sum(totals[k] for k in ("fn","fp","missing","wrong","unknown","guardFailures")),0)

    def test_rendered_sql_denominator(self):
        rows = [c for c in study.tasks().values() if c["language"]=="sql"]
        for group,distinct in (("regular",48),("protection",10)):
            self.assertEqual(len({(r["model"],r["source"]) for r in rows if r["group"]==group}),distinct)
