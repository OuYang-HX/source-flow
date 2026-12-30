"""Recompute historical first answers, published inventories and paired costs."""
from collections import Counter
from hashlib import sha256
import json
import math
import statistics
import unittest

from evaluation.quality import (benchmark, catalog, equivalent, evidence, replay_compare,
                                review_cost, route_evidence, routes)

ROOT = evidence.ROOT / "results" / "routes"


def read(key):
    return json.loads((ROOT / (key+".json")).read_bytes())


def _original(name, old):
    packet = read(name)
    if name in ("event_protocol", "assertion_paths"):
        packet = routes.expand(routes.assertions if name == "assertion_paths" else routes.events, packet)
    if old["headers"]:
        packet.update(old["headers"])
    for section, edit in old["changes"].items():
        restored = []
        for row in packet[section]:
            if name == "exception_routes" and row["key"] in edit["ids"]:
                assert row["lang"] == "java" and row["grade"] == "exact"
                row["answer"]["assumptions"] = edit["old"]
                restored.append(row["key"])
            elif name == "assertion_paths" and row["id"] in edit["ids"]:
                for key in ("fact", "repeat"):
                    assert not row[key]["complete"]
                    row[key]["reasons"] = edit["old"]
                restored.append(row["id"])
        if restored != edit["ids"]:
            raise ValueError("unexpected historical changes")
    if name == "pointer":
        packet["reports"] = {int(k): v for k, v in packet["reports"].items()}
    encode = {"ascii-lf": routes.events.encode, "utf8": routes.modules.encode,
              "pretty-lf": routes._json, "pretty": lambda x: json.dumps(x, sort_keys=True, indent=2).encode()}
    return encode[old["encoding"]](packet)


class RoutesRelease(unittest.TestCase):
    def test_cross_platform_inventory_and_baselines(self):
        receipt = read("verification21")
        self.assertEqual((receipt["testsRun"], receipt["skipped"]), (1775, 0))
        self.assertEqual(Counter(p["os"] for p in receipt["platforms"]), {"Linux": 2, "Windows": 1})
        files = receipt["files"] | receipt["sameFiles"]
        self.assertEqual(len(receipt["sameFiles"]), 19)
        self.assertEqual(set(files) | {"verification21.json"},
                         {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()})
        for k, h in files.items():
            self.assertEqual(sha256((ROOT/k).read_bytes()).hexdigest(), h, k)
        for part, engine, count in (("", receipt["currentEngineSha256"], 13),
                                    ("baseline-0.19", routes.REFERENCES["0.19"], 3),
                                    ("baseline-0.20", routes.REFERENCES["0.20"], 5)):
            folder = ROOT/part
            summary = json.loads((folder/"summary.json").read_bytes())
            self.assertEqual(summary["lock"], routes.manifest())
            version, files = equivalent._read(folder)
            self.assertEqual((version, len(files)), (engine, count))
        self.assertEqual(len(receipt["runs"]), 3)
        baseline = read("../origins/verification20")["runs"][0]
        for run in receipt["runs"]:
            self.assertEqual(run["recount"], baseline["recount"])
            self.assertEqual(run["trace"], dict(baseline["trace"], engineSha256=receipt["currentEngineSha256"]))

    def test_unchanged_previous_responses(self):
        old = read("../origins/unchanged20")
        record = read("unchanged21")
        self.assertEqual((record["files"], record["before"], record["after"]),
                         (176, old["after"], read("summary")["engineSha256"]))
        before = dict(old["evidence"], origins=read("../origins/summary")["evidence"])
        for panel, prior in before.items():
            entries = record["evidence"][panel]
            self.assertEqual(prior.keys(), entries.keys())
            changed = {k for k in entries if entries[k] != prior[k]}
            replacements = record["normalized"].get(panel, {})
            self.assertEqual(changed, replacements.keys())
            for name, step in replacements.items():
                self.assertEqual(step["before"], prior[name])
                self.assertTrue(step["fields"])
                if panel == "origins":
                    _, verified = replay_compare._normalize(ROOT.parent/panel, name, record["before"])
                    self.assertEqual(verified, step["fields"])

    def test_first_responses_and_protected_queries(self):
        initial = read("first")
        self.assertEqual(len(initial), 8)
        for name, record in initial.items():
            self.assertEqual(sha256(_original(name, record)).hexdigest(), record["sha256"], name)
        summary = read("summary")["panels"]
        self.assertEqual(summary["object_paths"]["grades"], {"exact": 92, "protected": 17})
        self.assertEqual(summary["module_bindings"], {"conditional": 52, "protected": 30})
        self.assertEqual(summary["declaration_binding"]["panel"], {"conditional": 40, "protected": 41})
        for name, mod in (("assertion_paths", routes.assertions), ("event_protocol", routes.events)):
            packet = routes.expand(mod, read(name))
            self.assertEqual(mod.score(mod.freeze()[1], packet), summary[name]["score"])
            self.assertEqual(Counter(read(name+"-access")), summary[name]["access"])

    def test_separate_external_assumptions(self):
        result = read("summary")["external"]
        objects = result["pointer"]
        self.assertEqual((objects["gained"], objects["lost"], objects["conflicts"]), (25, 0, 0))
        self.assertEqual((sum(objects["matrix"]["reconciled"].values()), sum(objects["inapplicable"].values())),
                         (74, 46))
        self.assertEqual(objects["matrix"]["reconciled"],
                         {"alias/alias": 17, "alias/unknown": 9, "distinct/distinct": 30, "distinct/unknown": 18})
        rows = result["mypy"]["combined"]
        self.assertEqual(sum(r["lines"] for r in rows.values()), 112)
        self.assertEqual(rows["silent"]["status"], {"assigned": 16, "mixed": 1, "unknown": 9})

    def test_new_cells_and_full_denominators(self):
        additions, detail = route_evidence.extend(ROOT)
        self.assertEqual((len(additions), detail["distinctSelections"]), (47, 487))
        self.assertEqual(detail["controls"], {"exception-boundary": 22})
        self.assertEqual(detail["transport"]["totals"], dict(inputs=509, complete=509, candidates=3591,
                                                             required=1562, reached=1562, unlabelled=2029))
        _, previous = catalog.assemble(ROOT.parent/"origins")
        table, current = catalog.assemble(ROOT)
        self.assertEqual(current, dict(previous) | {(r["cwe"], r["language"]): r for r in additions})
        self.assertEqual(catalog.export(table), (ROOT/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"], dict(syntax=79, fact=51, scored=6, open=821))
        self.assertFalse(any(n == 617 for n, _ in current))

    def test_paired_costs_and_digest_stability(self):
        for name in ("review-routesengine", "review21-pilot1"):
            packet = read(name)
            self.assertEqual(review_cost.summarize(packet["pairs"]), packet["stats"])
            self.assertEqual([r["case"] for r in packet["stats"]], read("review-registration21")["sets"])
        rows = [read("timing-routesengine-pin-"+k) for k in "ab"]
        for row in rows:
            self.assertEqual(benchmark.stats(row["samples"]), row["stats"])
        for name, modes in read("verification21")["timing"].items():
            for mode, keys in modes.items():
                for key, measured in keys.items():
                    col = int(mode == "repeat")
                    values = sorted(r[name][col] for x in rows for r in x["samples"][key])
                    self.assertEqual(measured, dict(samples=48, medianMs=round(statistics.median(values), 3),
                                                    p95Ms=round(values[math.ceil(.95*len(values))-1], 3)))
