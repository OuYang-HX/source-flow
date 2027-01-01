from unittest import TestCase

from evaluation.quality import paper_region_study as study, paper_region_public as public
from evaluation.quality.scaling import read, digest


class PaperRegions(TestCase):
    def test_every_four_row_observation_and_both_protections(self):
        data = study.observations()
        scan = data["scan"]["totals"]
        self.assertEqual((scan["candidates"],scan["reached"],scan["keptOutside"],scan["keptAll"]),(96,48,48,80))
        for model in study.MODELS:
            for group in data[model]["splits"].values():
                self.assertEqual((group["exact"],group["guards"],group["guardFailures"]),(8,4,0))
                self.assertEqual((group["tp"],group["tn"],group["fp"],group["fn"]),(4,4,0,0))
        self.assertEqual({(r["language"],r["cwe"]) for r in read(study.ROOT/"layer.json")},
                         {(lang,num) for lang in ("c","cpp") for num in (466,562)})

    def test_separate_public_views_keep_all_labels(self):
        path = study.ROOT/"clang.json"
        self.assertEqual(digest(path),"344f3dfbf96628bf7534a4bd1a8bd6c4838fd7a9509a6616ba489087204194f4")
        data = read(path)
        self.assertEqual((data["source"],data["wholeHits"],len(data["notReturns"])),(public.SHA,45,2))
        for name,group in data["results"].items():
            counts = public.grade(group["rows"])
            self.assertEqual(counts,group["counts"])
            self.assertEqual((counts["address"]["sites"],counts["address"]["assertions"]),(23,24))
            self.assertEqual(sum(c["sites"] for c in counts.values()),28)
            self.assertEqual(sum(c["unknown"] for c in counts.values()),28 if name=="whole" else 17)
            self.assertEqual(sum(c["lostUnknown"]+c["missed"]+c["wrong"] for c in counts.values()),0)
            if name=="functions":
                self.assertEqual((counts["address"]["exact"],counts["silent"]["exact"]),(9,2))
