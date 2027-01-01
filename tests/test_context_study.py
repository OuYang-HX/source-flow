"""Rebuild the score and all declaration paths without running the examples."""
from unittest import TestCase

from evaluation.quality import context_study as study, layers


class ContextStudy(TestCase):
    def test_three_questions(self):
        data = study.observations()
        scan = data["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (336, 336, 812))
        for name, count in (("entry", 40), ("shared-target", 40), ("reentry", 32)):
            total = data[name]["total"]
            self.assertEqual((total["exact"], total["tp"], total["tn"], total["guards"]),
                             (2 * count, count, count, count))
            self.assertEqual((total["fp"], total["fn"], total["guardFailures"], total["unknown"]),
                             (0, 0, 0, 0))
            for split in data[name]["splits"].values():
                self.assertEqual((split["exact"], split["guards"]), (count, count // 2))

    def test_no_implicit_extension_to_other_languages(self):
        data = layers.entries()
        entries = {key for key, rows in data.items() if any(r["report"] == "context.md" for r in rows)}
        self.assertEqual(len(entries), 28)
        self.assertFalse({(1265, "cpp"), (1265, "c")} & entries)
        self.assertFalse(any(lang == "sql" for _, lang in entries))
