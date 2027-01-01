from unittest import TestCase

from evaluation.quality import named_class_study as study, virtual_classes_public as public
from evaluation.quality.scaling import HERE, digest, read


class Names(TestCase):
    def test_same_answers_on_both_platforms(self):
        results = study.observations()
        old = read(study.ROOT/"linux-before.json")["reports"]
        new = read(study.ROOT/"linux-after.json")["reports"]
        for group in ("metrics","members"):
            self.assertEqual(old[group],new[group])
        for split in ("calibration","heldout"):
            first = results["before"][split]
            last = results["after"][split]
            self.assertEqual((first["U"],first["G"],first["kept"]),(6,3,9))
            self.assertEqual((last["E"],last["G"],last["kept"],last["lostGuard"]),(6,3,6,0))
            self.assertEqual((last["FP"],last["FN"],last["W"]),(0,0,0))

    def test_public_input_labels_and_competing_views_are_unchanged(self):
        root = HERE/"results"/"virtual_classes_public"
        first = read(root/"flat.json")
        self.assertEqual(digest(root/"bound.json"),"b24d391ef07603a1becc45f44a2c5db341c9644fbc55b2e036d79ec2145a5ae3")
        last = read(root/"bound.json")
        for field in ("labels","source","script","commit"):
            self.assertEqual(first[field],last[field])
        self.assertEqual(first["results"]["whole"]["rows"],last["results"]["whole"]["rows"])
        result = last["results"]["regions"]
        counts = public.grade(result["rows"],last["labels"])
        self.assertEqual(counts,result["counts"])
        self.assertEqual((counts["warningExact"],counts["forbiddenExact"],counts["warningUnknown"]),(18,4,6))
        self.assertEqual((counts["missedWarning"],counts["unsafeUnknown"],counts["retained"]),(0,0,24))
        for line,row in first["results"]["regions"]["rows"].items():
            if row["status"]=="solved":
                self.assertEqual(result["rows"][line],row)
