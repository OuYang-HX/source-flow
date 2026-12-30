"""Replay immutable method scores, both assertion modes and the previous comparisons."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import assertion_study as study, assertion_cost as cost, catalog, graph_study, scaling
from evaluation.quality.replay import _json
from evaluation.quality.scaling import digest, read

ROOT = study.ROOT
RECEIPT = "d0171850df5e0c38012d1f579794c385dbfef35b4ec413a810cfd58c1751a531"


class AssertionRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read(ROOT / "verification41.json")
        cls.cells, cls.result = study.evidence()

    def test_source_provenance(self):
        self.assertEqual(digest(ROOT / "verification41.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2905, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(self.receipt["engineTree"], "53f4d39a6d2896cbd2912c034e23991819641ced")
        for name, sha in self.receipt["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), sha, name)

    def test_first_public_scores(self):
        self.assertEqual(self.result, read(ROOT / "observations.json"))
        self.assertEqual(self.result["previousIdenticalFiles"], 82)
        self.assertEqual(sum(self.result["diagnostics"].values()), 86)
        packet, grades = study._public(ROOT)
        self.assertEqual(len(packet["anchors"]), 34)
        first, last = grades[study.BEFORE], grades[study.AFTER]
        self.assertEqual(first["sites"], {"unknown": 98})
        self.assertEqual(last["sites"], {"unknown": 86, "exclude": 6, "retain": 6})
        self.assertEqual(last["methodsWithUnknown"], 82)
        self.assertEqual(last["unused"], {"methods": 72, "sites": 0})
        self.assertEqual(last["direct"], last["fallback"])
        self.assertEqual(len(last["direct"]["byVariant"]), 17)
        self.assertEqual(len(last["direct"]["byFamily"]), 2)
        for group, tp, fp, left in [(last["direct"], 34, 60, 54),
                                    (last["split"]["calibration"], 10, 18, 16),
                                    (last["split"]["held"], 24, 42, 38)]:
            for key, n in (("baseline", fp), ("combined", left)):
                matrix = group["overall"][key]
                self.assertEqual((matrix["tp"], matrix["fp"], matrix["fn"]), (tp, n, 0))
        self.assertEqual(first["direct"]["overall"]["combined"], last["direct"]["overall"]["baseline"])

    def test_independent_outcome_rows(self):
        for lang in ("java", "python"):
            board = self.result["boards"]["independent"][lang]
            self.assertEqual(board["syntax"], dict(positions=37, selected=21, other=16, missed=0))
            for fact in (study.BEFORE, study.AFTER):
                self.assertEqual(board["stats"][fact], dict(exact=21, inputs=146, modes=292, correctModes=292))
                self.assertEqual(self.result["boards"]["demo"][lang]["stats"][fact]["exact"], 3)
            c = self.result["conditionalCounts"][lang]
            self.assertEqual((c["correctPositive"], c["correctNegative"], c["negativeRetained"]), (7, 14, 14))

    def test_inconsistent_modes_and_provenance(self):
        packet = read(ROOT / "independent-java.json")
        case = study.condition_cases.frozen()[0]
        key = case["id"]
        loc = packet["anchors"][key]
        site = loc["assertions"].index([case["start"], case["end"]])
        row = packet[study.AFTER][key][site]
        for what in ("row", "count", "file", "mode", "span", "summary"):
            record = deepcopy(row)
            f = record["answer"]["facts"][study.AFTER]
            if what == "row":
                f["enabled"]["rows"]["stopped"].append(0)
            elif what == "count":
                f["enabled"]["counts"]["passed"] += 1
            elif what == "file":
                record["answer"]["file"] = "other.java"
            elif what == "mode":
                f["disabled"]["verdict"] = "always-stop"
            elif what == "span":
                f["byteOffset"]["start"] += 1
            else:
                f["enabled"]["reached"] += 1
            with self.assertRaises(ValueError, msg=what):
                study.grade(case, record, study.AFTER, loc["file"])
        modified = deepcopy(case)
        modified["outcomes"][0]["enabled"] = "skip"
        self.assertEqual(study.grade(modified, row, study.AFTER, loc["file"])[0], "wrong")

    def test_catalog_keeps_the_old_denominators(self):
        previous, old = catalog.assemble(study.prior.ROOT)
        current, facts = catalog.assemble(ROOT)
        changes = [(r["cwe"], lang, q[lang], r[lang]) for q, r in zip(previous, current, strict=True)
                   for lang in catalog.GRAMMARS if r[lang] != q[lang]]
        self.assertCountEqual(changes, [(617, "java", "open", "juliet"), (617, "python", "open", "fact")])
        self.assertEqual({k: v for k, v in facts.items() if k in old}, old)
        self.assertEqual({k: v for k, v in facts.items() if k not in old}, {(617, "python"): self.cells[0]})
        self.assertEqual(catalog.export(current), (ROOT / "overview.csv").read_bytes())
        census = catalog.summarize(current)
        self.assertEqual(census["codes"], dict(open=765, scored=7, syntax=79, fact=106))
        self.assertEqual(census["cells"], dict(open=8959, juliet=7, pair=666, fact=632, outside=263))
        for key, value in census.items():
            self.assertEqual(read(ROOT / "census.json")[key], value)
        for lang in ("java", "python"):
            record = catalog.lookup(617, lang, ROOT)
            self.assertEqual(record["status"], "open")
            self.assertEqual(len(record["rules"]), 2)
            self.assertEqual(record["exerciseStatus"], "juliet" if lang == "java" else "fact")
        self.assertEqual(catalog.lookup(617, "java", ROOT)["publicScore"], study.public_entry())
        self.assertNotIn("publicScore", catalog.lookup(617, "python", ROOT))

    def test_reject_tampered_supplement(self):
        with TemporaryDirectory() as folder:
            target = Path(folder)
            path = target / "coverage.json"
            (target / "facts.csv").write_bytes((ROOT / "facts.csv").read_bytes())
            for edit in ("missing", "duplicate", "count", "key"):
                meta = read(ROOT / path.name)
                scores = meta["publicScores"]
                if edit == "missing":
                    scores.clear()
                elif edit == "duplicate":
                    scores.append(scores[0])
                elif edit == "count":
                    scores[0]["results"]["combined"]["tp"] += 1
                else:
                    scores[0]["cwe"] = 618
                path.write_bytes(_json(meta))
                with self.assertRaises(ValueError, msg=edit):
                    catalog.assemble(target)

    def test_protected_results(self):
        diff = read(ROOT / "prior41.json")
        self.assertEqual((diff["before"], diff["after"]), (graph_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for tag, earlier in (("39", study.prior), ("40", graph_study)):
            for name, sha in self.receipt["protected"][tag].items():
                if name == "summary.json":
                    original = read(earlier.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(earlier.ROOT / name), sha)

    def test_all_paired_timings(self):
        self.assertEqual(scaling.benchmark_times([read(ROOT / ("pr41-" + s + ".json")) for s in "abcdefgh"]),
                         self.receipt["pr"])
        for key, name in (("lessonJava", "public"), ("boardJava", "independent-java"),
                          ("boardPython", "independent-python")):
            packet = read(ROOT / (name + ".json"))
            self.assertEqual(tuple(cost._hash(packet[f]) for f in ("anchors", *cost.FACTS)), cost.SNAPSHOTS[key])
        for host, result in read(ROOT / "timings.json").items():
            self.assertEqual(cost.summarize(ROOT / (host + ".json")), result)
            for key, item in result.items():
                self.assertEqual(item["pairs"], 24)
                self.assertEqual(item["comparable"], key != "lessonJava")
                for mode in ("coldNs", "repeatNs"):
                    self.assertEqual(item[mode]["medianPairedAfterOverBefore"] is None, key == "lessonJava")
