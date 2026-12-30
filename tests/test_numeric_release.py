"""Rebuild every split, including losses, from the first observation ledgers."""
from collections import Counter
from hashlib import sha256
import json
import math
import statistics
import unittest

from evaluation.quality import (allocation_oracle as alloc, benchmark, bounds_oracle as bounds,
                                catalog, equivalent, evidence, go_updates, integer_replay, interval_images,
                                native_updates, numeric, numeric_evidence, review_cost, review_variance,
                                scope_oracle as scope, scope_replay)
from evaluation.quality.replay import _json

ROOT = evidence.ROOT / "results" / "numeric"


def read(name):
    return json.loads((ROOT / (name+".json")).read_bytes())


def pretty(obj):
    return json.dumps(obj, indent=2, sort_keys=True).encode()


def digest(raw):
    return sha256(raw).hexdigest()


class NumericRelease(unittest.TestCase):
    def test_manifest_and_replay(self):
        r = read("verification24")
        registration = numeric.registration()
        self.assertEqual(read("first")["registration"], registration["registration"])
        self.assertEqual(r["tree"], registration["frozen"]["tree"])
        self.assertEqual(r["currentEngineSha256"], registration["frozen"]["engine"])
        self.assertEqual((r["testsRun"],r["skipped"],r["success"]), (1961,0,True))
        self.assertEqual(Counter(row["os"] for row in r["platforms"]), {"Linux":2,"Windows":1})
        self.assertEqual(len(r["sameFiles"]),32)
        files = r["files"] | r["sameFiles"]
        self.assertEqual(set(files) | {"verification24.json"},
                         {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()})
        for name,expected in files.items():
            self.assertEqual(digest((ROOT/name).read_bytes()),expected,name)
        engine, hashes = equivalent._read(ROOT)
        self.assertEqual((engine,len(hashes)),(r["currentEngineSha256"],27))
        earlier = read("equivalent24")
        self.assertEqual((earlier["files"],earlier["before"],earlier["after"]),
                         (217,read("../partitions/verification23")["fixed"]["currentEngineSha256"],engine))
        self.assertEqual(r["priorPanelsDigest"],files["equivalent24.json"])

    def test_observations_match_registration_and_reverse_order(self):
        lock = numeric.registration()
        for name, (inputs,truth), (_,ref) in numeric.groups(lock):
            for group,old,new,encode in (("scope","symbols","scoped_symbols",scope.digest),
                                          ("allocation","contexts","allocation_contexts",alloc._digest)):
                tests = read("first-"+group)[name]["checks"]
                for arm,folder in ((old,"reference/"),(new,"")):
                    expected = lock["first"][group][name][arm]
                    base = folder+group+"-"+name
                    answers = read(base)
                    if group == "allocation":
                        for row in answers["rows"]:
                            row["repeat"] = row["first"]
                        score = alloc.score(ref,answers)
                    else:
                        score = scope.score(inputs,truth,answers)
                    self.assertEqual(score,read(base+"-score"))
                    self.assertEqual(encode(answers),expected["observations"])
                    self.assertEqual(encode(score),expected["score"])
                    for key in ("forward","reverse"):
                        self.assertEqual(tests[arm][key]["response"],expected["observations"])
                        self.assertEqual(tests[arm][key]["score"],expected["score"])
                    self.assertEqual(score["unstable"],0)

    def test_bounds_original_raw_answers_and_loss(self):
        lock = numeric.registration()
        initial = read("first")
        for name in bounds.FROZEN:
            target = "bounds-"+name
            data = bounds.inventory(name)
            old = read("reference/"+target)
            new = read(target)
            for arm,answers,path in (("old",old,"reference/"+target+"-score"),
                                     ("candidate",new,target+"-paired")):
                original = lock["first"]["bounds"][name][arm]
                packet = dict(answers,**initial["bounds"][name][arm]["forward"])
                self.assertEqual(digest(pretty(packet)+b"\n"),original["raw"])
                self.assertEqual(answers["digest"],original["observations"])
                score = bounds.score(data,answers,old if arm=="candidate" else None)
                self.assertEqual(score,read(path))
                self.assertEqual(digest(pretty(score)+b"\n"),original["score"])
            self.assertEqual(bounds.score(data,new),read(target+"-score"))
        paired = read("bounds-blind-paired")
        self.assertEqual((paired["changes"]["lost-bound"],paired["changes"]["new-bound"]),(1,15))
        self.assertEqual(paired["grades"]["unreachable-claim"],1)

    def test_adapters_keep_earliest_errors_and_answers(self):
        first = read("first")
        self.assertEqual(len(first["initialAssembly"]["alreadyEqual"]),19)
        for name,header in first["adapters"].items():
            encode = {"native":native_updates.encode,"numbers":pretty}.get(name,go_updates.encode)
            baseline = read("reference/"+name)
            stored = read(name)
            stored.update(header.get("headers",{}))
            if name=="go":
                for row in stored["rows"]:
                    row["repeat"] = row["fact"]
            self.assertEqual(digest(encode(baseline)),header["baseline"],name)
            self.assertEqual(digest(encode(stored)),header["first"],name)
            if name=="go":
                stored["engine"] = header["earliestEngine"]
                for row in stored["rows"]:
                    answer = row["fact"]
                    answer["operation"] = answer.pop("operationKind")
                    if str(row["id"]) in header["originalReasons"]:
                        answer["reasons"] = header["originalReasons"][str(row["id"])]
                self.assertEqual(go_updates.digest(stored),header["earliest"])
        for name,expected in first["images"].items():
            self.assertEqual(digest(interval_images._encode(read("images-"+name))),expected)

    def test_five_additional_cells_only(self):
        rows,stats = numeric_evidence.extend(ROOT)
        self.assertEqual((len(rows),stats["distinctSelections"],stats["requests"]),(5,56,88))
        self.assertEqual(stats["transport"]["totals"],dict(inputs=56,complete=56,candidates=56,
                                                          required=56,reached=56,unlabelled=0))
        _, old = catalog.assemble(ROOT.parent/"partitions")
        table, new = catalog.assemble(ROOT)
        self.assertEqual(new,old | {(r["cwe"],r["language"]):r for r in rows})
        self.assertEqual(catalog.export(table),(ROOT/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"],dict(syntax=79,fact=70,scored=6,open=802))
        self.assertEqual(len(new),330)

    def test_end_to_end_one_provider_only(self):
        receipt = read("verification24")
        marginal = read("scope-marginal")
        previous = read("integer-paired")
        current = read("scope-paired")
        engine = receipt["currentEngineSha256"]
        self.assertEqual(previous["standard"],current["standard"])
        self.assertEqual(previous["standard"],dict(integer_replay.FROZEN,engineSha256=engine,
                                                   ledgerSha256=integer_replay.BASE))
        self.assertEqual(previous["candidate"]["ledgerSha256"],scope_replay.INTEGER)
        self.assertEqual(marginal["provider"],read("scope-declarations"))
        self.assertEqual(marginal["provider"]["trace"],current["candidate"])
        self.assertEqual(marginal["integer"],previous["candidate"])
        self.assertEqual(len(receipt["runs"]),3)
        for raw,old,new in zip(receipt["runs"],receipt["integerRuns"],receipt["scopeRuns"],strict=True):
            self.assertEqual(raw["trace"],current["standard"])
            for row,label,evidence in ((old,"integer",previous),(new,"scope",current)):
                self.assertEqual(row["trace"],evidence["candidate"])
                self.assertEqual(row["hashes"]["cases.jsonl"],row["trace"]["ledgerSha256"])
                for name in row["hashes"].keys() - {"trace.json","cases.jsonl"}:
                    self.assertEqual(row["hashes"][name],receipt["files"][label+"-"+name])
        for p,transition in marginal["profiles"].items():
            left = previous["profiles"][p]
            right = current["profiles"][p]
            self.assertEqual(left["before"],right["before"])
            self.assertEqual((left["after"],right["after"]),(transition["before"],transition["after"]))
            removed = Counter()
            changed = set()
            for n,cwe,label,raw,old,new,a,b in transition["changes"]:
                self.assertTrue(0 <= b <= new <= raw and 0 <= a <= old <= raw)
                self.assertNotIn((n,cwe,label),changed)
                changed.add((n,cwe,label))
                if old and not new:
                    self.assertNotEqual(label,"bad")
                    removed[cwe] += 1
                self.assertFalse(new and not old)
            self.assertEqual(removed,{129:366,190:184,191:92,197:66})
            self.assertEqual(transition["total"]["negative/removed"],sum(removed.values()))
            self.assertEqual(transition["total"]["positive/retained"],13592)
            self.assertEqual(transition["lostOverlapLines"],[0,0])
        p = marginal["profiles"]["guarded"]
        self.assertEqual([p[k]["combined"]["reviews"] for k in ("before","after")],[40599,39891])
        self.assertEqual([s["fn"] for s in p["direct"]],[25,25])

    def test_paired_measurements_preserve_both_load_conditions(self):
        r = read("verification24")
        samples = [read("timing-proofint24-pin-"+k) for k in "abcdefghijkl"]
        for row in samples:
            self.assertEqual(benchmark.stats(row["samples"]),row["stats"])
        for section,subset in (("timing",samples[:8]),("initialTiming",samples[:4]),
                               ("followupTiming",samples[4:8]),("isolatedTiming",samples[8:])):
            for case,modes in r[section].items():
                for mode,groups in modes.items():
                    for side,record in groups.items():
                        col = int(mode=="repeat")
                        x = sorted(t[case][col] for packet in subset for t in packet["samples"][side])
                        self.assertEqual(record,dict(samples=len(x),medianMs=round(statistics.median(x),3),
                                                     p95Ms=round(x[math.ceil(.95*len(x))-1],3)))
        for key,names in (("review",("review-proofint24","review-proofint24-extra")),
                          ("variance",("variance24-6","variance24-4")),
                          ("isolated",("isolated24-6","isolated24-4"))):
            module = review_cost if key=="review" else review_variance
            options = {} if key=="review" else dict(all_modes=True)
            pairs = []
            for name in names:
                packet = read(name)
                self.assertEqual(packet["stats"],module.summarize(packet["pairs"],**options))
                pairs.extend(packet["pairs"])
            self.assertEqual(module.summarize(pairs,**options),r[key])
        for row in r["isolated"]+r["variance"]:
            base = next(old for old in r["review"] if row["case"]==old["case"])
            self.assertEqual(base["evidence"],row["evidence"])
