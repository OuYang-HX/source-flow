"""Replay lexical exercises without downloading the independent Go data."""
from unittest import TestCase

from evaluation.quality import album_names_study as study, album_reference as oracle, layers
from evaluation.quality.scaling import read


class AlbumNamesStudy(TestCase):
    def test_disagreement_rows_and_retained_unknowns(self):
        result = study.observations()
        self.assertEqual(result["scan"]["totals"],dict(inputs=1980,reached=1980,candidates=2280,unlabelled=300))
        self.assertEqual(len(study.MODELS),15)
        for key in study.MODELS:
            cells = result[key]["cells"]
            self.assertEqual(len(cells),11)
            for splits in cells.values():
                self.assertEqual(set(splits), {"calibration","heldout"})
                for t in splits.values():
                    self.assertEqual([t[k] for k in ("exact","tp","tn","guards","selected")], [5,3,2,1,4])
                    for key2 in ("missing","unknown","fp","fn","guardFailures","wrong"):
                        self.assertEqual(t[key2],0)
        self.assertEqual(sum(any(v["report"]=="album_names.md" for v in values)
                             for values in layers.entries().values()),165)

    def test_distinct_reference_populations(self):
        data = oracle.observations()
        self.assertEqual(data["engine"],read(study.ROOT/"checks.json")["engine"])
        self.assertEqual((data["public"],data["generated"]),(36,21875))
        self.assertEqual(data["mismatches"],[])
        self.assertEqual(data["disagreements"],dict(anchor=0,ascents=0,clean=0))
        self.assertEqual(data["results"],"ea7f67a24eb2c0dcdb6e2877708ec84887395d9dc4cc646a28b0f93bdf62b459")
