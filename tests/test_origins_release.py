"""Public replay artifacts, historical answers, and the unchanged operating point."""
from collections import Counter
from hashlib import sha256
import json
import math
import statistics
import unittest

from evaluation.quality import (benchmark, catalog, equivalent, evidence, origin_evidence, origins,
                                replay_compare)
from evaluation.quality.replay import _json

ROOT = evidence.ROOT / "results" / "origins"


def read(key):
    return json.loads((ROOT / (key+".json")).read_bytes())


def digest(name):
    return sha256((ROOT/name).read_bytes()).hexdigest()


class OriginsRelease(unittest.TestCase):
    def test_prior_protocols_and_cross_platform_record(self):
        receipt = read("verification20")
        self.assertEqual(receipt["testsRun"], 1685)
        self.assertEqual(receipt["skipped"], 0)
        self.assertEqual(Counter(row["os"] for row in receipt["platforms"]), {"Linux": 2, "Windows": 1})
        for k, h in (receipt["sameFiles"] | receipt["files"]).items():
            self.assertEqual(digest(k), h, k)
        for part, engine, count in (("", receipt["currentEngineSha256"], 9),
                                    ("baseline-0.19", origins.size.BASE, 5),
                                    ("baseline-0.18", origins.origins.BASELINE, 1)):
            root = ROOT/part
            summary = json.loads((root/"summary.json").read_bytes())
            self.assertEqual(summary["lock"], origins.manifest())
            version, files = equivalent._read(root)
            self.assertEqual((version, len(files)), (engine, count))
        result = read("unchanged20")
        self.assertEqual((result["before"], result["after"], result["files"]),
                         (origins.size.BASE, receipt["currentEngineSha256"], 167))
        # The older inventory is still a frozen, independently verified record.
        self.assertEqual({k: result["evidence"][k] for k in equivalent.PANELS},
                         read("../selected/unchanged19")["evidence"])
        for name, step in result["normalized"]["selected"].items():
            self.assertEqual(digest("../selected/"+name), step["before"])
            _, fields = replay_compare._normalize(ROOT.parent/"selected", name, result["before"])
            self.assertEqual(step["fields"], fields)

    def test_statement_access_and_object_size_denominators(self):
        base = read("baseline-0.19/summary")["panels"]
        live = read("summary")["panels"]
        self.assertEqual(base["java_access"]["outcomes"], {"matched": 124, "overclaim": 88, "protected": 3})
        self.assertEqual(live["java_access"]["outcomes"], {"matched": 124, "protected": 91})
        self.assertEqual(base["size_measure"]["score"]["comparison"], {"matched-values": 12, "unresolved": 174})
        self.assertEqual(live["size_measure"]["score"]["comparison"], {"correct": 186})
        self.assertEqual(live["size_measure"]["score"]["outcomes"], {"correct": 400})
        self.assertEqual(live["size_measure"]["access"], {"public": 388, "typedControl": 12})
        self.assertEqual(live["return_origins"]["totals"], {"unique": 26, "alternatives": 8, "protected": 17})
        self.assertEqual((live["return_origins"]["equivalent"], live["return_origins"]["unchanged"]), (7, 8))

    def test_initial_responses_and_unscored_calls_are_preserved(self):
        for name, spec in read("first").items():
            if "reuse" in spec:
                packet = json.loads((ROOT/spec["reuse"]).read_bytes())
                if spec["replace"]:
                    packet.update(spec["replace"])
            else:
                packet = json.loads((ROOT/"first"/spec["independent"]).read_bytes())
            self.assertEqual(sha256(_json(packet)).hexdigest(), spec["sha256"], name)
        first, final = read("first/call_binding"), read("call_binding")
        self.assertEqual(first["outcomes"], final["outcomes"])
        differences = [(a["outcome"], b["outcome"]) for a, b in zip(first["rows"], final["rows"], strict=True)
                       if a != b]
        self.assertEqual(differences, [("protected", "protected")]*9)
        self.assertEqual(origins.targets._summary(read("call_binding_targets")),
                         {"conditional": 19, "protected": 32})
        counts = read("public-call_binding")["counts"]
        self.assertEqual(counts, read("first/public-call_binding")["counts"])
        self.assertEqual((counts["label/conditional"], counts["label/unknown"]), (6, 20))
        self.assertEqual(counts.get("call/unlabelled/incompatible", 0), 0)
        self.assertEqual(counts["call/unlabelled/unknown"], 76)
        self.assertEqual(len(read("public-targets")), 110)

    def test_new_cells_have_both_directions_and_exclude_other_questions(self):
        rows, info = origin_evidence.extend(ROOT)
        self.assertEqual(info["distinctSelections"], 98)
        self.assertEqual(sum(info["excluded"].values()), 302)
        self.assertEqual(len(rows), 2)
        _, previous = catalog.assemble(ROOT.parent/"selected")
        table, current = catalog.assemble(ROOT)
        self.assertEqual(current, dict(previous) | {(r["cwe"], r["language"]): r for r in rows})
        self.assertEqual(catalog.export(table), (ROOT/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"], dict(syntax=79, fact=45, scored=6, open=827))
        for lang in ("c", "cpp"):
            self.assertEqual(info["stats"][lang]["correctPositive"], 28)
            self.assertEqual(info["stats"][lang]["correctNegative"], 21)
            self.assertEqual(current[467, lang]["negativeRetained"], 21)
            self.assertEqual(catalog.lookup(469, lang, ROOT)["exerciseStatus"], "open")

    def test_latency_includes_first_runs_and_both_processors(self):
        runs = [read("timing-originengine-pin-"+letter) for letter in "abcdefgh"]
        for run in runs:
            self.assertEqual(benchmark.stats(run["samples"]), run["stats"])
        for group, records in (("first48", runs[:2]), ("cpu4", runs[:4]), ("cpu6", runs[4:]), ("combined", runs)):
            for name, modes in read("latency")[group].items():
                for mode, keys in modes.items():
                    for key, measured in keys.items():
                        col = int(mode == "repeat")
                        values = sorted(row[name][col] for v in records for row in v["samples"][key])
                        self.assertEqual(measured["samples"], len(records)*24)
                        self.assertEqual(measured["medianMs"], round(statistics.median(values), 3))
                        self.assertEqual(measured["p95Ms"], round(values[math.ceil(.95*len(values))-1], 3))

    def test_replayed_standard_benchmark_is_not_a_new_gain(self):
        receipt = read("verification20")
        self.assertEqual(len(receipt["runs"]), 3)
        for run in receipt["runs"]:
            self.assertEqual(run["recount"]["cases"], 28881)
            self.assertEqual(run["recount"]["editedCases"], 28881)
            self.assertEqual(run["trace"]["captures"], 590494)
            self.assertEqual(run["trace"]["engineSha256"], receipt["currentEngineSha256"])
            self.assertEqual(run["recount"]["ledgerSha256"],
                             "a5a4da34c45a889f2992e81c7622b18037994e2ebcfa1cf44c5e583b2209460c")
            self.assertEqual(run["recount"]["prLedgerSha256"],
                             "87be349b895d20494826466eea5409992402fca751c3c245b76a160550c314e7")
