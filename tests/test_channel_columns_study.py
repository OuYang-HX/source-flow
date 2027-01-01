from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import channel_columns_study as study, layers, record_panel


class SQLColumnPermissions(TestCase):
    def test_positional_permissions(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (36, 36, 23))
        for model in study.MODELS:
            for split in result[model]["splits"].values():
                self.assertEqual((split["regular"], split["guards"], split["tp"]), (4, 2, 2))
                self.assertEqual((split["exact"], split["tn"], split["selected"]), (4, 2, 4))
                self.assertFalse(sum(split[k] for k in ("missing", "wrong", "unknown", "fp", "fn", "guardFailures")))
        self.assertEqual({k for k, values in layers.entries().items()
                          if any(x["report"] == "channel_columns.md" for x in values)},
                         {(213, "sql"), (497, "sql"), (1295, "sql")})

    def test_older_evidence_preserved(self):
        old, new = study.recheck()
        for report, expected in ((old, [20, 4, 2, 26]), (new, [24, 0, 0, 24])):
            groups = [report[k]["total"] for k in study.previous.MODELS]
            self.assertEqual([sum(x[k] for x in groups) for k in ("exact", "unknown", "fp", "selected")], expected)
            self.assertFalse(sum(x[k] for x in groups for k in ("missing", "fn", "wrong", "guardFailures")))

    def test_reuse_fails_on_input_or_rule_drift(self):
        mod = study.previous
        with patch.object(record_panel.positions, "collect", side_effect=AssertionError):
            for what in ("source", "rules", "contract"):
                rows, rules = mod.tasks(), mod.RULES.copy()
                c = next(iter(rows.values()))
                if what == "source":
                    c["source"] += "\n"
                elif what == "rules":
                    rules[mod.RULE] = "term"
                else:
                    c["options"]["inputMask"] ^= 2
                with self.assertRaisesRegex(ValueError, "different panel"):
                    record_panel.collect(rows, mod.population(rows), rules, mod.QUEUE, reuse=(mod, mod.population))
