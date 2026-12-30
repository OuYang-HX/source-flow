"""Regrade immutable observations without consulting the current engine."""
from collections import Counter
import gzip
import json
from pathlib import Path
import unittest

from evaluation.quality import (benchmark, call_cost, call_evidence as calls, dispatch_review,
                                endpoints, numeric, partitions, projection_cost)
from evaluation.quality.replay import _json
from evaluation.quality.structural import _sha

HERE = Path(__file__).resolve().parents[1]/"evaluation"/"quality"/"results"/"calls"
SEAL = "30ba6f06151ba09da018ccf4a07f57141f5f836e93034df76612705d3462faf7"


def read(name):
    return json.loads((HERE/name).read_bytes())


class CallEvidenceRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = read("verification28.json")
        cls.summary = read("summary.json")
        raw = gzip.decompress((HERE/"observations.json.gz").read_bytes())
        cls.data = {}
        start = 0
        for key,(size,expected) in sorted(cls.lock["records"].items()):
            record = raw[start:start+size]
            if _sha(record)!=expected:
                raise ValueError("Changed observation "+key)
            cls.data[key] = json.loads(record)
            start += size
        if start!=len(raw):
            raise ValueError("Unindexed observations")

    def test_publication(self):
        self.assertEqual(_sha((HERE/"verification28.json").read_bytes()),SEAL)
        for key,digest in self.lock["files"].items():
            self.assertEqual(_sha((HERE/key).read_bytes()),digest,key)
        self.assertEqual(self.lock["matchingHashes"]["call-evidence-quality28/summary"],
                         self.lock["files"]["summary.json"])
        self.assertEqual(len(self.summary["evidence"]),8)
        for key,digest in self.summary["evidence"].items():
            self.assertEqual(self.lock["records"][key][1],digest)
        for v in self.lock["stages"].values():
            self.assertTrue(v["success"] and not v["skipped"])
            self.assertEqual(len(v["platforms"]),3)
        self.assertEqual(self.lock["stages"]["invoke28"]["currentEngineSha256"],self.summary["engineSha256"])

    def test_java_scores_and_histories(self):
        for mod in calls.HISTORY:
            report,_ = calls.history(mod)
            key = calls._name(mod)
            raw = self.data[key+".json"]
            rows = mod.manifest() if mod==calls.ret else mod.panel()
            self.assertEqual(raw["manifest"],mod.MANIFEST)
            self.assertEqual(mod.digest(raw["answers"]),raw["answerDigest"])
            self.assertEqual(_json(mod.score(rows,raw["answers"])),_json(raw["score"]))
            self.assertEqual(self.summary["panels"][key],dict(baseline=report["baselineTotals"],
                             first=report["candidateTotals"],current=raw["score"]["totals"]))
        ot = calls.ot
        new = self.data["overload.json"]
        self.assertEqual(ot._report(ot._panel()[0],new["answers"]),new)
        self.assertEqual(ot._paired(ot._panel()[0],ot.history("candidate"),new)[0],
                         self.summary["panels"]["overload"]["changes"])

    def test_review_is_separate(self):
        history = dispatch_review.history()
        current = self.data["dispatch.json"]
        self.assertEqual(current["manifest"],dispatch_review.MANIFEST)
        for i,name in enumerate(dispatch_review.ENGINES):
            transitions = Counter(history["details"][k][i]+" -> "+v for k,v in current["grades"].items())
            self.assertEqual(transitions,current["comparisons"][name])
        self.assertEqual(Counter(current["grades"].values()),dict(exact=214,broad=9,miss=53,withheld=64))
        self.assertEqual(current["score"]["exactReturnSpans"],11)

    def test_position_limits(self):
        questions = endpoints.registration()
        previous,initial = endpoints.initial(questions)
        self.assertEqual(initial,self.summary["panels"]["initial"])
        for key,expected in (("default",167),("literal",367)):
            packet = self.data["endpoint-"+key+".json"]
            self.assertEqual(packet["manifest"],endpoints.REGISTERED)
            rows = packet["rows"]
            self.assertEqual(packet["responseDigest"],endpoints.builder.digest({k:v["fact"] for k,v in rows.items()}))
            self.assertEqual(packet["score"],endpoints.scorer.evaluate(questions,rows,previous))
            self.assertEqual(packet["score"]["summary"]["exact"],expected)
            self.assertEqual(rows.keys(),packet["primedResources"].keys())
            old = self.data["legacy-"+key+".json"]
            totals = Counter()
            for row in endpoints.argument_sources.cases():
                v = old["rows"][row["id"]]
                score = endpoints.argument_sources.score(row,v["fact"])
                self.assertEqual(score,v["score"])
                totals.update(score)
            self.assertEqual(dict(totals),old["totals"])
            self.assertEqual(totals["passCase"],114 if key=="default" else 108)

    def test_comparison_and_earlier_loss(self):
        delta = self.data["compare28.json"]
        self.assertEqual(self.lock["records"]["compare28.json"][1],self.lock["matchingHashes"]["compare28-invoke28"])
        self.assertEqual(delta["after"],self.summary["engineSha256"])
        self.assertEqual(sum(len(d) for d in delta["evidence"].values()),280)
        self.assertEqual(sum(v["changed"] for v in delta["sites"].values()),214)
        self.assertEqual(sum(v["questions"] for v in delta["sites"].values()),837)
        _,questions,ref = next(v for v in partitions.groups(partitions.registration()) if v[0]=="holdout")
        for tag,n in (("engine28",140),("invoke28",144)):
            engine = self.lock["stages"][tag]["currentEngineSha256"]
            current = numeric.prior_score(questions,ref,self.data[tag+"-adapted-holdout.json"],engine)
            self.assertEqual(current,self.data[tag+"-adapted-holdout-score.json"])
            self.assertEqual(current["totals"]["joint"]["exact"],n)

    def test_clocks(self):
        for k in self.lock["files"]:
            if k.startswith("pr28"):
                packet = read(k)
                self.assertEqual(benchmark.stats(packet["samples"]),packet["stats"])
            elif k.startswith(("projection-","calls-","cost-","leaf-")):
                trial = projection_cost if k.startswith("projection-") else call_cost
                result = read(k)
                self.assertEqual(trial.summarize(result["pairs"]),result["stats"])
                self.assertEqual(result["stats"],self.lock["timing"][k[:-5]])
