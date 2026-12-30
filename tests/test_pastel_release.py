"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study, tint_study, ruler_study, pastel_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "4bc4193cc0d47e4054438e00aeb58eb2da427768c2dcb3d1dcfdde52114d5768"


class PastelReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification66.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification66.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "8126bef267d8fd258c9e2740159f43ac064a89d3")
        self.assertEqual(self.packet["pilot"], "2b33a957e189aa68733fb0f69d657016e5d70a78")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3610, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "85b0d1b8572a60cde2aee592b3510083b0b2016b")
        self.assertEqual(self.packet["previousTree"], "69f249d6dac585c5c9cbfe420c524f1519fb9340")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr66-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior66.json")
        self.assertEqual((diff["before"], diff["after"]), (ruler_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash66"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (280, 24))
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
        self.assertEqual((report["positions"], report["targets"]), (1670, 280))
        self.assertEqual(report["edges"], {"before": 0, "after": 972})
        self.assertEqual(report["checkedWitnesses"], 864)
        self.assertEqual(report["witnessDifferences"], [])
        self.assertEqual(len(report["languages"]), 10)
        old, new = (report["total"]["regular"][arm] for arm in ("before", "after"))
        fields = ("exact", "wrong", "unresolved", "missed", "sent", "TP", "FP", "TN", "FN")
        self.assertEqual(tuple(old[k] for k in fields), (0, 0, 240, 0, 240, 178, 62, 0, 0))
        self.assertEqual(tuple(new[k] for k in fields), (216, 0, 24, 0, 185, 178, 7, 55, 0))
        for kind, count in zip(("all", "mixed", "none"), (55, 120, 41), strict=True):
            self.assertEqual(new["confusion"][kind][kind], count)
        for lang, score in report["languages"].items():
            with self.subTest(language=lang):
                self.assertEqual(score["regular"]["after"]["regressions"], 0)
                self.assertEqual(score["regular"]["after"]["exact"], 0 if lang == "go" else 24)
                self.assertEqual(score["regular"]["after"]["unresolved"], 24 if lang == "go" else 0)
                for arm in ("before", "after"):
                    self.assertEqual(score["protection"][arm],
                                     dict(total=4, refused=4, missed=0, wrong=0, regressions=0))
        self.assertEqual({f["language"] for f in study.study.project(report)}, set(report["languages"]) - {"go"})

    def test_catalog_is_additive(self):
        from evaluation.quality import catalog, equivalent

        rows, facts = catalog.assemble(ROOT)
        before = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        cells = study.study.project(study.observations())
        additions = {(c["cwe"], c["language"]): c for c in cells}
        self.assertEqual((len(cells), len(additions)), (9, 9))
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

        from evaluation.quality import catalog, fact_history as archive

        self.assertEqual(len(archive.entries()), 717)
        self.assertEqual(digest(scaling.HERE / "fact_history.py"),
                         "789163cfe2d353da3dd9546c8956668f478b5b2a0bddcbaefdc70ee4c3e40052")
        if ROOT == catalog.CURRENT:
            self.assertEqual(history.entries(), history.entries(ROOT))
            self.assertEqual(history.lookup(1091, "python"), history.lookup(1091, "python", ROOT))
            self.assertEqual(catalog.assemble(), catalog.assemble(ROOT))
        facts = history.entries(ROOT)
        summary = history.summary(facts, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]),
                         (726, 117))
        self.assertEqual(summary["selection"]["syntax-check"], 610)
        self.assertEqual(len(summary["firstTables"]), 28)
        self.assertEqual(summary["supplementalRecords"], 2)
        prior = history.entries(study.previous.ROOT)
        self.assertEqual([row for row in facts if row["contract"] != "explicit-last-use-finalization"], prior)
        new = [row for row in facts if row["contract"] == "explicit-last-use-finalization"]
        self.assertEqual(len(new), 9)
        for row in new:
            self.assertEqual(row["cwe"], 1091)
            self.assertEqual(row["firstTable"], "evaluation/quality/results/pastel/facts.csv")
            self.assertEqual(row["study"], "evaluation/quality/pastel.md")
            self.assertEqual(row["tableSha256"], digest(ROOT / "facts.csv"))
            self.assertEqual(row["selection"], "syntax-check")
        self.assertEqual(history.lookup(1091, "python", ROOT)["factHistory"]["contract"], "explicit-last-use-finalization")
