"""Offline regeneration of counts, growth, rule texts and both original queues."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import catalog, equivalent, nest_probe as probe, nest_study as study
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read

ROOT = study.ROOT


class NestReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = study.observations()

    def test_entries(self):
        data = self.results["entries"]
        self.assertEqual((data["sites"], data["targets"], data["issues"]), (700, 290, []))
        regular = data["total"]["regular"]
        self.assertEqual((regular["allCorrect"], regular["countCorrect"]), (240, 1140))
        self.assertEqual(regular["baseline"], dict(TP=180, FP=960, TN=0, FN=0, queued=1140))
        self.assertEqual(regular["refined"], dict(TP=180, FP=0, TN=960, FN=0, queued=180))
        self.assertEqual(data["total"]["protection"],
                         dict(cases=50, passed=50, rows=250, hits=250, misses=0, solved=0, rejected=250))

    def test_degree(self):
        data = self.results["growth"]
        self.assertEqual((data["sites"], data["targets"], data["issues"]), (850, 240, []))
        regular = data["total"]["regular"]
        self.assertEqual((regular["allCorrect"], regular["countCorrect"]), (240, 240))
        self.assertEqual(regular["baseline"], dict(TP=120, FP=120, TN=0, FN=0, queued=240))
        self.assertEqual(regular["refined"], dict(TP=120, FP=0, TN=120, FN=0, queued=120))
        self.assertEqual(data["totalEntries"], dict(expected=1920, located=1920, correct=1920,
                                                    unlocated=0, differences=[]))

    def test_both_denominators_and_every_cell(self):
        current, measured = catalog.assemble(ROOT)
        old = catalog._published(study.previous.ROOT)
        self.assertEqual(catalog.export(current), (ROOT / "overview.csv").read_bytes())
        totals = catalog.summarize(current)
        self.assertEqual(totals["cells"], dict(open=8941, fact=650, pair=666, outside=263, juliet=7))
        self.assertEqual(totals["codes"], dict(open=764, fact=107, syntax=79, scored=7))
        self.assertEqual(catalog._scores(ROOT), catalog._scores(study.previous.ROOT))
        additions, preserved = study.project(self.results)
        self.assertEqual((len(additions), len(preserved)), (18, 2))
        self.assertEqual(measured, {**old, **{(r["cwe"], r["language"]): r for r in additions}})
        self.assertEqual(read(ROOT / "coverage.json")["classroom"]["supplemental"], preserved)
        for row in additions + preserved:
            record = catalog.lookup(row["cwe"], row["language"], ROOT)
            self.assertEqual(record["exerciseStatus"], "fact")
            if row in preserved:
                self.assertEqual(record["supplementalFacts"], [row])
                self.assertEqual(record["sourceFacts"], old[(834, row["language"])])
                record = record["supplementalLocator"]
            else:
                self.assertEqual(record["sourceFacts"], row)
            self.assertEqual((probe.HERE.parents[1] / record["pack"]).read_text(encoding="utf-8"),
                             record["rules"][0]["yaml"])
        for code in (407, 834):
            self.assertEqual(catalog.lookup(code, "sql", ROOT)["exerciseStatus"], "open")

    def test_reassemble_from_preserved_values(self):
        engine, files = equivalent._read(ROOT)
        self.assertEqual(engine, study.ENGINE)
        with TemporaryDirectory() as tmp:
            # The historical predecessor summary contains its own version hash.
            # Only the trial-specific hash changes on the fresh replay.
            folder = Path(tmp)
            before, after = folder / "prior", folder / "new"
            before.mkdir()
            after.mkdir()
            for name in ("answers.json.gz", "observations.json"):
                (after / name).write_bytes((ROOT / name).read_bytes())
            original = read(study.previous.ROOT / "summary.json")
            for name in (*original["evidence"], "facts.csv", "coverage.json"):
                (before / name).write_bytes((study.previous.ROOT / name).read_bytes())
            (before / "summary.json").write_bytes(_json(dict(original, engineSha256=engine)))
            study.assemble(before, after, engine)
            for name in (*files, "summary.json", "facts.csv", "overview.csv", "coverage.json", "census.json"):
                self.assertEqual((after / name).read_bytes(), (ROOT / name).read_bytes(), name)

    def test_untimed_answer_versus_timing_pairs(self):
        tables = study.timings()
        self.assertEqual(tables, read(ROOT / "timings.json"))
        for host in study.HOSTS:
            self.assertEqual(set(tables[host]), probe.LANGUAGES | {"all"})
            for key in ("cold", "repeat", "changed"):
                times = tables[host]["all"][key]["roundNs"]
                self.assertEqual(len(times), 24)
                for i, ns in enumerate(times):
                    self.assertEqual(ns, sum(tables[host][l][key]["roundNs"][i]
                                             for l in probe.LANGUAGES))

    def test_labels_cannot_explain_away_invalid_decisions(self):
        board = probe.boards()["entries"]
        key = next(c for c in board if c["group"] == "regular")
        original = study.raw()["entries"]["answers"][key["id"]][0]
        request = probe._queries("entries", key)[0]
        for name, value in (("totalCoefficients", ["0", "00"]), ("count", "07"), ("depth", True),
                            ("comparison", "unknown"), ("complete", False)):
            fake = deepcopy(original)
            fake["answer"]["facts"]["loop_work"][name] = value
            with self.assertRaises(ValueError):
                probe._answer(key, request, fake)
