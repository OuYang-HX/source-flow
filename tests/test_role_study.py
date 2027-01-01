"""Offline evidence replay with distinct order, variable and count predicates."""
import unittest

from evaluation.quality import layers, role_study as study


class RoleStudy(unittest.TestCase):
    def test_inventory_and_counts(self):
        data = study.observations()
        scan = data["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["unlabelled"]), (160, 160, 2))
        for topic, n, positive, guards in (("count", 32, 16, 8), ("order", 96, 36, 24),
                                          ("replacement", 96, 24, 24)):
            total = data[topic]["total"]
            self.assertEqual((total["regular"], total["exact"], total["guards"]), (n, n, guards))
            self.assertEqual((total["tp"], total["tn"], total["selected"]), (positive, n - positive,
                                                                             positive + guards))
            self.assertEqual((total["fp"], total["fn"], total["guardFailures"]), (0, 0, 0))
            for split in data[topic]["splits"].values():
                self.assertEqual((split["exact"], split["tp"]), (n // 2, positive // 2))

    def test_only_registered_roles_enter_the_catalog(self):
        extended = {key for key, rows in layers.entries().items() if any(row["report"] == "role.md" for row in rows)}
        self.assertEqual(extended, {(685, "c"), (685, "cpp")} | {
            (683, k) for k in ("cpp", "javascript", "typescript", "tsx", "arkts", "python")})

    def test_count_labels_and_explicit_boundaries(self):
        for c in study.count_cases.cases():
            token = c["source"].encode()[c["start"]:c["end"]]
            self.assertTrue(token.endswith(b")"))
            self.assertEqual(token.split(b"(")[0], c["source"].encode()[slice(*c["target"])])
            if c["group"] == "regular":
                delta = c["arguments"] - c["parameters"]
                self.assertEqual(c["expected"], "fewer" if delta < 0 else "more" if delta > 0 else "equal")
