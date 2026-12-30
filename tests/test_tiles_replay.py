"""Replay fixed questions, per-condition queues and the additive catalog."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import catalog, equivalent, tiles_study as study
from evaluation.quality.scaling import read

ROOT = study.ROOT


class TilesReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = study.observations()

    def test_unchanged_selectors_and_baseline(self):
        result = self.results
        self.assertEqual((result["positions"], result["targets"], result["issues"]), (1831, 324, []))
        old, new = [read(ROOT / (s + ".json")) for s in ("controls", "checks")]
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rules"], new["rules"])
        self.assertEqual(new["rules"], read(study.previous.ROOT / "checks.json")["rules"])
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["projection"]), (study.SCORES, study.CELLS))

    def test_per_condition_results(self):
        totals = self.results["total"]
        self.assertEqual([totals[k] for k in ("cases", "exact", "wrong", "unknown", "misses",
                                               "guards", "passed", "guardMisses", "answered")],
                         [288, 288, 0, 0, 0, 36, 36, 0, 0])
        for key, pos in (("shortfall", 84), ("surplus", 96), ("trailing", 96), ("misses", 179), ("any", 230)):
            self.assertEqual(totals["metrics"][key]["baseline"],
                             dict(TP=pos, FP=288-pos, TN=0, FN=0, queued=288))
            self.assertEqual(totals["metrics"][key]["refined"],
                             dict(TP=pos, FP=0, TN=288-pos, FN=0, queued=pos))

    def test_catalog_is_additive(self):
        rows, facts = catalog.assemble(ROOT)
        before = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        cells = study.study.project(self.results)
        self.assertEqual(len(cells), 33)
        self.assertEqual(facts, {**before, **{(c["cwe"], c["language"]): c for c in cells}})
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        totals = catalog.summarize(rows)
        self.assertEqual(totals["cells"], dict(open=8893, fact=698, pair=666, outside=263, juliet=7))
        self.assertEqual(totals["codes"], dict(open=758, fact=113, syntax=79, scored=7))
        for cell in cells:
            code, lang = cell["cwe"], cell["language"]
            item = catalog.lookup(code, lang, ROOT)
            self.assertEqual(item["sourceFacts"], cell)
            self.assertEqual(item["rules"][0]["yaml"].encode(), study.study.locator.render(lang))
            self.assertEqual((study.study.HERE.parents[1] / item["pack"]).read_bytes(),
                             study.study.locator.render(lang))

    def test_mismatched_prior_cannot_be_published(self):
        engine, files = equivalent._read(ROOT)
        self.assertEqual(engine, study.ENGINE)
        with TemporaryDirectory() as folder:
            out = Path(folder)
            for name in ("answers.json.gz", "legacy.json.gz", "observations.json", "projection.json"):
                (out / name).write_bytes((ROOT / name).read_bytes())
            with self.assertRaisesRegex(ValueError, "expected the previous matrix"):
                study.assemble(study.previous.ROOT, out)
            self.assertFalse((out / "census.json").exists())
            self.assertFalse((out / "facts.csv").exists())
            self.assertEqual(read(out / "summary.json"), read(ROOT / "summary.json"))
            for name in files:
                self.assertEqual((out / name).read_bytes(), (ROOT / name).read_bytes(), name)
