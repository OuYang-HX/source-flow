"""Check the comparator independently of pending_only implementation availability."""
import unittest
from unittest.mock import patch

from evaluation.quality import pending_panels as panels


def projected(*args, pending_only=False, **kwargs):
    report = panels.review(*args, **kwargs)
    if pending_only:
        report.update(items=[row for row in report["items"] if row["needsReview"]],
                      pendingOnly=True)
    return report


class PendingPanelsTest(unittest.TestCase):
    def test_default_reference(self):
        actual = panels.run(projected)
        self.assertEqual(actual, {
            "cases": 264, "fullItems": 552, "pendingItems": 420,
            "emptyCases": 66, "splitCases": 198, "boundedPages": 462, "statsCases": 264,
            "baselineSha256": "b4cc9471c6fbe41e085b894f92e5115b5a6906c6370fcba4bb4683743be8fef2",
            "resultsSha256": "2c13ecc7bea4f8d4e591f40f5a2f51be75b0444136becafa0b85c2c4aa2ca4a7",
        })

    def test_detects_drift(self):
        for key, mutate in [
            ("report", lambda r, s: r["items"].reverse()),
            ("report", lambda r, s: r["items"].pop()),
            ("report", lambda r, s: r["items"][0].update(extra=True)),
            ("report", lambda r, s: r.pop("pendingOnly")),
            ("report", lambda r, s: r.update(pendingOnly=1)),
            ("report", lambda r, s: r["summary"].update(total=0)),
            ("stats", lambda r, s: s.update(extra=1)),
        ]:
            def corrupted(*args, **kwargs):
                result = projected(*args, **kwargs)
                if kwargs.get("pending_only"):
                    mutate(result, kwargs["stats"])
                return result

            with self.subTest(mutate=mutate), self.assertRaisesRegex(ValueError, key):
                panels._trial(corrupted, ("python", True, "syntax", "both"))

    def test_page_bytes(self):
        original = panels.context_pages

        def altered(report, **kwargs):
            pages = list(original(report, **kwargs))
            if report.get("pendingOnly"):
                pages[-1] += b" "
            return iter(pages)

        with patch.object(panels, "context_pages", altered), self.assertRaisesRegex(
                ValueError, "context bytes"):
            panels._trial(projected, ("python", True, "syntax", "both"))
