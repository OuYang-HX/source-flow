"""Check the published measurements without downloading or executing a fixture."""
from collections import Counter
from hashlib import sha256
import json
import unittest

from evaluation.quality import benchmark, catalog, equivalent, evidence, selected_evidence, use_cost

ROOT = evidence.ROOT / "results" / "selected"


def read(name):
    return json.loads((ROOT / (name+".json")).read_bytes())


def digest(name):
    return sha256((ROOT / name).read_bytes()).hexdigest()


class SelectedRelease(unittest.TestCase):
    def test_protocol_history_and_complete_ledgers(self):
        receipt = read("verification19")
        self.assertEqual(digest("verification19.json"), "175efcb20b4119517a42b0a99ee0b7ae5d097db0693e54b7547e970d1c7c991c")
        self.assertEqual((receipt["testsRun"], receipt["skipped"]), (1627, 0))
        self.assertEqual(Counter(row["os"] for row in receipt["platforms"]), {"Linux": 2, "Windows": 1})
        for key, value in receipt["sameFileDigests"].items():
            self.assertEqual(digest(key+".json"), value)
        for filename, expected in receipt["files"].items():
            self.assertEqual(digest(filename), expected)
        earlier = read("first")
        self.assertEqual(len(earlier), 26)
        for filename, expected in earlier.items():
            self.assertEqual(digest("first/"+filename), expected)
        self.assertEqual(read("first/sql-first")["totals"]["misaligned"], 35)
        self.assertEqual(read("first/positional-base")["knownSlots"]["contract"], 0)
        recorded, files = equivalent._read(ROOT)
        self.assertEqual((recorded, len(files)), (receipt["currentEngineSha256"], 27))
        unchanged = read("unchanged19")
        self.assertEqual(unchanged["after"], recorded)
        self.assertEqual(unchanged["files"], sum(map(len, unchanged["evidence"].values())))
        self.assertEqual(unchanged["files"], 140)
        self.assertEqual(read("first/order-base")["derived"]["counts"]["correct"], 648)

    def test_position_level_effect_and_misses(self):
        s = read("summary")
        self.assertEqual(s["panels"]["ecma_effects_oracle"]["outcomes"],
                         {"correct": 271, "guard-direction": 3, "guarded": 26, "wrong-position": 6})
        scored = s["external"]["public_js_writes"]["facts"]
        for kind, mode, tp, fp in (("obligations", "raw", 20, 2), ("uses", "raw", 0, 0),
                                   ("use_paths", "raw", 22, 2), ("use_paths", "rawIncludingConditions", 39, 5)):
            counts = scored[kind][mode]["positions"]
            self.assertEqual((counts["targets"], counts["labelled"], counts["silent"]), (231, 44, 187))
            self.assertEqual((counts.get("tp", 0), counts["fn"], counts.get("fp", 0)), (tp, 44-tp, fp))
        first = read("first/eslint-wider-first")["totals"]["uses"]["rawIncludingConditions"]["positions"]
        self.assertEqual((first["tp"], first["fp"]), (38, 4))
        self.assertEqual(s["llvm"]["sites"], 39)
        self.assertEqual(s["llvm"]["changes"], [])

    def test_coverage_keeps_every_prior_cell_and_excludes_duplicated_queries(self):
        extra, metadata = selected_evidence.extend(ROOT)
        self.assertEqual((len(extra), metadata["distinctSelections"]), (14, 450))
        old, previous = catalog.assemble(ROOT.parent / "portable")
        table, measured = catalog.assemble(ROOT)
        self.assertEqual(len(old), len(table))
        self.assertEqual(dict(previous) | {(r["cwe"], r["language"]): r for r in extra}, measured)
        self.assertEqual(catalog.export(table), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(table)["codes"], {"syntax": 79, "fact": 44, "scored": 6, "open": 828})
        for num, lang in ((187, "python"), (683, "go"), (696, "C++")):
            self.assertEqual(catalog.lookup(num, lang, ROOT)["exerciseStatus"], "fact")
        self.assertEqual(catalog.lookup(1098, "cpp", ROOT)["exerciseStatus"], "open")

    def test_cost_samples_and_exact_evidence(self):
        for key in ("a", "b"):
            data = read("timing-selectedengine-pin-"+key)
            self.assertEqual(benchmark.stats(data["samples"]), data["stats"])
        report = read("use-cost19")
        self.assertEqual(report["rounds"], 24)
        for group in report["sets"]:
            for kind, raw in group["samples"].items():
                self.assertEqual(len(raw), report["rounds"])
                self.assertEqual(use_cost._stats(raw), group["stats"][kind])
        for kind in ("updates", "branches", "loop"):
            example = use_cost.generate(kind, 28, 36, "js")
            before, after = [use_cost.observe(example, indexed) for indexed in (False, True)]
            self.assertEqual(before[1:], after[1:])
