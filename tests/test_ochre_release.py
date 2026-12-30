"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study, tint_study, ruler_study, pastel_study, glaze_study, hue_study, ochre_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "23e332b498e07857dcc5640706120a7d5b0cc1ab4cac9a6889bbe9620e1e4021"


class OchreReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification69.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification69.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "01fd0bbf7cc62389016209c6806ff1f03d172b3c")
        self.assertEqual(self.packet["pilot"], "867fa1493def0e4ddbfa857acc0d012e2c88c018")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3680, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "5965c02b50f294ec6f817d07815a3db02c6a3454")
        self.assertEqual(self.packet["previousTree"], "e82f2815b716256ad25ce56080c2a9d6dad0e547")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr69-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior69.json")
        self.assertEqual((diff["before"], diff["after"]), (hue_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
        current = dict(samples=isolation_study.PANEL, engine=study.ENGINE,
                       comparison=read(isolation_study.ROOT / "checks.json")["comparison"])
        self.assertEqual(self.packet["matchingHashes"]["hash49"], sha256(_json(current)).hexdigest())
        last = dict(engine=study.ENGINE, observations={k: v[4] for k, v in brush_study.HISTORY.items()},
                    answers={k: v[3] for k, v in brush_study.HISTORY.items()})
        self.assertEqual(self.packet["matchingHashes"]["hash50"], sha256(_json(last)).hexdigest())
        old_palette = read(palette_study.ROOT / "checks.json")
        self.assertEqual(self.packet["matchingHashes"]["hash48"],
                         sha256(_json(dict(old_palette, engine=study.ENGINE))).hexdigest())
        previous = read(nest_study.ROOT / "checks.json")
        self.assertEqual(self.packet["matchingHashes"]["hash47"],
                         sha256(_json(dict(previous, engine=study.ENGINE))).hexdigest())
        for tag, module in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                            ("42", stable_study), ("43", branch_study)):
            for name, sha in self.packet["protected"][tag].items():
                if name == "summary.json":
                    original = read(module.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(module.ROOT / name), sha)

        panels = dict(engine=study.ENGINE, panels=pending_study.observations())
        self.assertEqual(self.packet["matchingHashes"]["hash51"], sha256(_json(panels)).hexdigest())
        checks = dict(read(tiles_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash52"], sha256(_json(checks)).hexdigest())
        checks = dict(read(chalk_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash53"], sha256(_json(checks)).hexdigest())
        checks = dict(read(picks_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash54"], sha256(_json(checks)).hexdigest())
        checks = dict(read(swatch_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash55"], sha256(_json(checks)).hexdigest())
        checks = dict(read(pair_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash56"], sha256(_json(checks)).hexdigest())
        checks = dict(read(badge_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash57"], sha256(_json(checks)).hexdigest())
        checks = dict(read(reuse_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash58"], sha256(_json(checks)).hexdigest())
        checks = dict(read(axis_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash59"], sha256(_json(checks)).hexdigest())
        checks = dict(read(gouache_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash60"], sha256(_json(checks)).hexdigest())
        checks = dict(read(pigment_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash61"], sha256(_json(checks)).hexdigest())
        checks = dict(read(number_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash62"], sha256(_json(checks)).hexdigest())
        checks = dict(read(wire_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash63"], sha256(_json(checks)).hexdigest())
        checks = dict(read(tint_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash64"], sha256(_json(checks)).hexdigest())
        checks = dict(read(ruler_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash65"], sha256(_json(checks)).hexdigest())
        checks = dict(read(pastel_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash66"], sha256(_json(checks)).hexdigest())
        checks = dict(read(glaze_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash67"], sha256(_json(checks)).hexdigest())
        checks = dict(read(hue_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash68"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash69"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (448, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rule"], new["rule"])
        probe = study.study
        self.assertEqual(new["rule"], sha256(probe.finite_positions.render(probe.RULES)).hexdigest())
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))

    def test_answers_and_guards(self):
        report = study.observations()
        self.assertEqual((report["positions"], report["targets"]), (8487, 448))
        self.assertEqual(len(report["records"]), 448)
        rows = [report["total"], report["cohorts"]["number"], report["cohorts"]["text"],
                report["splits"]["calibration"], report["splits"]["holdout"]]
        for row, regular, protect, old, visible in zip(
                rows, (384, 240, 144, 256, 128), (64, 40, 24, 32, 32),
                (9, 9, 0, 6, 3), (346, 212, 134, 230, 116), strict=True):
            self.assertEqual((row["regular"], row["protection"], row["regressions"]), (regular, protect, 0))
            self.assertEqual(row["before"], dict(exact=old, wrong=0, unknown=regular-old, missed=0,
                             visible=visible, TP=regular//2, FP=regular//2, TN=0, FN=0,
                             refused=protect, guardFailures=0))
            self.assertEqual(row["after"], dict(exact=regular, wrong=0, unknown=0, missed=0,
                             visible=regular, TP=regular//2, FP=0, TN=regular//2, FN=0,
                             refused=protect, guardFailures=0))
        for cohort, size in (("number", 10), ("text", 6)):
            languages = report["languages"][cohort]
            self.assertEqual(len(languages), size)
            for row in languages.values():
                self.assertEqual((row["after"]["exact"], row["after"]["refused"]), (24, 4))
        self.assertEqual(len(study.study.project(report)), 6)

    def test_catalog_is_additive(self):
        from evaluation.quality import catalog, equivalent

        rows, facts = catalog.assemble(ROOT)
        before = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        cells = study.study.project(study.observations())
        additions = {(c["cwe"], c["language"]): c for c in cells}
        self.assertEqual((len(cells), len(additions)), (6, 6))
        self.assertFalse(additions.keys() & before.keys())
        self.assertEqual(facts, {**before, **additions})
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        current, last = catalog.summarize(rows), read(study.previous.ROOT / "census.json")
        for key, data in current.items():
            self.assertEqual(_json(data), _json(read(ROOT / "census.json")[key]))
        self.assertEqual(current["current"], 957)
        self.assertEqual(current["cells"]["fact"], last["cells"]["fact"] + len(additions))
        self.assertEqual(current["cells"]["open"], last["cells"]["open"] - len(additions))
        self.assertEqual(current["anyExercise"], last["anyExercise"] + 1)
        self.assertEqual(equivalent._read(ROOT)[0], study.ENGINE)
        for cell in cells:
            lang = cell["language"]
            item = catalog.lookup(cell["cwe"], lang, ROOT)
            self.assertEqual(item["sourceFacts"], cell)
            path, rules = study.rules(ROOT, lang)
            self.assertEqual(item["rules"], rules)
            self.assertEqual((scaling.HERE.parents[1] / item["pack"]).read_bytes(),
                             (ROOT / path).read_bytes())

    def test_new_records_have_unique_provenance(self):
        from evaluation.quality import provenance as history

        facts = history.entries(ROOT)
        summary = history.summary(facts, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]),
                         (732, 118))
        self.assertEqual(summary["selection"]["syntax-check"], 616)
        self.assertEqual(len(summary["firstTables"]), 29)
        self.assertEqual(summary["supplementalRecords"], 2)
        prior = history.entries(study.previous.ROOT)
        self.assertEqual([row for row in facts if row["contract"] != "declared-drawing-node-name"], prior)
        new = [row for row in facts if row["contract"] == "declared-drawing-node-name"]
        self.assertEqual(len(new), 6)
        for row in new:
            self.assertEqual(row["cwe"], 1051)
            self.assertEqual(row["firstTable"], "evaluation/quality/results/ochre/facts.csv")
            self.assertEqual(row["study"], "evaluation/quality/ochre.md")
            self.assertEqual(row["tableSha256"], digest(ROOT / "facts.csv"))
            self.assertEqual(row["selection"], "syntax-check")
        self.assertEqual(history.lookup(1051, "python", ROOT)["factHistory"]["contract"], "declared-drawing-node-name")
