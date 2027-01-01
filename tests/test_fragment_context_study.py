from unittest import TestCase

from evaluation.quality import fragment_context_study as study
from evaluation.quality.scaling import digest, read


class FragmentCounts(TestCase):
    def test_separate_optional_hints_and_original_whole_report(self):
        path = study.ROOT/"checks.json"
        self.assertEqual(digest(path),"dd92aa1a23606fbb6b40102089b6719fb40c20e6fa067aa27eba3e644ebe0c8d")
        data = read(path)
        counts = study.summarize(data)
        for split in ("calibration","heldout"):
            clean = counts[split+"-clean"]
            damaged = counts[split+"-inside"]
            later = counts[split+"-later"]
            self.assertEqual((clean["total"],clean["damaged"],clean["hint"]),(11,0,0))
            self.assertEqual((damaged["damaged"],damaged["hint"],damaged["missing"]),(8,0,3))
            self.assertEqual((later["total"],later["damaged"],later["hint"]),(11,11,11))
        for family,hits,same in (("classes",37,22),("returns",45,10)):
            self.assertEqual(data["external"][family]["kept"],hits)
            self.assertEqual((counts[family]["same"],counts[family]["unknown"]),(same,28-same))
