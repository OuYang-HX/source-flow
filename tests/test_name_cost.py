"""Small drawing only. No performance thresholds."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import name_cost as study


class NameCostTests(TestCase):
    def test_offline_replay_and_changed_evidence(self):
        with TemporaryDirectory() as temp, patch.object(study, "_SIZES", {"small": 40}), \
                patch.object(study, "_PAIRS", 2):
            output = Path(temp) / "run"
            report = study.session(output)
            with self.assertRaises(FileExistsError):
                study.session(output)
            with patch.object(study, "_sample", side_effect=AssertionError):
                self.assertEqual(study.summary(output), report)
            for arm in ("default", "by-name"):
                result = report["small"][arm]
                self.assertEqual(result["reason"], "solved")
                self.assertEqual(set(result["median_ns"]), {"view_ns", "first_ns", "repeat_ns"})
                self.assertIn("peak_bytes", result)
            path = output / "small.json.gz"
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                data = json.load(stream)
            self.assertEqual([pair[0]["arm"] for pair in data["pairs"]], ["default", "by-name", "default"])
            for pair in data["pairs"]:
                for row in pair:
                    if row["arm"] == "by-name":
                        for key in ("first", "repeat"):
                            row[key]["answer"]["facts"]["argument_sources"]["assumptions"].append("extra")
            with gzip.open(path, "wt", encoding="utf-8") as stream:
                json.dump(data, stream)
            with self.assertRaisesRegex(ValueError, "different decisions"):
                study.summary(output)

    def test_preserve_first_pair_on_wrong_literal_site(self):
        sample = study._sample

        def shifted(files, arm, memory):
            row = sample(files, arm, memory)
            graph = row["first"]["answer"]["facts"]["argument_sources"]
            literal = next(n for n in graph["nodes"] if n["kind"] == "literal")
            literal["site"]["byteOffset"]["start"] += 1
            row["repeat"] = deepcopy(row["first"])
            return row

        with TemporaryDirectory() as temp, patch.object(study, "_sample", shifted):
            output = Path(temp) / "run"
            with self.assertRaisesRegex(ValueError, "wrong caller"):
                study.session(output)
            with gzip.open(output / "small.json.gz", "rt", encoding="utf-8") as stream:
                pairs = json.load(stream)["pairs"]
            self.assertEqual([len(pair) for pair in pairs], [2])
