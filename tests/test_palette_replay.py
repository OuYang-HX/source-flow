"""Rebuild typed array, alias and SQL observations without running any input."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import catalog, equivalent, palette_probe as probe, palette_study as study
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read

ROOT = study.ROOT


class PaletteReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = study.observations()

    def test_controls_and_all_three_queues(self):
        data = self.results
        self.assertEqual((data["sites"], data["targets"], data["issues"]), (1551, 407, []))
        total = data["total"]
        self.assertEqual((total["cases"], total["exact"], total["guards"], total["passed"]),
                         (366, 366, 41, 41))
        for key, pos, neg in [("length-prefix", 236, 130), ("no-loss", 42, 288), ("no-gain", 100, 230)]:
            group = total["metrics"][key]
            self.assertEqual(group["baseline"], dict(TP=pos, FP=neg, TN=0, FN=0, queued=pos+neg))
            self.assertEqual(group["refined"], dict(TP=pos, FP=0, TN=neg, FN=0, queued=pos))
            self.assertEqual([group[k] for k in ("wrong", "unknown", "misses")], [0, 0, 0])
        self.assertEqual(set(data["byLanguage"]["sql"]["metrics"]), {"length-prefix"})

    def test_same_read_on_both_versions(self):
        scalar = self.results["scalar"]
        self.assertEqual(scalar["summary"]["all"]["transitions"],
                         {"exact-exact": 210, "unknown-exact": 120})
        self.assertEqual(scalar["storageErrors"], [])
        self.assertEqual(len(scalar["changes"]), 120)
        self.assertEqual(len(scalar["controls"]), 33)
        self.assertEqual(sum(c["legacyInteger"] is not None for c in scalar["controls"]), 21)
        self.assertTrue(all(c["sequenceInteger"] is None for c in scalar["controls"]))
        self.assertEqual(study.previous.ENGINE, probe.PREVIOUS)
        self.assertEqual(sha256(_json(probe.legacy(study.raw()))).hexdigest(), study.LEGACY)

    def test_catalog_is_additive(self):
        current, measured = catalog.assemble(ROOT)
        old = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog.export(current), (ROOT / "overview.csv").read_bytes())
        totals = catalog.summarize(current)
        self.assertEqual(totals["cells"], dict(open=8926, fact=665, pair=666, outside=263, juliet=7))
        self.assertEqual(totals["codes"], dict(open=761, fact=110, syntax=79, scored=7))
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        additions = study.project(self.results)
        self.assertEqual(len(additions), 15)
        self.assertEqual(measured, {**old, **{(r["cwe"], r["language"]): r for r in additions}})
        for row in additions:
            entry = catalog.lookup(row["cwe"], row["language"], ROOT)
            self.assertEqual(entry["sourceFacts"], row)
            self.assertEqual(entry["exerciseStatus"], "fact")
            self.assertEqual((probe.HERE.parents[1] / entry["pack"]).read_bytes(),
                             entry["rules"][0]["yaml"].encode())
            self.assertEqual(probe.locator.render(row["language"]), entry["rules"][0]["yaml"].encode())
        for lang in ("java", "python"):
            self.assertEqual(catalog.lookup(834, lang, ROOT), catalog.lookup(834, lang, study.previous.ROOT))
        for code in (463, 464):
            for lang in probe.LANGUAGES - {"c", "cpp"}:
                self.assertEqual(catalog.lookup(code, lang, ROOT)["exerciseStatus"], "open")

    def test_reassemble_from_registered_answers(self):
        engine, files = equivalent._read(ROOT)
        self.assertEqual(engine, study.ENGINE)
        with TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "prior", Path(tmp) / "new"
            before.mkdir()
            after.mkdir()
            for name in ("answers.json.gz", "legacy.json.gz", "observations.json"):
                (after / name).write_bytes((ROOT / name).read_bytes())
            original = read(study.previous.ROOT / "summary.json")
            for name in (*original["evidence"], "facts.csv", "coverage.json"):
                (before / name).parent.mkdir(parents=True, exist_ok=True)
                (before / name).write_bytes((study.previous.ROOT / name).read_bytes())
            (before / "summary.json").write_bytes(_json(dict(original, engineSha256=engine)))
            study.assemble(before, after, engine)
            for name in (*files, "summary.json", "facts.csv", "overview.csv", "coverage.json", "census.json"):
                self.assertEqual((after / name).read_bytes(), (ROOT / name).read_bytes(), name)

    def test_bad_inputs_do_not_change_the_score_silently(self):
        c = next(c for c in probe.boards() if c["language"] != "sql" and c["group"] == "regular")
        records = study.raw()["answers"][c["id"]][1:]
        for badkey, invalid in [("complete", 1), ("length", True), ("comparison", "differs"),
                                ("aliasDeclarations", [dict(byteOffset=dict(start=-1, end=1), line=1)])]:
            bad = deepcopy(records)
            bad[0]["answer"]["facts"][probe.FACT][badkey] = invalid
            with self.assertRaises(ValueError):
                probe._observe(c, bad)
        for key in ["wrong", "passed"]:
            fake = deepcopy(self.results)
            fake["byLanguage"]["java"][key] = 1
            with self.assertRaises(ValueError):
                study.project(fake)

    def test_untimed_answers_and_rotated_pairs(self):
        tables = study.timings()
        self.assertEqual(tables, read(ROOT / "timings.json"))
        jobs, _, groups = probe.workload(study.raw())
        self.assertEqual((len(jobs), len(groups["both-exact"])), (363, 210))
        for host in study.HOSTS:
            data = tables[host]
            for key in ("cold", "repeat"):
                for name in ("state", probe.FACT):
                    times = data["all"][key][name]
                    self.assertEqual(len(times), 24)
                    for i, ns in enumerate(times):
                        self.assertEqual(ns, sum(data["lang-" + l][key][name][i] for l in
                                                 probe.LANGUAGES - {"sql"}))
                        self.assertEqual(ns, sum(data[k][key][name][i] for k in ("regular", "protection")))
                        self.assertEqual(ns, sum(data[k][key][name][i] for k in ("shared", "value")))

    def test_complete_replies_on_current_engine(self):
        cases, packet = probe.boards(), study.raw()
        for c in cases:
            result = probe._execute(c, probe._queries(c))
            self.assertEqual(_json(result), _json(packet["answers"][c["id"]]))
        cli, libraries = os.getenv("AST_GREP"), os.getenv("CWE_GRAMMARS")
        if cli and libraries:
            self.assertEqual(probe.locator.anchors(probe._selections(cases), cli, Path(libraries)),
                             packet["anchors"])
