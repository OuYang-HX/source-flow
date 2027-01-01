"""Replay stored decisions and recompute labels and page totals without rescanning."""
import unittest
from statistics import median

from evaluation.quality import helper_study as study


class HelperStudy(unittest.TestCase):
    def test_paired_results_and_history(self):
        for folder, exact in ((study.ROOT / "initial", 112), (study.ROOT, 120)):
            report = study.observations(folder)
            counts = report["returns"]["total"]
            self.assertEqual((counts["regular"], counts["guards"], counts["missing"]), (120, 40, 0))
            self.assertEqual((counts["before_unknown"], counts["after_exact"]), (120, exact))
            self.assertEqual(counts["after_unknown"], 120 - exact)
            self.assertEqual((counts["before_refused"], counts["after_refused"]), (40, 40))
            self.assertEqual((counts["after_wrong"], counts["after_fn"], counts["regressed"]), (0, 0, 0))
            for group in report["returns"]["splits"].values():
                self.assertEqual((group["after_exact"], group["after_refused"]), (exact // 2, 20))
            hist = report["history"]
            self.assertEqual(hist["changes"], dict(added=0, removed=10, regressed=0))
            self.assertEqual(hist["after"]["total"]["queue_selected"], 100)

    def test_paging_artifacts(self):
        hosts = []
        for platform in ("linux", "windows"):
            data = study.read(study.ROOT / "initial" / (platform + ".json"))
            self.assertEqual((data["files"], data["pageBytes"], data["rounds"]), (96, 4096, 3))
            hosts.append([])
            for g in data["groups"]:
                self.assertEqual((g["correct"], g["kept"], g["deferred"]), (96, 48, 48))
                for key, values in g["samplesNs"].items():
                    self.assertEqual(len(values), data["rounds"])
                    self.assertEqual(median(values), g["medianNs"][key])
                hosts[-1].append((g["filesPerReport"], g["ordinary"], g["queue"]))
            self.assertEqual([n for n, _, _ in hosts[-1]], [1, 8, 96])
        self.assertEqual(hosts[0], hosts[1])
