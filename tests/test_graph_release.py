"""Replay the graph archive, check limits and reject partial or forged summaries."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import unittest

from evaluation.quality import graph_study as study, scaling, transfer_study as previous
from evaluation.quality.replay import _json

ROOT = study.ROOT
RECEIPT = "1fbf0e4f25862dc40c04c95e4545b5ba8d2db330ba6a4eef26b5e0d4d1d5176f"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class GraphRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification40")
        cls.result = study.evidence()

    def test_registration_and_provenance(self):
        self.assertEqual(scaling.digest(ROOT / "verification40.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2877, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(self.receipt["engineTree"], "931e1eb6491b5b0c95b771ffb1b236702d437ff4")
        for name, sha in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), sha, name)

    def test_first_and_previous_answers(self):
        self.assertEqual(self.result, read("observations"))
        self.assertEqual(self.result["counts"], {"score/input_transfer/correct": 60,
                          "score/transfer_graph/correct": 60, "guard/input_transfer/unsupported": 10,
                          "guard/transfer_graph/unsupported": 10})
        self.assertEqual(self.result["syntax"], dict(positions=820, selected=140, missed=0, unassigned=680))
        self.assertEqual(self.result["previous"], dict(solved=130, unsupported=30, routes=180))
        self.assertEqual(self.result["structure"], dict(routes=260, nodes=530, edges=560,
                         sameOrderAndSteps=60, differentOrderOrSteps=0, mixed=50, **{"no-copy": 10}))
        self.assertEqual(len(self.result["byLanguage"]), 10)
        for counts in self.result["byLanguage"].values():
            self.assertEqual(counts["score/transfer_graph/correct"], 6)
            self.assertEqual(counts["guard/transfer_graph/unsupported"], 1)

    def test_no_credit_for_damaged_graphs(self):
        c = study.cases.frozen()[0]
        original = read("first")[c["id"]][study.DAG]
        for edit in ("cycle", "extra", "missing", "forged", "summary", "badId", "partial"):
            row = deepcopy(original)
            f = row["answer"]["facts"][study.DAG]
            if edit == "cycle":
                f["nodes"][0]["choices"][0]["to"] = 0
            elif edit == "extra":
                f["nodes"].append({"id": len(f["nodes"]), "relation": "entry", "origin": {}})
            elif edit == "missing":
                f["nodes"][0]["choices"].clear()
            elif edit == "forged":
                f["nodes"][0]["choices"][0]["steps"][0]["call"]["byteOffset"]["start"] += 1
            elif edit == "summary":
                f["pathCount"] = "1"
            elif edit == "badId":
                f["nodes"][0]["id"] = False
            else:
                f.update(complete=False, comparison="unknown", reasons=["stop"], status="exhausted")
                row.update(reason="exhausted", diagnostics=["stop"])
            self.assertIn(study.grade(c, row, study.DAG)[0], {"invalid", "locationError"}, edit)

    def test_no_change_to_prior_catalog(self):
        self.assertEqual(scaling.digest(ROOT / "prior40.json"),
                         self.receipt["matchingHashes"]["prior40-graphengine"])
        diff = read("prior40")
        self.assertEqual((diff["before"], diff["after"]), (previous.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertEqual(diff["files"], 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for name, sha in self.receipt["protected"].items():
            if name == "summary.json":
                original = scaling.read(previous.ROOT / name)
                original["engineSha256"] = study.ENGINE
                self.assertEqual(sha256(_json(original)).hexdigest(), sha)
            else:
                self.assertEqual(scaling.digest(previous.ROOT / name), sha)

    def test_all_costs_and_answer_sizes(self):
        result = study.timings()
        self.assertEqual(result, read("timings"))
        for host in result["timings"].values():
            labels = Counter()
            for group in host["groups"]:
                selected = [(key, item) for key, item in group["costs"].items() if key.startswith("first/")]
                (key, item), = selected
                self.assertEqual(item["n"], 16)
                labels[key] += 1
            self.assertEqual(labels, {"first/solved/solved": 12, "first/exhausted/solved": 6,
                                      "first/exhausted/exhausted": 6})
        sizes = result["sizes"]
        self.assertEqual([sizes["3/2/0/" + k]["bytes"] for k in "AB"], [9240, 2267])
        self.assertEqual(sizes["6/3/0/B"]["pathCount"], "729")
        self.assertEqual((sizes["6/3/0/B"]["nodes"], sizes["6/3/0/B"]["edges"]), (7, 18))
        self.assertEqual(scaling.benchmark_times([read("pr40-" + s) for s in "abcdefgh"]), self.receipt["pr"])
