"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "8bc132f47e203fe0d0b168399d58a46691442bf09e990fd263df03b30d67ecfa"


class BadgeReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification57.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification57.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "ab01c8458927573a87a350f0a2f326f895cc847f")
        self.assertEqual(self.packet["pilot"], "a57cd2ad05b86df3ad9b40e86d5c0e882826dd1b")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3424, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "0deda2b8a420d3e433225e1ebf1f331b91471cc8")
        self.assertEqual(self.packet["previousTree"], "6a779994fb02c50e49422d59ef1b3c4de6d52ff0")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr57-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior57.json")
        self.assertEqual((diff["before"], diff["after"]), (pair_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash57"], digest(ROOT / "checks.json"))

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
        self.assertEqual((report["positions"], report["targets"]), (1880, 280))
        self.assertEqual(report["edges"], {"before": 0, "after": 360})
        self.assertEqual(report["checkedWitnesses"], 910)
        self.assertEqual(report["witnessDifferences"], [])
        self.assertEqual(len(report["languages"]), 10)
        old, new = (report["total"]["regular"][arm] for arm in ("before", "after"))
        fields = ("exact", "wrong", "unresolved", "missed", "sent", "TP", "FP", "TN", "FN")
        self.assertEqual(tuple(old[k] for k in fields), (0, 0, 240, 0, 240, 160, 80, 0, 0))
        self.assertEqual(tuple(new[k] for k in fields), (240, 0, 0, 0, 160, 160, 0, 80, 0))
        for kind in ("all", "mixed", "none"):
            self.assertEqual(new["confusion"][kind][kind], 80)
        for lang, score in report["languages"].items():
            with self.subTest(language=lang):
                self.assertEqual(score["regular"]["after"]["regressions"], 0)
                self.assertEqual(score["regular"]["after"]["exact"], 24)
                for arm in ("before", "after"):
                    self.assertEqual(score["protection"][arm],
                                     dict(total=4, refused=4, missed=0, wrong=0, regressions=0))

    def test_catalog_is_additive(self):
        from evaluation.quality import catalog, equivalent

        rows, facts = catalog.assemble(ROOT)
        before = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        cells = study.study.project(study.observations())
        additions = {(c["cwe"], c["language"]): c for c in cells}
        self.assertEqual((len(cells), len(additions)), (10, 10))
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
