"""Recorded two-platform timings must remain paired with identical answers."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.quality import acceptance_batch as bench


class AcceptanceBatchTests(TestCase):
    def test_recorded_digests_and_four_paths(self):
        results = bench.observations()
        self.assertEqual(set(results), {"linux", "windows"})
        for rows in results.values():
            self.assertEqual(rows.keys(), bench.workloads().keys())
            self.assertTrue(all(old > 0 and new > 0 for old, new in rows.values()))

    def test_changed_output_rejected(self):
        with TemporaryDirectory() as folder:
            for f in bench.ROOT.glob("*.json"):
                doc = json.loads(f.read_bytes())
                if f.name == "windows-after.json":
                    doc["answers"]["paired"] = "0" * 64
                (Path(folder) / f.name).write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different decisions"):
                bench.observations(Path(folder))
