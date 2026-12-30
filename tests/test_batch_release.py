"""Recompute grades and distributions from the released, version-specific 0.31 observations."""
from __future__ import annotations

import gzip
from hashlib import sha256
import json
import math
import statistics
import tarfile
import unittest

from evaluation.quality import batches, benchmark, catalog, history_cost, mapping_exercises, pipeline_cost
from evaluation.quality import pipeline_live, polyglot_cost
from evaluation.quality.replay import _json

ROOT = batches.FROZEN
RECEIPT = "b1dff84655fd5f09a4604c5878b2d016325205171f00f7adc790a65509762177"


def raw(name):
    return (ROOT/name).read_bytes()


def read(name):
    return json.loads(raw(name+".json"))


def packed(name):
    return json.loads(gzip.decompress(raw(name+".json.gz")))


class BatchesRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification31")
        cls.stage = cls.receipt["stage"]
        cls.timing = cls.receipt["timing"]
        cls.engine = cls.stage["currentEngineSha256"]
        cls.summary = read("summary")

    def test_verified_source_and_bytes(self):
        self.assertEqual(sha256(raw("verification31.json")).hexdigest(), RECEIPT)
        for filename,digest in self.receipt["files"].items():
            self.assertEqual(sha256(raw(filename)).hexdigest(),digest,filename)
        self.assertEqual((self.stage["success"],self.stage["testsRun"],self.stage["skipped"]),(True,2543,0))
        self.assertEqual([p["os"].lower() for p in self.stage["platforms"]],["linux","linux","windows"])
        self.assertEqual(self.engine,self.summary["engineSha256"])
        measured = self.receipt["measured"]
        self.assertEqual(len(measured),6)
        self.assertEqual(sha256(_json(measured)).hexdigest(),
                         self.receipt["matchingHashes"]["hash31-batchesengine"])
        for filename,digest in measured.items():
            data = gzip.decompress(raw(filename+".gz")) if filename=="mapping.json" else raw(filename)
            self.assertEqual(sha256(data).hexdigest(),digest)
        self.assertEqual(self.summary["evidence"],{"mapping.json":measured["mapping.json"]})

    def test_unchanged_observations(self):
        changes = read("equivalent31")
        self.assertEqual(sha256(raw("equivalent31.json")).hexdigest(),
                         self.receipt["matchingHashes"]["changes31-batchesengine"])
        self.assertEqual(changes["files"],sum(map(len,changes["evidence"].values())))
        self.assertEqual((changes["files"],changes["after"]),(319,self.engine))
        self.assertFalse(any(v["changed"] for v in changes["sites"].values()))
        self.assertFalse(any(v["changes"] for v in changes["calls"].values()))
        self.assertEqual(len(changes["evidence"]["projections"]),9)

    def test_field_transfer(self):
        earlier = packed("first-public")
        packet = packed("mapping")
        self.assertEqual(packet["answers"],earlier["first"])
        self.assertEqual(packet["hits"],earlier["hits"])
        self.assertEqual(packet["report"],earlier["report"]["report"])
        self.assertEqual(packet["cells"],earlier["report"]["additions"])
        self.assertFalse(any(earlier["report"]["stability"].values()))
        digests = earlier["files"]
        self.assertEqual(len({digests[k+".json"] for k in ("first","repeat","reverse","reverse-repeat")}),1)
        cells,score = batches.project(packet)
        self.assertEqual((cells,score),(packet["cells"],self.summary["panels"]["mapping"]))
        self.assertEqual(score["grades"],{"conditional":80,"shape":16,"abstained":63})
        self.assertEqual((score["transport"]["complete"],len(cells)),(139,4))
        self.assertEqual(_json(mapping_exercises.tally(packet["answers"],packet["hits"])),
                         _json([cells,packet["report"]]))
        self.assertEqual(_json(packet["manifest"]),_json(mapping_exercises.manifest()))

    def test_deduplicated_matrix(self):
        table,_ = catalog.assemble(ROOT)
        self.assertEqual(raw("overview.csv"),catalog.export(table))
        census = catalog.summarize(table)
        self.assertEqual(census["codes"],dict(scored=6,fact=102,syntax=79,open=770))
        self.assertEqual(census["cells"],dict(juliet=6,fact=600,pair=666,open=8992,outside=263))
        self.assertTrue(all(read("census")[k]==v for k,v in census.items()))

    def test_scan_read_and_answer_timings(self):
        old,live = packed("cli"),packed("paired")
        for group,module,key in ((old,pipeline_cost,"old"),(live,pipeline_live,"paired")):
            self.assertEqual(len(group),3)
            spec = group[0]["registration"]
            self.assertEqual(spec["rounds"],24)
            self.assertEqual(spec["scanner"],"ast-grep 0.51.4")
            for item in group:
                self.assertEqual(item["registration"],spec)
                self.assertEqual(item["summary"],module.summarize(item))
            self.assertEqual([i["summary"] for i in group],self.timing[key])
        self.assertEqual(old[0]["registration"]["engine"],read("equivalent31")["before"])
        self.assertEqual(live[0]["registration"]["engine"],self.engine)
        for tag,files,captures,size in (("1",2,4,1047),("10",20,40,10470),("50",100,200,52350)):
            workload = live[0]["registration"]["workloads"][tag]
            self.assertEqual((workload["files"],workload["captures"],workload["bytes"]),(files,captures,size))
            self.assertEqual(old[0]["registration"]["workloads"][tag],workload)
            self.assertEqual(len({item["summary"][tag]["answers"] for item in old+live}),1)

    def test_all_languages_offline(self):
        self.assertEqual(sha256(raw("polyglot-cost.tar.gz")).hexdigest(),batches.POLYGLOT)
        with tarfile.open(ROOT/"polyglot-cost.tar.gz") as arc:
            def get(key):
                return arc.extractfile("result/first/"+key).read()
            manifest = json.loads(get("manifest.json"))
            self.assertEqual(polyglot_cost._bytes(manifest),polyglot_cost._bytes(polyglot_cost.manifest()))
            samples = polyglot_cost._read(get("trials.ndjson"))
            self.assertEqual(len(samples),375)
            result = polyglot_cost.summarize(samples,json.loads(get("bodies.json")))
            self.assertFalse(any(result["allDiagnostics"].values()))
            self.assertEqual(polyglot_cost._bytes(result),polyglot_cost._bytes(json.loads(get("summary.json"))))

    def test_pr_distributions(self):
        packets = [read("pr31-"+z) for z in "abcdefgh"]
        for part in packets:
            self.assertEqual(benchmark.stats(part["samples"]),part["stats"])
        for mode,phases in self.timing["pr"].items():
            groups = [group for v in packets for group in v["samples"].values()]
            self.assertEqual(len({obs[mode][2] for group in groups for obs in group}),1)
            for phase,sides in phases.items():
                for key,stats in sides.items():
                    data = sorted(row[mode][int(phase=="repeat")] for p in packets for row in p["samples"][key])
                    self.assertEqual(len(data),192)
                    self.assertEqual(stats,dict(samples=192,medianMs=round(statistics.median(data),3),
                                                p95Ms=round(data[math.ceil(.95*192)-1],3)))

    def test_relation_replays(self):
        trial = packed("histories")
        self.assertEqual(len(trial["samples"]),16)
        self.assertEqual(history_cost.summarize(trial["samples"]),trial["stats"])
        self.assertEqual(self.timing["histories"],trial["stats"])
        self.assertEqual(trial["stats"]["head"]["engine"],self.engine)
        self.assertEqual(trial["stats"]["base"]["engine"],read("equivalent31")["before"])
