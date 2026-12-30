"""The earlier responses, lost prefixes and missing positions remain part of the denominator."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from statistics import median
import unittest

from evaluation.quality import (argument_shape, argument_sources, benchmark, catalog, equivalent,
                                overload_trial, position_evidence, positions, projection_cost, relations)

ROOT = positions.FROZEN
NUMERIC = ROOT.parent/"numeric"
PREVIOUS = ROOT.parent/"relations"


def read(name,root=ROOT):
    return json.loads((root/(name+".json")).read_bytes())


class PositionRelease(unittest.TestCase):
    def test_response_integrity_on_all_platforms(self):
        receipt = read("verification26")
        lock = positions.registration()
        engine,files = equivalent._read(ROOT)
        self.assertEqual(lock["frozen"]["engine"],engine)
        self.assertEqual(lock["identity"],receipt["registration"])
        self.assertEqual(receipt["currentEngineSha256"],engine)
        self.assertEqual((receipt["testsRun"],receipt["success"],receipt["skipped"]),(2105,True,0))
        self.assertEqual(Counter(x["os"] for x in receipt["platforms"]), {"Linux":2,"Windows":1})
        self.assertEqual((len(files),len(receipt["sameFiles"])),(12,17))
        self.assertEqual(receipt["sameFiles"] | files,receipt["sameFiles"])
        self.assertEqual((read("equivalent-26")["files"],read("equivalent-26")["after"]),(217,engine))
        combined = receipt["files"] | receipt["sameFiles"]
        self.assertEqual({p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()},
                         combined.keys() | {"verification26.json"})
        for file,expected in combined.items():
            self.assertEqual(sha256((ROOT/file).read_bytes()).hexdigest(),expected,file)

    def test_original_order_misses_and_stage_differences(self):
        history = positions.historical()
        current = {key:read(key) for key in ("arity","slots","fields","routes","go","upstream","keys","inputs")}
        positions.comparison(current,history)
        for name,arm in (("slots","candidate"),("inputs","checked"),("arity","optimized")):
            previous = history[name]["first"]
            last = history[name][arm]
            self.assertEqual({k for k in previous if previous[k]!=last.get(k)}-
                             {"timesMs","engine","coldNs","repeatNs","reverse"},set())
        raw = history["fields"]["old"]
        revised = history["fields"]["baseline"]
        self.assertEqual({k for k,v in raw["cases"].items() if v!=revised["cases"][k]},{"syntax","escaped"})
        self.assertEqual(current["fields"]["counts"]["frontendRefused"],2)
        self.assertEqual(current["fields"]["counts"]["ordinaryEdgeTP"],81)
        self.assertEqual(history["go"]["old-upstream"]["counts"],dict(projected=2,unresolved=3))
        self.assertEqual(current["upstream"]["counts"],dict(conditional=5))
        self.assertEqual(current["upstream"]["positions"],{"same/conditional":5})
        self.assertEqual(current["go"]["counts"],dict(conditional=73,protected=24))
        self.assertEqual(current["inputs"]["counts"],dict(exact=104,excluded=9,withheld=42))
        self.assertEqual(current["slots"]["comparison"],dict(satisfied=87,violated=63,unknown=10))
        totals = Counter()
        for k,n in current["keys"]["counts"].items():
            totals[k.split("-",1)[1]] += n
        self.assertEqual(totals,dict(satisfied=43,violated=50,withheld=75))
        values = argument_shape.compare(history["arity"]["baseline"],current["arity"])
        self.assertEqual(values["delta"],dict(unchangedValid=90,corrected=46,loaderRejected=32))
        self.assertTrue(values["fixed"] and values["original"] and values["slots"])

    def test_routes_do_not_replace_the_direct_edge_query(self):
        legacy = positions.historical()["routes"]["callers"]
        current = read("routes")
        for source,old in ((legacy,True),(current,False)):
            results = Counter()
            for q in argument_sources.cases():
                item = source["rows"][q["id"]]
                values = argument_sources.score(q,item["fact"],legacy=old)
                self.assertEqual(item["score"],values)
                results.update(values)
                if not old:
                    self.assertEqual(values["missing"],2 if values["pressure"] else 0)
                    self.assertEqual(values["edgeMissing"],values["missing"])
            self.assertEqual(dict(results),source["totals"])
        self.assertEqual((legacy["totals"]["edgeHit"],current["totals"]["edgeHit"]),(354,342))
        result = current["totals"]
        self.assertEqual([result[k] for k in ("hit","missing","extra","exact","overclaim")],[372,12,0,108,0])

    def test_constrained_results_are_not_all_return_witnesses(self):
        self.assertEqual(read("overloads"),overload_trial.history("candidate"))
        values = read("overloads")["score"]["totals"]
        self.assertEqual((values["answered"],values["protected"],values["returnPosition"]),(264,72,191))
        first = read("numeric-diff-26")
        self.assertEqual(first["unchanged"],26)
        self.assertEqual(set(first["changes"]),{"adapted-development.json"})
        changed = first["changes"]["adapted-development.json"]
        self.assertEqual(len(changed),2)
        old = {r["id"]:r for r in read("adapted-development",NUMERIC)}
        for row in changed:
            self.assertEqual(row["before"],old[row["id"]])
            fact = row["before"]["first"]["facts"]["inferred_constraints"]
            self.assertIsNone(fact["storageType"])
            fact["storageType"] = "int"
            self.assertEqual(row["after"],row["before"])
        engine,files = equivalent._read(ROOT/"projections")
        self.assertEqual(len(files),4)
        self.assertEqual(first["after"],engine)
        for group,n in (("dev",0),("sealed",7)):
            answers = read(group,ROOT/"projections")
            old = read(group,PREVIOUS)
            result = positions.projection_pair(group,old,answers)
            self.assertEqual(result,read(group+"-vs-25",ROOT/"projections"))
            self.assertEqual(result["changes"].get("new",0),n)
            self.assertEqual(len(result["details"]),n)
            self.assertEqual(set(result["changes"])-{"other","equal","new"},set())
            q,y = relations.oracle.freeze(group)
            base = read("reference/"+group,PREVIOUS)
            self.assertEqual(relations.oracle._score(q,y,answers,base),read(group+"-score",ROOT/"projections"))

    def test_thirteen_two_sided_new_cells(self):
        extra,details = position_evidence.extend(ROOT)
        self.assertEqual((len(extra),details["distinctSelections"]),(13,135))
        self.assertEqual(details["outcomes"],dict(conditional=135))
        self.assertEqual({item["cwe"] for item in extra},{235,236,685,687})
        self.assertEqual(details["transport"]["totals"],dict(inputs=135,complete=135,required=135,
                                                            reached=135,candidates=135,unlabelled=0))
        for row in extra:
            self.assertEqual((row["negativeRetained"],row["positiveMissed"]),(row["negative"],0))
        _,previous = catalog.assemble(NUMERIC)
        table,current = catalog.assemble(ROOT)
        self.assertEqual(current,previous | {(r["cwe"],r["language"]):r for r in extra})
        self.assertEqual(len(current)-len(previous),13)
        self.assertEqual(catalog.export(table),(ROOT/"overview.csv").read_bytes())
        summary = catalog.summarize(table)
        self.assertEqual(summary["codes"],dict(fact=72,syntax=79,scored=6,open=800))
        self.assertEqual(summary["cells"],dict(pair=666,fact=343,juliet=6,outside=263,open=9249))

    def test_raw_performance_and_evidence(self):
        receipt = read("verification26")
        pairs = []
        for k in (6,4):
            batch = read(f"projection26-{k}")
            self.assertEqual(projection_cost.summarize(batch["pairs"]),batch["stats"])
            pairs.extend(batch["pairs"])
        self.assertEqual((len(pairs),projection_cost.summarize(pairs)),(24,receipt["projections"]))
        batches = [read("pr26-"+k) for k in "abcdefgh"]
        for r in batches:
            self.assertEqual(benchmark.stats(r["samples"]),r["stats"])
        for group,phases in receipt["timing"].items():
            self.assertEqual(len({r[group][2] for p in batches for a in p["samples"].values() for r in a}),1)
            for phase,arms in phases.items():
                for name,totals in arms.items():
                    vals = sorted(r[group][int(phase=="repeat")] for p in batches for r in p["samples"][name])
                    self.assertEqual(totals,dict(samples=192,medianMs=round(median(vals),3),
                                                 p95Ms=round(vals[ceil(len(vals)*.95)-1],3)))
