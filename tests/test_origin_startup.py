"""Replay paired answers and cold import counts without timing thresholds."""
from unittest import TestCase

from evaluation.quality import origin_startup as study


class OriginStartup(TestCase):
    def test_same_reports_and_fewer_modules(self):
        results = study.observations()
        for platform, lanes in results.items():
            with self.subTest(platform=platform):
                self.assertEqual({k: (r["old"]["modules"], r["new"]["modules"])
                                  for k, r in lanes.items()},
                                 {"integer": (35, 29), "text": (43, 34), "builder": (43, 33)})

    def test_dependency_boundary(self):
        entry = study.json.loads((study.ROOT / "linux.json").read_bytes())
        for lane, rows in entry["rows"].items():
            mods = rows["new"][0]["modules"]
            self.assertIn("jstring.name_checks", mods)
            self.assertEqual("jstring.primitive_returns" in mods, lane == "text")
            for name in ("guarded_events", "text_choices", "predicates", "record_text"):
                self.assertNotIn("jstring." + name, mods)
