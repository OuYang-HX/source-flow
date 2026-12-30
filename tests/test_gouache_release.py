"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "0fe86cc98dd34ce9a3e01f47f8e20d9e512e17f59efb4ec744405efa3824ba19"


class GouacheReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification60.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification60.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "cba879c347bcdc3905823495ccf19a48e696af92")
        self.assertEqual(self.packet["pilot"], "fe477eba4ebf92118ab8687f386f1caab5dbc251")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3483, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "17fa02a6724a4a134a1cf346d32e77a0953b933f")
        self.assertEqual(self.packet["previousTree"], "c974b92348e83d4241b77cae6b5b950b524d869b")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr60-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior60.json")
        self.assertEqual((diff["before"], diff["after"]), (axis_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash60"], digest(ROOT / "checks.json"))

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
        self.assertEqual((report["positions"], report["targets"], report["witnesses"]), (770, 280, 558))
        self.assertEqual(len(report["languages"]), 10)
        old, new = (report["total"]["regular"][arm] for arm in ("before", "after"))
        fields = ("exact", "wrong", "unknown", "missed", "TP", "FP", "TN", "FN")
        self.assertEqual(tuple(old[k] for k in fields), (0, 0, 240, 0, 110, 130, 0, 0))
        self.assertEqual(tuple(new[k] for k in fields), (216, 0, 24, 0, 110, 13, 117, 0))
        for lang, score in report["languages"].items():
            with self.subTest(language=lang):
                self.assertEqual(score["regular"]["regressions"], 0)
                self.assertEqual(score["regular"]["after"]["exact"], 0 if lang == "go" else 24)
                self.assertEqual(score["protection"]["regressions"], 0)
                for arm in ("before", "after"):
                    self.assertEqual(score["protection"][arm], dict(refused=4, missed=0, overclaimed=0))
        self.assertEqual({cell["language"] for cell in study.study.project(report)},
                         report["languages"].keys() - {"go"})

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

    def test_all_facts_link_to_their_first_publication(self):
        import csv
        import io
        from evaluation.quality import catalog, fact_history as history

        rows = history.entries(ROOT)
        summary = history.summary(rows, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]), (717, 116))
        self.assertEqual(summary["supplementalRecords"], 2)
        self.assertEqual(summary["selection"], {"given-position": 88, "design": 12, "graph": 8,
                                                "syntax-check": 601, "prior-check": 8})
        self.assertEqual(len(summary["firstTables"]), 27)
        expected = catalog._published(ROOT)
        self.assertEqual(set(expected), {(r["cwe"], r["language"]) for r in rows})
        data = list(csv.DictReader(io.StringIO(history.export(rows).decode())))
        self.assertEqual(data, [{k: str(v) for k, v in row.items()} for row in rows])
        parents = {}
        for row in data:
            table = scaling.HERE.parents[1] / row["firstTable"]
            if table not in parents:
                with table.open(encoding="utf-8", newline="") as stream:
                    parents[table] = digest(table), list(csv.DictReader(stream))
            sha, records = parents[table]
            self.assertEqual(sha, row["tableSha256"])
            first = records[int(row["dataRow"])-1]
            self.assertEqual({k: row[k] for k in first}, first)
            self.assertTrue((scaling.HERE.parents[1] / row["study"]).is_file())
        self.assertEqual(len(history.entries(study.previous.ROOT)), 708)

    def test_missing_or_changed_history_is_rejected(self):
        from evaluation.quality import fact_history as history
        first = {(456, "c"): dict(positive=1)}
        for other in ({}, {(456, "c"): dict(positive=2)}):
            with self.assertRaises(ValueError):
                history._check_transition(first, other)
        with self.assertRaises(ValueError):
            history._selection("by-contract", {"contract": "unregistered"})
        item = history.lookup(834, "py", ROOT)
        self.assertEqual(item["factHistory"]["contract"], "explicit-iteration-limit")
        self.assertEqual(len(item["supplementalFacts"]), 1)
        self.assertEqual(item["factHistory"]["selection"], "given-position")
        self.assertIsNone(history.lookup(372, "go", ROOT)["factHistory"])
        self.assertEqual(history.lookup(908, "js", ROOT)["factHistory"]["selection"], "syntax-check")
        self.assertEqual(history.lookup(1047, "java", ROOT)["factHistory"]["selection"], "graph")

    def test_frozen_secondary_go_sources(self):
        from collections import Counter
        from evaluation.quality import gouache_go as second

        self.assertEqual(digest(second.ROOT / "checks.json"), "c66700c06e32076100bc6d4f95c62025397e36b8421d8fb4556265c9ebb44156")
        self.assertEqual(read(second.ROOT / "checks.json")["selected"], read(ROOT / "checks.json")["rule"])
        more = second.verify()
        self.assertEqual((more["targets"], more["positions"], more["witnesses"]), (40, 118, 76))
        before, after = (more["total"]["regular"][key] for key in ("before", "after"))
        self.assertEqual(before["unknown"], 32)
        self.assertEqual((before["FP"], before["FN"]), (16, 0))
        self.assertEqual(after, dict(exact=32, wrong=0, unknown=0, missed=0, TP=16, TN=16, FP=0, FN=0))
        self.assertEqual(more["total"]["protection"]["after"], dict(refused=8, missed=0, overclaimed=0))
        old = read(second.ROOT / "sensitivity.json")
        self.assertEqual(Counter((x["group"], x["original"]["reason"], x["edited"]["reason"])
                                 for x in old), {("regular", "indeterminate", "solved"): 24,
                                                ("protection", "indeterminate", "indeterminate"): 4})
