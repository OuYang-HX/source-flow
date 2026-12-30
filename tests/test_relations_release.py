"""Preserve original grades, including unknowns, and verify the smaller warm-query budgets."""
from collections import Counter
from hashlib import sha256
import json
import math
from statistics import median
import unittest

from evaluation.quality import (benchmark, bounds_oracle, equivalent, projection_cost, relations,
                                restriction_oracle as oracle)

ROOT = relations.ROOT/"results"/"relations"
PRIOR = ROOT.parent/"numeric"


def load(key, folder=ROOT):
    return json.loads((folder/(key+".json")).read_bytes())


class RelationRelease(unittest.TestCase):
    def test_verified_pack_and_previous_217_panels(self):
        receipt = load("verification25")
        lock = relations.registration()
        self.assertEqual(receipt["tree"],lock["frozen"]["tree"])
        self.assertEqual(receipt["currentEngineSha256"],lock["frozen"]["engine"])
        self.assertEqual(sha256((relations.ROOT.parent.parent/"tests"/"test_restriction_oracle.py")
                                .read_text(encoding="utf-8").encode()).hexdigest(),lock["frozen"]["tests"])
        self.assertEqual(Counter(p["os"] for p in receipt["platforms"]),{"Linux":2,"Windows":1})
        self.assertEqual((receipt["testsRun"],receipt["skipped"],receipt["success"]),(2003,0,True))
        index = receipt["sameFiles"] | receipt["files"]
        self.assertEqual(index.keys() | {"verification25.json"},
                         {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()})
        for name,h in index.items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),h,name)
        digest,entries = equivalent._read(ROOT)
        self.assertEqual((digest,len(entries)),(lock["frozen"]["engine"],4))
        old,now = load("equivalent24",PRIOR),load("equivalent-relation25")
        self.assertEqual(old["before"],now["before"])
        self.assertEqual((now["after"],now["files"]),(digest,217))
        self.assertEqual(old["after"],oracle.BASELINE)

    def test_first_joint_scores_and_timings(self):
        lock = relations.registration()
        initial = load("timers")["initial"]
        for cohort,counts in (("dev",(52,31,37)),("sealed",(51,26,29))):
            q,y = oracle.freeze(cohort)
            prior = load("reference/"+cohort)
            current = load(cohort)
            before = oracle._score(q,y,prior)
            after = oracle._score(q,y,current,prior)
            self.assertEqual(before,load("reference/"+cohort+"-score"))
            self.assertEqual(after,load(cohort+"-score"))
            self.assertEqual((len(q),before["counts"]["useful"],after["counts"]["useful"]),counts)
            for arm,data,score in (("old",prior,before),("candidate",current,after)):
                relations.match(lock,cohort,arm,data,score)
                times = initial[cohort][arm]
                self.assertTrue(all(p["coldNs"]>0 and p["repeatNs"]>0 for p in times.values()))
            for status in ("lost","weaker","lost-protection","incomparable"):
                self.assertNotIn(status,after["changes"])
            self.assertEqual([after["counts"][k] for k in ("values-missing","interval-missing","typeMismatch")],
                             [0,0,0])
        self.assertEqual(after["changes"],{"equal":25,"new":3,"other":22,"stronger":1})
        self.assertEqual(after["counts"]["values-extra"],3)

    def test_development_sequence_is_not_the_holdout(self):
        lock = relations.registration()
        q,y = oracle.freeze("dev")
        previous = load("reference/dev")
        for i,header in enumerate(lock["frozen"]["pilots"],1):
            prefix = "development/v"+str(i) if i<3 else "dev"
            packet = load(prefix)
            result = oracle._score(q,y,packet,previous)
            self.assertEqual(result,load(prefix+"-score"))
            self.assertEqual(packet["digest"],header["responses"])
            raw = (json.dumps(result,sort_keys=True,indent=2)+"\n").encode()
            self.assertEqual(sha256(raw).hexdigest(),header["grade"])
            self.assertEqual(packet["engine"],header["engine"])
            self.assertEqual(result["counts"]["useful"],(35,37,37)[i-1])

    def test_no_unexplained_changes_in_previous_numeric_answers(self):
        current = load("prior-summary")
        old = load("summary",PRIOR)
        report = load("changed25")
        self.assertEqual((report["before"],report["after"]),(old["engineSha256"],current["engineSha256"]))
        self.assertEqual(current["evidence"].keys(),old["evidence"].keys())
        self.assertEqual(set(report["changes"]),{"bounds-blind.json","bounds-blind-score.json"})
        for name,digest in current["evidence"].items():
            if name in report["changes"]:
                raw = (ROOT/name).read_bytes()
            elif name in report["headers"]:
                data = json.loads((PRIOR/name).read_bytes())
                for field in report["headers"][name]:
                    self.assertEqual(data[field],old["engineSha256"])
                    data[field] = current["engineSha256"]
                raw = (json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n").encode()
            else:
                raw = (PRIOR/name).read_bytes()
            self.assertEqual(sha256(raw).hexdigest(),digest,name)
        data = bounds_oracle.inventory("blind")
        before,after = (load("bounds-blind",root) for root in (PRIOR,ROOT))
        a,b = (bounds_oracle.score(data,packet) for packet in (before,after))
        self.assertEqual(a,load("bounds-blind-score",PRIOR))
        self.assertEqual(b,load("bounds-blind-score"))
        self.assertEqual((a["useful"],b["useful"]),(35,37))
        entries = []
        for x,y in zip(a["rows"],b["rows"],strict=True):
            key = x["id"]
            left,right = before["answers"][key],after["answers"][key]
            if left!=right:
                entries.append(dict(id=key,transition=x["grade"]+" -> "+y["grade"],before=left,after=right))
        self.assertEqual(len(entries),6)
        self.assertEqual(entries,report["selections"])

    def test_no_latency_samples_dropped(self):
        receipt = load("verification25")
        pairs = []
        for cpu in (4,6):
            packet = load(f"projection25-{cpu}")
            self.assertEqual(projection_cost.summarize(packet["pairs"]),packet["stats"])
            pairs.extend(packet["pairs"])
        self.assertEqual(len(pairs),24)
        self.assertEqual(projection_cost.summarize(pairs),receipt["projections"])
        trials = [load("pr25-"+letter) for letter in "abcdefgh"]
        for row in trials:
            self.assertEqual(benchmark.stats(row["samples"]),row["stats"])
        for name,modes in receipt["timing"].items():
            for mode,groups in modes.items():
                for arm,record in groups.items():
                    values = sorted(s[name][int(mode=="repeat")] for t in trials for s in t["samples"][arm])
                    n = len(values)
                    self.assertEqual(n,192)
                    self.assertEqual(record,dict(samples=n,medianMs=round(median(values),3),
                                                 p95Ms=round(values[math.ceil(.95*n)-1],3)))
