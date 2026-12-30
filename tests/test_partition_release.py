"""Recompute the released partition and event evidence from immutable inputs."""
from collections import Counter
from hashlib import sha256
import json
import math
import statistics
import unittest

from evaluation.quality import (benchmark, catalog, equivalent, evaluation_order, event_balance, evidence,
                                integer_replay, partition_evidence, partition_oracle as oracle, partitions,
                                review_cost, review_dependencies, review_variance,
                                storage, storage_oracle)
from evaluation.quality.replay import _json

ROOT = evidence.ROOT / "results" / "partitions"


def read(name):
    return json.loads((ROOT / (name+".json")).read_bytes())


def pretty(obj):
    return json.dumps(obj, sort_keys=True, indent=2).encode()


class PartitionRelease(unittest.TestCase):
    def test_receipts_and_domains(self):
        receipt = read("verification23")
        raw = receipt["candidate"]
        live = receipt["fixed"]
        lock = partitions.registration()
        self.assertEqual(raw["currentEngineSha256"], lock["candidate"]["engine"])
        for row, n in ((raw,1875),(live,1878)):
            self.assertEqual((row["testsRun"],row["skipped"],row["success"]), (n,0,True))
            self.assertEqual(Counter(x["os"] for x in row["platforms"]), {"Linux": 2, "Windows": 1})
        files = receipt["files"] | receipt["sameFiles"]
        self.assertEqual(len(receipt["sameFiles"]),21)
        self.assertEqual(receipt["sameFiles"].keys(), receipt["fixedFiles"].keys())
        self.assertEqual(set(files) | {"verification23.json"},
                         {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()})
        for name, digest in files.items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(), digest, name)
        for path, count in ((ROOT,16),(ROOT/"baseline-0.22",5)):
            version, hashes = equivalent._read(path)
            self.assertEqual(len(hashes), count)
            self.assertEqual(version, read(path.relative_to(ROOT).as_posix()+"/summary")["engineSha256"])
        previous = read("unchanged23")
        fixed = read("equivalent23")
        self.assertEqual((previous["files"],fixed["files"]), (201,217))
        self.assertEqual(previous["before"],read("../storage/verification22")["currentEngineSha256"])
        self.assertEqual(previous["after"],raw["currentEngineSha256"])
        self.assertEqual((fixed["before"],fixed["after"]),(raw["currentEngineSha256"],live["currentEngineSha256"]))
        for name,digest in receipt["sameFiles"].items():
            if name not in ("summary.json","coverage.json") and name not in fixed["normalized"]["partitions"]:
                self.assertEqual(receipt["fixedFiles"][name],digest,name)

    def test_two_locked_sets_and_exact_to_deferred_transitions(self):
        lock = partitions.registration()
        meta = read("first")
        self.assertEqual(meta["registrationSha256"],lock["registrationSha256"])
        for name, inputs, ref in partitions.groups(lock):
            self.assertEqual(len(inputs),168)
            record = meta["arms"][name]
            outcomes = []
            for key, folder in (("previous","baseline-0.22/"),("candidate","")):
                packet = read(folder+name)
                for row in packet["rows"]:
                    row["repeat"] = row["first"]
                score = oracle.score(ref,packet)
                self.assertEqual(score, read(folder+name+"-score"))
                self.assertEqual(oracle.digest(packet),record[key]["observations"])
                self.assertEqual(oracle.digest(score),record[key]["score"])
                self.assertEqual([r["responses"] for r in record[key]["times"]], [oracle.digest(packet)]*2)
                self.assertEqual(score["unstable"],0)
                outcomes.append(score["rows"])
            for kind in ("state","constraints","joint"):
                shifts = Counter(a[kind]+" -> "+b[kind] for a,b in zip(*outcomes,strict=True))
                self.assertEqual(shifts,record["transitions"][kind])
        self.assertEqual(meta["arms"]["holdout"]["transitions"]["joint"],
                         {"exact -> exact":24,"unknown -> exact":64,"wide -> exact":56,
                          "unknown -> unknown":12,"deferred -> deferred":4,
                          "deferred -> overclaim":4,"overclaim -> overclaim":4})

    def test_old_adapter_errors_and_unchanged_labels(self):
        meta = read("first")["prior"]
        draw = bytes.fromhex(storage.registration()["drawHex"])
        errors = 0
        for group, (inputs, truth) in storage_oracle._partition(draw).items():
            responses = read("storage-"+group)
            old = read("adapter-error-"+group)
            self.assertEqual(len(inputs),len(old))
            self.assertTrue(all(row["problem"]=="error" and row["reason"]=="TypeError" for row in old))
            errors += len(old)
            score = storage_oracle.score(inputs,truth,responses,group)
            self.assertEqual(score,read("storage-"+group+"-score"))
            for key in ("previous-adapter2","previous-evidence"):
                self.assertEqual(meta[group][key]["grades"],score["gradesSha256"])
        self.assertEqual(errors,292)
        previous = read("summary")["panels"]["prior"]["holdout"]
        self.assertEqual((previous["state"]["exact"],previous["constraints"]["exact"]), (61,65))

    def test_arguments_guards_balances_and_original_edit_results(self):
        initial = read("first")
        _, truth = evaluation_order.freeze()
        for folder in ("baseline-0.22/",""):
            packet = read(folder+"order")
            score = evaluation_order.grade(truth,packet)
            self.assertEqual(score,read(folder+"summary")["panels"]["order"])
        for key, encoder in (("guards",pretty),("edits",review_dependencies._encode),
                             ("balance",event_balance.encode)):
            current = read(key)
            if key=="edits":
                for r in current["rows"]:
                    r["full"]["report"] = r["incremental"]["report"]
                score = review_dependencies.score(review_dependencies.freeze()[1],current)
                self.assertEqual(_json(score),_json(read("edits-score")))
                self.assertEqual(score["comparison"],{"equal":603,"policy-ok":603})
            current.update(initial[key]["headers"])
            self.assertEqual(sha256(encoder(current)).hexdigest(), initial[key]["sha256"])
            if key!="edits":
                before = read("baseline-0.22/"+key+"-comparison")
                self.assertEqual(sha256(encoder(before)).hexdigest(),initial[key]["comparisonSha256"])
        for key,name in (("positions","hits"),("examples","reply")):
            self.assertEqual(sha256(_json(read(key))).hexdigest(),initial["ledger"][name])

    def test_only_two_directional_exercises_are_added(self):
        rows,stats = partition_evidence.extend(ROOT)
        self.assertEqual((len(rows),stats["distinctSelections"]), (120,912))
        self.assertEqual(stats["transport"]["totals"],dict(inputs=912,complete=912,candidates=9062,
                                                          required=4180,reached=4180,unlabelled=4882))
        _, old = catalog.assemble(ROOT.parent/"storage")
        table, new = catalog.assemble(ROOT)
        self.assertEqual(new,old | {(r["cwe"],r["language"]):r for r in rows})
        self.assertEqual(catalog.export(table),(ROOT/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"], dict(syntax=79,fact=70,scored=6,open=802))
        self.assertEqual(len(new),325)

    def test_partition_has_no_extra_effect_on_these_scenarios(self):
        receipt, pair = read("verification23"),read("partition-paired")
        engine = receipt["candidate"]["currentEngineSha256"]
        self.assertEqual(pair["standard"],dict(integer_replay.FROZEN,engineSha256=engine,
                                               ledgerSha256=integer_replay.BASE))
        self.assertEqual(len(receipt["partitionRuns"]),3)
        for old,new in zip(receipt["runs"],receipt["partitionRuns"],strict=True):
            self.assertEqual(old["trace"],pair["standard"])
            self.assertEqual(new["trace"],pair["candidate"])
            for k in ("paired.json","coverage.csv"):
                self.assertEqual(new["hashes"][k],receipt["files"]["partition-"+k])
        prior = read("../storage/integer-paired")
        prior["engineSha256"] = engine
        for key in ("standard","candidate"):
            prior[key]["engineSha256"] = engine
        self.assertEqual(pair,prior)

    def test_latency_including_slow_observations(self):
        receipt = read("verification23")
        samples = [read("timing-partitionjava-pin-"+k) for k in "abcd"]
        for row in samples:
            self.assertEqual(benchmark.stats(row["samples"]), row["stats"])
        for section, subset in (("timing", samples),):
            for name, modes in receipt[section].items():
                for mode, groups in modes.items():
                    for side, record in groups.items():
                        col = int(mode == "repeat")
                        x = sorted(t[name][col] for p in subset for t in p["samples"][side])
                        n = len(x)
                        self.assertEqual(record, dict(samples=n, medianMs=round(statistics.median(x), 3),
                                                      p95Ms=round(x[math.ceil(.95*n)-1], 3)))
        for module, names, key in ((review_cost, ("review-partitionjava", "review-partitionjava-extra"), "review"),
                                   (review_variance, ("variance23-4", "variance23-6"), "followup")):
            pairs = []
            options = dict(include_python=True) if key=="followup" else {}
            for name in names:
                packet = read(name)
                self.assertEqual(module.summarize(packet["pairs"],**options), packet["stats"])
                pairs.extend(packet["pairs"])
            self.assertEqual(module.summarize(pairs,**options), receipt[key])
        for row in receipt["followup"]:
            base = next(old for old in receipt["review"] if row["case"] == old["case"])
            self.assertEqual(base["evidence"], row["evidence"])
