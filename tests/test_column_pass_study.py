from unittest import TestCase

from evaluation.quality import column_pass_study as study, layers


class SQLColumnStudy(TestCase):
    def test_partial_heldout_is_retained(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (36, 36, 30))
        for model in study.MODELS:
            for group, split in result[model]["splits"].items():
                partial = group == "heldout" and model in ("card", "journal")
                self.assertEqual((split["regular"], split["guards"], split["tp"]), (4, 2, 2))
                self.assertEqual((split["exact"], split["unknown"], split["fp"], split["selected"]),
                                 (2, 2, 1, 5) if partial else (4, 0, 0, 4))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "fn", "guardFailures")))

    def test_catalog_reports_known_gaps(self):
        rows = {k: row for k, values in layers.entries().items() for row in values
                if row["report"] == "column_pass.md"}
        self.assertEqual({k: row["unknown"] for k, row in rows.items()},
                         {(201, "sql"): 2, (532, "sql"): 2, (212, "sql"): 0})
