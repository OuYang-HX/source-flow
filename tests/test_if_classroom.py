from copy import deepcopy
from unittest import TestCase

from evaluation.quality import if_classroom as study


class Classroom(TestCase):
    def test_replay_positions_unknowns_and_scoped_scores(self):
        result = study.observations()
        archive = study.read(study.ROOT / "observations.json")
        self.assertEqual(len(study.NAMES), 39)
        self.assertEqual(set(study.NAMES), set(archive["excluded"]) |
                         {r["name"] for r in archive["labels"].values()})
        self.assertEqual(len(archive["excluded"]), 17)
        for mode, unknown, pos, wrong in (("operands", 17, 7, 0), ("conditions", 14, 6, 2)):
            data = result[mode]["total"]
            self.assertEqual((data["inputs"], data["located"], data["selected"]), (22, 19, 19))
            self.assertEqual((data["tp"], data["tn"], data["fp"], data["fn"]), (9, 3, 10, 0))
            self.assertEqual((data["unknown"], data["unknownPositive"], data["positiveOnNegative"]),
                             (unknown, pos, wrong))
            self.assertEqual((result[mode]["calibration"]["inputs"], result[mode]["heldout"]["inputs"]), (15, 7))
        partial = deepcopy(archive["answers"])
        partial.pop(next(iter(partial)))
        with self.assertRaisesRegex(ValueError, "missing data"):
            study.score(archive["labels"], partial)

    def test_classification_uses_domains_instead_of_source_order(self):
        example = b"""<riflspec><interfacespec>
          <assignable handle="c"><source><parameter class="P" method="draw(int,int)" parameter="1"/></source>
          <sink><returnvalue class="P" method="draw(int,int)"/></sink></assignable>
          <assignable handle="x"><source><parameter class="P" method="draw(int,int)" parameter="2"/></source>
          </assignable></interfacespec><flowrelation><flow from="A" to="B"/></flowrelation>
          <domainassignment><assign handle="x" domain="B"/><assign handle="c" domain="A"/></domainassignment>
          </riflspec>"""
        self.assertEqual(study.spec(example)["inputMask"], 2)
        self.assertIsNone(study.spec(example.replace(b"<returnvalue", b"<field")))
        self.assertEqual(study.split("Light-secure"), study.split("Light-Insecure"))
