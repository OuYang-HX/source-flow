"""The original answers are immutable, including misses, rejected inputs and tradeoffs."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from statistics import median
import unittest

from evaluation.quality import (benchmark, catalog, equivalent, local_slots, native_sources,
                                path_evidence, path_examples, paths, positions)

ROOT = paths.FROZEN


def read(name):
    return json.loads((ROOT/(name+".json")).read_bytes())


class PathRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = paths.historical()
        cls.panels = read("summary")["panels"]

    def test_registration_integrity_and_receipts(self):
        report = read("verification27")
        engine,files = equivalent._read(ROOT)
        lock = paths.registration()
        self.assertEqual(engine,lock["frozen"]["engine"])
        self.assertEqual(report["tree"],lock["frozen"]["tree"])
        self.assertEqual(report["currentEngineSha256"],engine)
        self.assertEqual(report["registration"],lock["identity"])
        self.assertEqual((len(self.first),len(files),len(report["sameFiles"])),(51,20,25))
        self.assertEqual((report["testsRun"],report["skipped"],report["success"]),(2255,0,True))
        self.assertEqual(Counter(x["os"] for x in report["platforms"]), {"Linux":2,"Windows":1})
        all_files = report["files"] | report["sameFiles"]
        self.assertEqual(files | report["sameFiles"],report["sameFiles"])
        self.assertEqual({p.name for p in ROOT.iterdir()},all_files.keys()|{"verification27.json"})
        for name,digest in all_files.items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),digest,name)
        older = read("equivalent27")
        self.assertEqual(older["before"],positions.registration()["frozen"]["engine"])
        self.assertEqual(older["after"],engine)
        self.assertEqual(sum(map(len,older["evidence"].values())),260)
        self.assertEqual(older["files"],260)

    def test_native_paths_and_direct_edges_have_distinct_denominators(self):
        dev = read("native-dev-argument_sources")
        held = read("native-holdout-argument_sources")
        self.assertEqual(dev["responses"],self.first["native-sources/first"]["responses"])
        self.assertEqual(dev["counts"],dict(closed=34,open=24,unsupported=4,bounded=4))
        self.assertEqual(dev["totals"]["edges"],dict(total=90,hit=62,extra=0,missed=28))
        self.assertEqual(dev["totals"]["routes"],dict(total=88,hit=84,extra=0,missed=4))
        self.assertEqual(read("native-dev-callers")["totals"]["edges"]["hit"],90)
        self.assertEqual(held["counts"],dict(closed=17,open=32))
        refs = native_sources.inventory(ROOT/"native_sources_holdout.json")
        self.assertEqual(held["inventory"],refs["digest"])
        self.assertEqual(held["responses"],self.first["native-sources/held-candidate-argument_sources"]["responses"])
        self.assertEqual(held["totals"]["prefixes"],dict(total=97,hit=97,extra=0,missed=0))
        for q,row in zip(refs["rows"],held["responses"],strict=True):
            self.assertEqual(native_sources.score(q,row["answer"]),row["scores"])

    def test_switch_routes_and_conditional_claims(self):
        for key in ("local-uses","switch-routes","switch-nested","doc-bindings",
                    "destructor-dispatch","serialization-methods"):
            self.assertTrue(self.panels[key]["sameAsReviewed"])
            self.assertFalse(self.panels[key]["errors"])
        nested = read("switch-nested")
        self.assertEqual(nested,self.first["switch-nested/first"])
        self.assertEqual(nested["counts"]["oldIdentical"],40)
        self.assertEqual(nested["counts"]["directExact"],254)
        answers = [r["response"] for r in nested["cases"].values()]
        conditional = [r for r in answers if "underNormalCalls" in r]
        self.assertEqual(len(conditional),48)
        self.assertTrue(all(not r["complete"] and not r["groups"] and
                            r["underNormalCalls"]["assumptions"] for r in conditional))
        trial = self.panels["switch-trial"]
        self.assertEqual(trial["first"],trial["routes"])
        for key,fp in (("routes",2),("graph",0)):
            result = trial[key]
            self.assertEqual(result["raw"]["fp"],60)
            self.assertEqual([result["combined"][x] for x in ("tp","fp","fn","tn")],[34,fp,0,60-fp])
            self.assertEqual((result["strictLines"],result["overlappingLines"]),(0,34))

    def test_extra_definitions_and_external_transfer(self):
        old = self.first["local-slots/old"]["answers"]
        current = read("local-slots")
        check = local_slots.score(local_slots.register(),current,old)
        self.assertEqual(check,self.panels["local-slots"])
        self.assertEqual(current,self.first["local-slots/first"]["answers"])
        self.assertEqual([check["overall"][k] for k in
                          ("fullProof","oldUnion","guardRefused","joinedReads","beyondUnion")],[225,208,91,73,17])
        self.assertFalse(check["losses"] or check["errors"])
        rows = self.panels["uses-trial"]["local_uses"]
        self.assertEqual(rows["lint"]["matchingEvents"],11)
        raw = rows["sard"]["queues"]["raw"]["matrix"]
        self.assertEqual(raw,rows["sard"]["queues"]["retain"]["matrix"])
        self.assertEqual([raw[x] for x in ("tp","fp","fn","tn")],[152,492,62,2])
        self.assertEqual(read("uses-trial")["results"],self.first["uses-trial/answers"]["results"])

    def test_declarations_and_selector_transport(self):
        final = read("examples")
        for name,missing in (("first",12),("fields",3)):
            item = self.first["declarations/"+name]
            self.assertEqual(item["sources"],path_examples.manifest())
            self.assertEqual(item["hits"],read("anchors"))
            self.assertEqual(item["roles"],read("components"))
            additions,stats = path_examples.tally(item["replies"],item["hits"],item["roles"])
            self.assertEqual((additions,stats),(item["added"],item["observed"]))
            self.assertEqual(stats["grades"]["unknown"],missing)
            self.assertEqual(sum(final[k]!=v for k,v in item["replies"].items()),missing)
        additions,stats = path_evidence.extend(ROOT)
        self.assertEqual(len(additions),23)
        self.assertEqual(stats["grades"],{"conditional":204,"role-conditional":27,"role-guard":7})
        self.assertEqual(stats["transport"]["totals"]["reached"],266)
        self.assertEqual(stats["transport"]["totals"]["unlabelled"],118)
        self.assertTrue(all(r["negativeRetained"]==r["negative"] for r in additions))
        table,rows = catalog.assemble(ROOT)
        self.assertEqual(catalog.export(table),(ROOT/"overview.csv").read_bytes())
        self.assertEqual(len(rows),366)
        self.assertEqual(catalog.summarize(table)["codes"],{"syntax":79,"fact":78,"scored":6,"open":794})

    def test_performance_recomputed_from_paired_raw_inputs(self):
        packets = [read("pr27-"+z) for z in "abcdefgh"]
        for group in packets:
            self.assertEqual(benchmark.stats(group["samples"]),group["stats"])
        for key in ("base","head"):
            values = sorted(r["pr"][0] for p in packets for r in p["samples"][key])
            self.assertEqual(read("verification27")["timing"]["pr"]["first"][key],
                             dict(medianMs=round(median(values),3),
                                  p95Ms=round(values[ceil(len(values)*.95)-1],3),samples=192))
