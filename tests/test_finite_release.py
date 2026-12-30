"""Independent checks over the stored observations. No external service or grammar process."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from statistics import median
import unittest

from evaluation.quality import benchmark, catalog, finite, finite_cost, paths
from evaluation.quality.replay import _json


ROOT = finite.FROZEN


def read(key):
    return json.loads((ROOT/(key+".json")).read_bytes())


def digest(obj):
    return sha256(_json(obj)).hexdigest()


class FiniteRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = read("summary")
        cls.receipt = read("verification29")
        cls.records = finite.records()

    def test_platforms_and_release(self):
        meta = self.receipt
        self.assertEqual(sha256((ROOT/"verification29.json").read_bytes()).hexdigest(),
                         "ba7754f265b15c8b6377bdf4cc1d1ad72d3e3a51a0707e0bd9f7a352e9660720")
        self.assertEqual(set(meta["files"])|{"verification29.json"},{p.name for p in ROOT.iterdir()})
        for name,expected in meta["files"].items():
            self.assertEqual(expected,sha256((ROOT/name).read_bytes()).hexdigest(),name)
        self.assertEqual(len(self.records),20)
        self.assertEqual(len(meta["measured"]),27)
        self.assertEqual(digest(meta["measured"]),meta["matchingHashes"]["hash29-suite29"])
        for name,hash_ in meta["measured"].items():
            self.assertEqual(hash_,meta["records"][name][1] if name in meta["records"] else meta["files"][name])
        self.assertEqual(read("input-lock"),json.loads(_json(finite.submission())))
        self.assertEqual(digest(read("input-lock")),finite.INPUT_LOCK)
        stage = meta["stage"]
        self.assertEqual((stage["success"],stage["testsRun"],stage["skipped"]),(True,2411,0))
        self.assertEqual(Counter(v["os"] for v in stage["platforms"]),{"Linux":2,"Windows":1})
        history = read("equivalent29")
        self.assertEqual(history["after"],self.summary["engineSha256"])
        self.assertEqual(history["after"],stage["currentEngineSha256"])
        self.assertEqual(digest(history),meta["matchingHashes"]["equivalent29-finite29engine"])
        self.assertEqual(sum(map(len,history["evidence"].values())),history["files"])
        self.assertEqual(history["files"],288)
        self.assertFalse(any(x["changed"] for x in history["sites"].values()))

    def test_recalculate_each_early_attempt(self):
        rows = finite.historical()
        scores = {"semantic":154,"inputs":260,"decisions":5,"decisions-extra":15,
                  "contract":100,"contract-extra":105,"ticket-rights":291,"ticket-rights-extra":291}
        self.assertEqual(rows.keys(),scores.keys())
        for key,r in rows.items():
            with self.subTest(key=key):
                saved = r["saved"]
                group = r["group"]
                current = self.records[group]
                cells,report = finite.GROUPS[group].tally(r["answers"],r["hits"])
                self.assertEqual(_json([cells,report]),_json([saved["additions"],saved["report"]]))
                self.assertEqual(report["grades"]["conditional"],scores[key])
                self.assertEqual(r["hits"],current["hits"])
                if "manifest" in saved:
                    self.assertEqual(saved["manifest"],current["manifest"])
                if key.endswith("-extra") or group+"-extra" not in scores:
                    self.assertEqual(r["answers"],current["answers"])
        self.assertEqual(rows["ticket-rights"]["saved"]["report"]["grades"],
                         rows["ticket-rights-extra"]["saved"]["report"]["grades"])

    def test_regrade_without_changing_review_disposition(self):
        cells = []
        correct = total = unlabelled = required = 0
        for name in finite.GROUPS:
            with self.subTest(panel=name):
                result = self.records[name]
                additions,report = finite.project(name,result)
                stats = report["transport"]["totals"]
                self.assertEqual(stats["reached"],stats["required"])
                self.assertEqual(report["grades"],self.summary["panels"][name]["grades"])
                self.assertEqual(stats,self.summary["panels"][name]["transport"])
                required += stats["required"]
                unlabelled += stats["unlabelled"]
                total += sum(report["grades"].values())
                correct += report["grades"]["conditional"]
                cells.extend(additions)
        self.assertEqual((len(cells),total,correct,required,unlabelled),(165,1397,1045,8687,4152))
        self.assertTrue(all(c["negative"]==c["negativeRetained"] and c["positiveMissed"]==0 for c in cells))
        prior,facts = catalog.assemble(paths.FROZEN)
        rows,now = catalog.assemble(ROOT)
        self.assertEqual(now,{**facts,**{(c["cwe"],c["language"]):c for c in cells}})
        self.assertEqual((len(prior),len(facts),len(now)),(957,366,531))
        self.assertEqual(catalog.export(rows),(ROOT/"overview.csv").read_bytes())
        summary = catalog.summarize(rows)
        self.assertEqual(summary["codes"],dict(scored=6,syntax=79,fact=94,open=778))
        self.assertEqual(summary["cells"],dict(juliet=6,pair=666,fact=531,open=9061,outside=263))
        self.assertEqual(summary["codes"],read("census")["codes"])
        self.assertEqual(sum(r["conditional"] for r in self.records["ticket-rights"]["report"]["supplemental"].values()),9)

    def test_public_shapes_keep_rejections_distinct(self):
        s = self.summary["panels"]
        self.assertEqual(s["tables-public"],dict(exact=209,coveredPoints=7412,protected=149))
        self.assertEqual(s["digits-public"],dict(differentExact=91,equivalentExact=102,unknownExact=80))
        self.assertEqual(s["sql-public"],{"exact":63,"contract-rejected":6,"withheld":34})
        self.assertEqual(s["tickets-typed"],dict(exact=540,protected=110))
        self.assertEqual(s["tickets-public"],dict(error=10,exact=540,protected=100))
        self.assertEqual(s["lanes"],dict(exact=170,protected=120))
        self.assertEqual(s["schedules"]["supportedExact"],1262)
        self.assertEqual(s["schedules"]["shapeControlFailed"],20)
        for key,n,strict,points in (("portable",414,308,5516),("sql",78,62,650)):
            transfer = s["transfer-"+key]
            self.assertEqual((transfer["queries"],transfer["strict"],transfer["correctPoints"]),(n,strict,points))
            self.assertFalse(self.records["transfer-"+key]["changes"])

    def test_history_preserves_queue_sidecars_and_losses(self):
        report = read("queue29")
        for sidecar in self.receipt["queueSidecars"]:
            report["source"]["digests"].update(sidecar["digests"])
            self.assertEqual(digest(report),sidecar["sha256"])
        value = json.dumps(report["summary"],sort_keys=True,separators=(",",":")).encode("ascii")
        self.assertEqual(sha256(value).hexdigest(),report["summarySha256"])
        self.assertEqual(report["source"]["digests"]["cases.jsonl"],
                         "986569bc5a8a607c037fc23e1b43dad545b9938338c337072af718d2d0d2cd14")
        signs = report["summary"]["scenarios"]
        for sign,label,kept,lost in (("positive",13592,13592,25),("negative",35770,26299,439)):
            c = signs[sign]["counts"]
            self.assertEqual((c["scenarios"],c["combined"],c["lostByPoint"]),(label,kept,lost))

    def test_recompute_clock_samples(self):
        clock = read("finite-cost29")
        self.assertEqual(clock["engine"],self.summary["engineSha256"])
        self.assertEqual(len(clock["samples"]),12)
        self.assertEqual(finite_cost.summarize(clock["samples"]),clock["stats"])
        self.assertEqual(clock["stats"],self.receipt["timing"]["optional"])
        runs = [read("pr29-"+suffix) for suffix in "abcdefgh"]
        for run in runs:
            self.assertEqual(benchmark.stats(run["samples"]),run["stats"])
        for name,phases in self.receipt["timing"]["pr"].items():
            self.assertEqual(len({r[name][2] for v in runs for g in v["samples"].values() for r in g}),1)
            for j,phase in enumerate(("first","repeat")[:len(phases)]):
                for row in ("base","head"):
                    values = sorted(r[name][j] for v in runs for r in v["samples"][row])
                    self.assertEqual(len(values),192)
                    self.assertEqual(phases[phase][row],dict(medianMs=round(median(values),3),
                                     p95Ms=round(values[ceil(.95*len(values))-1],3),samples=len(values)))
