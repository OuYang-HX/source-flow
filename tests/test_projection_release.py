"""Freeze the scoring boundaries, including losses, unresolved calls and policy-only retention."""
from collections import Counter
from contextlib import redirect_stdout
import gzip
from hashlib import sha256
import io
import json
import unittest

from evaluation.quality import (benchmark, catalog, finite, inference_replay, invocation_cost,
                                observation_cost, projection_evidence, projections)
from evaluation.quality.replay import _json
from evaluation.quality.results.query_outline import verify as outer
from evaluation.quality.results.receiver_sanity import verify as other
from evaluation.quality.results.receiver_transfer import verify as target


ROOT = projections.FROZEN


def read(name):
    return json.loads((ROOT/(name+".json")).read_bytes())


def packed(name):
    return json.loads(gzip.decompress((ROOT/(name+".json.gz")).read_bytes()))


def sha(raw):
    return sha256(raw).hexdigest()


class ProjectionRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification30")
        cls.records = projections.records()
        cls.header = read("summary")

    def test_platforms_and_records(self):
        self.assertEqual(sha((ROOT/"verification30.json").read_bytes()),"8b8f0093c07ab0f44f5545066cf9abceda77d61d3beea98ab74ea4f924b7be0d")
        meta = self.receipt
        self.assertEqual(set(meta["files"])|{"verification30.json"},{p.name for p in ROOT.iterdir()})
        for k,v in meta["files"].items():
            self.assertEqual(sha((ROOT/k).read_bytes()),v,k)
        self.assertEqual(len(self.records),9)
        self.assertEqual(len(meta["measured"]),14)
        self.assertEqual(sha(_json(meta["measured"])),meta["matchingHashes"]["hash30-projectionengine"])
        for name,digest in meta["measured"].items():
            self.assertEqual(digest,meta["records"][name][1] if name in meta["records"] else meta["files"][name])
        stage = meta["stage"]
        self.assertEqual((stage["success"],stage["testsRun"],stage["skipped"]),(True,2506,0))
        self.assertEqual(Counter(r["os"] for r in stage["platforms"]),{"Linux":2,"Windows":1})
        self.assertEqual(stage["currentEngineSha256"],self.header["engineSha256"])

    def test_initial_and_revised_dispositions(self):
        before,second,last = (packed("transitions-"+v) for v in ("first","revised","release"))
        self.assertEqual(sha(_json(last)),self.receipt["matchingHashes"]["changes30-projectionengine"])
        self.assertEqual(last["after"],self.header["engineSha256"])
        for packet,n,to_exact in ((before,232,8),(second,236,10),(last,236,10)):
            self.assertEqual(packet["files"],310)
            self.assertEqual(sum(map(len,packet["evidence"].values())),310)
            self.assertEqual(sum(v["changed"] for v in packet["sites"].values()),n)
            self.assertFalse(any(v["removed"] for v in packet["sites"].values()))
            for name,trial in packet["calls"].items():
                self.assertEqual(sum(trial["changes"].values()),len(trial["details"]))
                if name!="dispatch":
                    self.assertEqual(trial["transitions"],{"same":trial["questions"]})
                    self.assertFalse(trial["changes"].get("answer"))
                    continue
                self.assertEqual(trial["transitions"],{"exact to exact":214,"broad to broad":9,
                                 "withheld to withheld":64,"miss to exact":to_exact,"miss to miss":53-to_exact})
        for k in ("calls","sites","normalized"):
            self.assertEqual(second[k],last[k])

    def test_check_first_observations_offline(self):
        with redirect_stdout(io.StringIO()):
            outer.main()
            other.main()
            target.main()

    def test_regrade_scoped_receivers(self):
        for key,module in (("receivers",projections.rt),("sanity",projections.sanity)):
            item = self.records[key]
            grade = projections.receiver_summary(item["rows"],module)
            self.assertEqual(grade,item["assessment"])
            self.assertEqual(grade["score"]["totals"],self.header["panels"][key])
        x = self.records["receivers"]["assessment"]
        self.assertEqual(x["comparisons"]["candidate"]["counts"],{"strict to strict":103,
                         "miss to strict":40,"miss to miss":4,"withheld to withheld":39})
        y = self.records["sanity"]["assessment"]
        groups = y["score"]["policies"]
        self.assertEqual((groups["finite"]["exact"],groups["finite"]["unresolved"]),(36,65))
        for label in ("incomplete","open","invalid"):
            self.assertEqual(groups[label]["unresolved"],groups[label]["queries"])

    def test_typed_answers_and_public_differences(self):
        for name in projections.SOURCES:
            entry = self.records[name]
            grade = projections.contrast(name,entry["rows"])
            self.assertEqual(_json(grade),_json(entry["assessment"]))
            self.assertEqual(grade["counts"],self.header["panels"][name])
        guard = self.header["panels"]["guard_effects"]
        self.assertEqual((guard["typedCorrect"],guard["typedFailed"],guard["same"],guard["different"]),
                         (70,2,65,1))
        self.assertEqual(self.header["panels"]["type_partitions"]["rejected"],3)
        sql = self.records["outline"]
        self.assertEqual(_json(projections.outline(sql["rows"])),_json(sql["assessment"]))
        self.assertEqual(self.header["panels"]["outline"],{"changedReasons":9,"exact":74,"guarded":30})

    def test_recalculate_coverage_and_keep_unlabelled_separate(self):
        first = projection_evidence.historical()
        rows = []
        totals = Counter()
        for name,packet in first.items():
            current = self.records[name]
            extra,panel = projections.project(name,current)
            self.assertEqual(packet["answers"],current["answers"])
            self.assertEqual(packet["hits"],current["hits"])
            self.assertEqual(packet["saved"]["report"],current["report"])
            self.assertEqual(panel,self.header["panels"][name])
            totals.update(panel["transport"])
            totals.update(panel["grades"])
            rows.extend(extra)
        self.assertEqual([totals[k] for k in ("reached","required","unlabelled","conditional")],
                         [5990,5990,2382,520])
        self.assertEqual(len(rows),65)
        self.assertTrue(all(r["negativeRetained"]==r["negative"] and r["positiveMissed"]==0 for r in rows))
        self.assertEqual({r["cwe"] for r in rows},{392,705,754,362,821,1250,1287})
        prior = catalog._published(finite.FROZEN)
        table,facts = catalog.assemble(ROOT)
        self.assertEqual(facts,{**prior,**{(r["cwe"],r["language"]):r for r in rows}})
        self.assertEqual(catalog.export(table),(ROOT/"overview.csv").read_bytes())
        counts = catalog.summarize(table)
        self.assertEqual(counts["codes"],dict(scored=6,syntax=79,fact=101,open=771))
        self.assertEqual(counts["cells"],dict(juliet=6,pair=666,fact=596,open=8996,outside=263))

    def test_zero_effect_replay_and_point_only_loss(self):
        experiment = packed("provider-compare")
        saved = read("providers")
        self.assertEqual(sha(_json(experiment)),saved["identity"])
        self.assertEqual(saved["identity"],self.receipt["matchingHashes"]["tf30init-compare"])
        self.assertEqual(saved["control"],experiment["providers"])
        self.assertEqual(len(saved["sources"]),3)
        for v in saved["control"]:
            self.assertEqual(v["signature"]["ledgerSha256"],inference_replay.SCOPE)
        for key,packet in experiment["profiles"].items():
            self.assertFalse(packet["changes"])
            self.assertEqual(packet["before"],packet["after"])
            self.assertEqual(packet["before"]["overall"],saved["groups"][key])
        result = experiment["profiles"]["guarded"]["before"]
        self.assertEqual(result["pointOnly"]["combined"]["fn"],25)
        self.assertEqual(result["overall"]["combined"]["reviews"],39891)
        tally = read("lattice-summary")["basic"]
        self.assertEqual(tally["integerObservations"],46876)
        self.assertEqual(tally["resolved"]+tally["retained"],46876)
        self.assertEqual(tally["initiallyResolvedButRetained"],754)

    def test_recompute_costs(self):
        expected = self.receipt["timing"]
        calls = packed("call-cost30")
        self.assertEqual(invocation_cost.summarize(calls["samples"]),expected["receivers"])
        options = read("observation-cost-p30three")
        self.assertEqual(observation_cost.summarize(options["panels"]),expected["optional"])
        for part in "abcdefgh":
            pr = read("pr30-"+part)
            self.assertEqual(benchmark.stats(pr["samples"]),pr["stats"])
