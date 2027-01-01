from collections import Counter
from unittest import TestCase

from evaluation.quality import inequalities_study as study


class Expressions(TestCase):
    def test_two_groups_one_drawing_per_language(self):
        rows = study.tasks()
        self.assertEqual(len(rows), 800)
        counts = Counter()
        for row in rows.values():
            marked = row["source"].encode()[row["start"]:row["end"]]
            self.assertTrue(marked.startswith(b"draw(") and marked.endswith(b")"))
            self.assertEqual(b"tone(" in marked, row["split"] == "heldout")
            self.assertTrue(all(len(form) == len(row["args"])+1 for form in row["options"]["forms"]))
            counts[row["language"], row["split"], row["expected"]] += 1
        self.assertEqual(Counter(counts.values()), {16: 40, 8: 20})
