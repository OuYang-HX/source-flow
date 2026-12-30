import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import binding_cost as cost


class BindingCostTests(unittest.TestCase):
    def test_design(self):
        jobs = cost._jobs()
        self.assertEqual([len(j["queries"]) for j in jobs], [1, 8, 32, 1, 8, 32, 32])
        for job in jobs:
            queries = job["queries"]
            self.assertEqual(len({q[1] for q in queries}), len(queries))
            for file, start, end, fact, opts in queries:
                self.assertEqual(fact, "finite_assertions")
                self.assertEqual(opts["projection"], "constants")
                provider, = opts["providers"]
                name = job["files"][provider["file"]][provider["start"]:provider["end"]]
                self.assertTrue(job["files"][file][start:end].startswith(f"assert {name}."))
        self.assertEqual(len({q[4]["providers"][0]["file"] for q in queries}), 12)
        self.assertEqual(cost._PAIRS, {"ns": 12, "peakBytes": 4})
        rows = list(cost._schedule(["a", "b"]))
        self.assertEqual([(r["id"], r["arm"]) for r in rows[:6]],
                         [("a", "before"), ("a", "after"), ("b", "before"), ("b", "after"),
                          ("b", "after"), ("b", "before")])

    def test_small_same_root(self):
        root = Path(cost.__file__).resolve().parents[2]
        jobs = [cost._job(2, 1)]
        with TemporaryDirectory() as folder, patch.object(cost, "_jobs", return_value=jobs), \
                patch.object(cost, "_PAIRS", {"ns": 2, "peakBytes": 1}):
            path = Path(folder) / "run.json"
            cost.measure(path, root, root)
            engine = cost.engine_digest()
            result = cost.summarize(path, engine, engine)
            key = jobs[0]["id"]
            self.assertEqual(len(result["groups"][key]["ns"]["repeat"]["pairedRatios"]), 2)
            with self.assertRaises(ValueError):
                cost.summarize(path, "0" * 64, engine)
            original = path.read_bytes()
            for change in ("order", "sample", "truth", "digest", "work"):
                with self.subTest(change=change):
                    data = json.loads(original)
                    data.pop("checksum")
                    rows = data["trials"]
                    if change == "order":
                        rows.reverse()
                    elif change == "sample":
                        rows[0]["repeat"] = True
                    elif change == "truth":
                        data["outputs"][key][0]["reason"] = "unsupported"
                        for row in rows:
                            row["answers"] = cost._digest(data["outputs"][key])
                    elif change == "digest":
                        rows[-1]["answers"] = "f" * 64
                    else:
                        rows[0]["work"] = "0" * 64
                    data["checksum"] = cost._digest(data)
                    path.write_bytes(cost._compact(data))
                    with self.assertRaises(ValueError):
                        cost.summarize(path, engine, engine)
