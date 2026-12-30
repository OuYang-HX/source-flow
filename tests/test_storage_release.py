"""Independently replay the locked split, initial observations and costs."""
from collections import Counter
from hashlib import sha256
import json
import math
import statistics
import unittest

from evaluation.quality import (benchmark, catalog, equivalent, evidence, int_summaries, integer_crosscheck,
                                integer_replay, review_cost, review_variance, storage, storage_evidence,
                                storage_oracle as oracle)
from evaluation.quality.replay import _json

ROOT = evidence.ROOT / "results" / "storage"


def read(name):
    return json.loads((ROOT / (name+".json")).read_bytes())


def pretty(value):
    return json.dumps(value, sort_keys=True, indent=2).encode()


class StorageRelease(unittest.TestCase):
    def test_all_files_and_platforms(self):
        lock = storage.registration()
        receipt = read("verification22")
        self.assertEqual((receipt["engineCommit"], receipt["tree"], receipt["currentEngineSha256"]),
                         (lock["commit"], lock["candidate"]["tree"], lock["candidate"]["engine"]))
        self.assertEqual((receipt["testsRun"], receipt["skipped"]), (1832, 0))
        self.assertEqual(Counter(r["os"] for r in receipt["platforms"]), {"Windows": 1, "Linux": 2})
        files = receipt["files"] | receipt["sameFiles"]
        self.assertEqual(len(receipt["sameFiles"]), 17)
        self.assertEqual(set(files) | {"verification22.json"},
                         {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()})
        for name, digest in files.items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(), digest, name)
        for path, engine, count in ((ROOT, receipt["currentEngineSha256"], 12),
                                    (ROOT/"baseline-0.21", oracle.BASELINE, 6)):
            version, hashes = equivalent._read(path)
            self.assertEqual((version, len(hashes)), (engine, count))

    def test_previous_observations(self):
        previous = read("../routes/unchanged21")
        unchanged = read("unchanged22")
        self.assertEqual((unchanged["before"], unchanged["after"], unchanged["files"]),
                         (previous["after"], read("summary")["engineSha256"], 189))
        for panel, old in dict(previous["evidence"], routes=read("../routes/summary")["evidence"]).items():
            new = unchanged["evidence"][panel]
            self.assertEqual(new.keys(), old.keys())
            delta = unchanged["normalized"].get(panel, {})
            self.assertEqual(delta.keys(), {k for k, v in old.items() if new[k] != v})
            for key, step in delta.items():
                self.assertEqual(step["before"], old[key])
                self.assertTrue(step["fields"])

    def test_initial_unblinding_and_all_development_iterations(self):
        lock = storage.registration()
        splits = oracle._partition(bytes.fromhex(lock["drawHex"]))
        self.assertEqual({k: len(v[0]) for k, v in splits.items()}, dict(development=219, holdout=73))
        for name, (queries, labels) in splits.items():
            reference = read("baseline-0.21/"+name)
            prior = oracle.score(queries, labels, reference, name)
            self.assertEqual(prior, read("baseline-0.21/"+name+"-score"))
            new = read(name)
            self.assertEqual(oracle.score(queries, labels, new, name), read(name+"-score"))
            paired = oracle.score(queries, labels, new, name, comparison=reference)
            self.assertEqual(paired, read(name+"-paired"))
            self.assertEqual(paired["gradesSha256"], lock["initial"][name])
            for key in ("state/all", "constraints/all"):
                self.assertEqual(paired["transitions"][key]["exact -> exact"], prior["counts"][key]["exact"])
        query, labels = splits["development"]
        series = read("first")["development"]
        self.assertEqual(sorted(series), list("234567"))
        for version, item in series.items():
            packet = read("development")
            for key, row in item["changes"].items():
                packet["rows"][int(key)] = row
            packet.update(item["headers"])
            self.assertEqual(sha256(pretty(packet)).hexdigest(), item["sha256"], version)
            old = read("baseline-0.21/development")
            grades = oracle.score(query, labels, packet, "development", comparison=old)
            self.assertEqual(grades["gradesSha256"], item["graded"])
            for k in ("state", "constraints"):
                self.assertEqual(grades["counts"][k+"/all"], item[k])
        self.assertEqual(series["2"]["constraints"]["unreached-claim"], 1)
        self.assertEqual(series["6"]["changes"], {})
        self.assertEqual(read("summary")["panels"]["holdout"]["state"]["exact"], 51)

    def test_companion_inputs_and_initial_responses(self):
        initial = read("first")
        for name in ("int_summaries", "completion_order"):
            packet = read(name)
            if name == "int_summaries":
                for row in packet["rows"]:
                    if "fact" in row:
                        row["repeat"] = row["fact"]
            packet.update(initial[name]["headers"])
            raw = int_summaries.encode(packet) if name == "int_summaries" else pretty(packet)
            self.assertEqual(sha256(raw).hexdigest(), initial[name]["sha256"])
        self.assertEqual(sha256(pretty(read("completion-exploration"))).hexdigest(), initial["explorationSha256"])
        old = read("baseline-0.20/int_summaries")
        self.assertEqual(int_summaries.score(int_summaries.freeze()[1], old)["outcomes"],
                         {"correct": 55, "unresolved": 61, "outside-comparison": 53})
        first = read("cross-first")
        self.assertEqual(sha256(_json(first)).hexdigest(), initial["crossSha256"])
        _, labels = integer_crosscheck.cases()
        self.assertEqual(first["score"], integer_crosscheck.score(labels, first["rows"]))
        self.assertEqual(first["score"]["total"], {"exact": 1764, "incomplete": 1536})
        for path in ("", "baseline-0.21/"):
            result = integer_crosscheck.score(labels, read(path+"cross"))
            self.assertEqual(result, read(path+"summary")["panels"]["cross"])

    def test_matrix_requires_both_directions(self):
        rows, stats = storage_evidence.extend(ROOT)
        self.assertEqual((len(rows), stats["distinctSelections"]), (16, 128))
        self.assertEqual(stats["transport"]["totals"],
                         dict(inputs=128, complete=128, candidates=868, required=381, reached=381, unlabelled=487))
        _, previous = catalog.assemble(ROOT.parent/"routes")
        table, current = catalog.assemble(ROOT)
        self.assertEqual(current, dict(previous) | {(r["cwe"], r["language"]): r for r in rows})
        self.assertEqual(catalog.export(table), (ROOT/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"], dict(syntax=79, fact=58, scored=6, open=814))

    def test_same_inputs_and_paired_transitions(self):
        receipt, pair = read("verification22"), read("integer-paired")
        engine = receipt["currentEngineSha256"]
        self.assertEqual(pair["standard"], dict(integer_replay.FROZEN, engineSha256=engine,
                                                ledgerSha256=integer_replay.BASE))
        self.assertEqual(pair["candidate"], dict(pair["standard"], ledgerSha256=pair["candidate"]["ledgerSha256"]))
        self.assertEqual((len(receipt["runs"]), len(receipt["integerRuns"])), (3, 3))
        for old, new in zip(receipt["runs"], receipt["integerRuns"], strict=True):
            self.assertEqual(old["trace"], pair["standard"])
            self.assertEqual(old["recount"], read("../routes/verification21")["runs"][0]["recount"])
            self.assertEqual(new["trace"], pair["candidate"])
            for k in ("paired.json", "coverage.csv"):
                self.assertEqual(new["hashes"][k], receipt["files"]["integer-"+k])
        for panel in pair["profiles"].values():
            old, new = panel["before"], panel["after"]
            self.assertEqual(old["baseline"], new["baseline"])
            transitions = Counter()
            for entry in panel["byCwe"].values():
                transitions.update(entry)
            self.assertEqual(transitions, panel["total"])
            changes = Counter()
            for _, _, label, raw, left, right, point_l, point_r in panel["changes"]:
                self.assertTrue(0 <= point_l <= left <= raw and 0 <= point_r <= right <= raw)
                self.assertNotEqual((left, point_l), (right, point_r))
                if bool(left) != bool(right):
                    changes[("positive" if label == "bad" else "negative") +
                            ("/removed" if left else "/added")] += 1
            for sign, key in (("positive", "tp"), ("negative", "fp")):
                for side, record in (("removed", old), ("added", new)):
                    shift = sign+"/"+side
                    self.assertEqual(changes[shift], transitions[shift])
                    self.assertEqual(record["combined"][key], transitions[sign+"/retained"]+transitions[shift])

    def test_latency_including_slow_observations(self):
        receipt = read("verification22")
        samples = [read("timing-storageengine-pin-"+k) for k in "abcdefgh"]
        for row in samples:
            self.assertEqual(benchmark.stats(row["samples"]), row["stats"])
        for section, subset in (("initialTiming", samples[:2]), ("timing", samples)):
            for name, modes in receipt[section].items():
                for mode, groups in modes.items():
                    for side, record in groups.items():
                        col = int(mode == "repeat")
                        x = sorted(t[name][col] for p in subset for t in p["samples"][side])
                        n = len(x)
                        self.assertEqual(record, dict(samples=n, medianMs=round(statistics.median(x), 3),
                                                      p95Ms=round(x[math.ceil(.95*n)-1], 3)))
        for module, names, key in ((review_cost, ("review-storageengine", "review-storageengine-extra"), "review"),
                                   (review_variance, ("variance22-4", "variance22-6"), "followup")):
            pairs = []
            for name in names:
                packet = read(name)
                self.assertEqual(module.summarize(packet["pairs"]), packet["stats"])
                pairs.extend(packet["pairs"])
            self.assertEqual(module.summarize(pairs), receipt[key])
        for row in receipt["followup"]:
            base = next(old for old in receipt["review"] if row["case"] == old["case"])
            self.assertEqual(base["evidence"], row["evidence"])
