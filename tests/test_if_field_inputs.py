from unittest import TestCase

from evaluation.quality import if_field_inputs as m


class FieldInputsStudy(TestCase):
    def test_all_matched_candidates_replayed_without_relocation(self):
        before = m.ROOT.parent / "if_field_inputs_before"
        old = m.observations(before)
        new = m.observations()
        self.assertEqual(old["scan"], new["scan"])
        self.assertEqual(dict(new["scan"]), dict(candidates=15, expected=11, matched=11, guarded=3, conflicts=0))
        initial = old["scores"]["protected"]["total"]
        self.assertEqual((initial["selected"], initial["unknown"]), (10,10))
        def packet(root):
            return m.branch_probe.load(root/"replies.json.gz",m.read(root/"checks.json")["raw"])
        a, b = packet(before), packet(m.ROOT)
        self.assertEqual(a["labels"], b["labels"])
        self.assertEqual(a["hits"], b["hits"])
        self.assertEqual({k:r["points"] for k,r in a["answers"].items()},
                         {k:r["points"] for k,r in b["answers"].items()})

    def test_value_only_miss_remains_in_the_record(self):
        scores = m.observations()["scores"]
        value, protected = (scores[key]["total"] for key in ("value","protected"))
        self.assertEqual((value["inputs"], value["fn"], value["fp"], value["selected"]), (10,1,3,6))
        self.assertEqual((protected["inputs"], protected["fn"], protected["fp"], protected["selected"]),
                         (10,0,4,8))
        self.assertEqual((protected["unknownPositive"],protected["unknownNegative"]), (3,3))
