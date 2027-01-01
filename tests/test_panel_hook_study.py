from statistics import median
from unittest import TestCase

from evaluation.quality import panel_hook_study as study
from evaluation.quality.scaling import read


class HookPanel(TestCase):
    def test_missed_on_every_exit_or_only_some(self):
        scores = study.observations()
        n = scores["scan"]["totals"]
        self.assertEqual((n["candidates"],n["reached"],n["keptAll"]),(57,24,47))
        self.assertEqual(scores["partial"]["total"]["exact"],6)
        common = scores["required"]["total"]
        self.assertEqual([common[key] for key in ("inputs","tp","tn","guards","guardFailures","wrong","fn","fp")],
                         [18,4,10,4,0,0,0,0])

    def test_saved_workloads(self):
        for platform in ("linux","windows"):
            report = read(study.ROOT/f"load-{platform}.json")
            self.assertEqual(report["engine"],read(study.ROOT/"checks.json")["engine"])
            self.assertEqual([s["files"] for s in report["sizes"]],[25,125,1025])
            for row in report["sizes"]:
                self.assertEqual(row["medianNs"],list(map(median,zip(*row["samplesNs"]))))
                self.assertTrue(all(t>0 for t in row["medianNs"]))
