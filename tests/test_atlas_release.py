"""Offline checks for the combined 0.70 comparison, including the two ineligible groups."""
from hashlib import sha256
from unittest import TestCase

from evaluation.quality import atlas, atlas_catalog, atlas_cost, catalog, ochre_study, provenance
from evaluation.quality.replay import _json
from evaluation.quality.scaling import HERE, digest, read

ROOT = atlas.ROOT
RECEIPT = "f12483e76117f325950c7f15ba870dc6e924623ba6ce4ac035b715aca7bc95d9"


class AtlasReleaseTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = read(ROOT / "verification.json")
        cls.results = atlas.observations(ROOT)

    def test_materials(self):
        self.assertEqual(digest(ROOT / "verification.json"), RECEIPT)
        self.assertEqual(self.proof["engineTree"], "79a0f2282df2ef45cc60d1347e2d493a986136b1")
        for key, parent in (("experiments", HERE.parents[1]), ("files", ROOT)):
            for name, checksum in self.proof[key].items():
                self.assertEqual(digest(parent / name), checksum, name)
        self.assertEqual(len(self.proof["history"]), 38)
        checks, controls = atlas.metadata(ROOT)
        self.assertEqual(controls["engine"], self.proof["baseline"])
        self.assertEqual(self.proof["engine"], checks["engine"])
        self.assertNotEqual(self.proof["prior"], self.proof["engine"])
        for name, checksum in self.proof["current"].items():
            self.assertEqual(digest(ROOT / (name + ".json")), checksum)
        for name, checksum in self.proof["first"].items():
            self.assertEqual(checksum, atlas._hash(dict(checks, engine=self.proof["prior"]))
                             if name == "checks" else self.proof["current"][name])

    def test_controlled_review(self):
        report = self.results["sketch"]
        for section, size in [(report["total"], 240), (report["groups"]["split"]["heldout"], 80)]:
            before, after = section["before"], section["after"]
            self.assertEqual((before["pending"], before["fp"]), (size, size // 2))
            self.assertEqual((after["pending"], after["tp"], after["unresolved"]),
                             (size // 2, size // 2, size // 4))
            for key in ("fp", "fn", "missed", "unexpected", "unsafeSuppression", "regressions"):
                self.assertEqual(after[key], 0)
        self.assertEqual(self.results["sienna"]["totals"]["after"],
                         dict(exact=6236, wrong=0, unresolved=767, unlocated=0))
        text = self.results["tempera"]["total"]["after"]
        self.assertEqual((text["exact"], text["TP"], text["refused"]), (120, 60, 24))

    def test_refusals_and_additions(self):
        for name, failures in (("mica", 2), ("ivory", 4)):
            self.assertEqual(self.results[name]["total"]["after"]["guardFailures"], failures)
            self.assertEqual(atlas._project(name, self.results[name]), [])
        cells = read(ROOT / "projection.json")
        self.assertEqual([(c["cwe"], c["language"]) for c in cells],
                         [(1067, "sql"), (1091, "go"), (1110, "java"), (1110, "python")])
        for cell in cells:
            key = cell["cwe"], cell["language"]
            item = catalog.lookup(*key, ROOT)
            self.assertEqual(item["sourceFacts"], cell)
            path, rules = atlas_catalog.rules(ROOT, *key)
            self.assertEqual(item["rules"], rules)
            self.assertEqual(HERE.parents[1] / item["pack"], ROOT / path)
        self.assertEqual(catalog.lookup(1091, "python", ROOT), catalog.lookup(1091, "python", ochre_study.ROOT))

    def test_history(self):
        rows, facts = catalog.assemble(ROOT)
        census = catalog.summarize(rows)
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(len(facts), 736)
        self.assertEqual(census["codes"], dict(open=752, fact=119, syntax=79, scored=7))
        history = provenance.entries(ROOT)
        summary = provenance.summary(history, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]), (736, 120))
        self.assertEqual(summary["selection"]["syntax-check"], 620)
        self.assertEqual(len(summary["firstTables"]), 30)
        self.assertEqual(summary["supplementalRecords"], 2)
        self.assertEqual([r for r in history if r["study"] != "evaluation/quality/atlas.md"],
                         provenance.entries(ochre_study.ROOT))

    def test_all_timing_groups_were_preserved(self):
        verified = self.proof["verifiedHosts"]
        self.assertEqual([verified[h]["os"] for h in atlas_cost.HOSTS], ["Linux", "Linux", "Windows"])
        costs = read(ROOT / "timings.json")
        self.assertEqual(set(costs), set(atlas_cost.HOSTS))
        for host, values in costs.items():
            self.assertEqual(sha256(_json(values)).hexdigest(), verified[host]["timings"])
            self.assertEqual(set(values["sameRequests"]), set(atlas_cost.SHARED))
            self.assertEqual(set(values["differentOptions"]), set(atlas_cost.CHOICES))
            self.assertEqual("pr" in values, host == atlas_cost.HOSTS[0])
        for row in costs["linux-a"]["pr"]["pr"]["first"].values():
            self.assertEqual(row["samples"], 192)
