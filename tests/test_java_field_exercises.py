import unittest
from collections import Counter
from evaluation.quality import java_field_exercises as study


class FieldExerciseTests(unittest.TestCase):
    def test_archive(self):
        suite = study.freeze()
        self.assertEqual(suite, study.read(study.ROOT / "suite.json"))
        self.assertEqual(Counter(v["group"] for v in suite["keys"].values()),
                         dict(control=12, hidden=18, inherited=18))
        for q in suite["questions"]:
            self.assertEqual(q["sources"][q["file"]].encode()[q["start"]:q["end"]], b"width")

    def test_rubric(self):
        fact = dict(kind="integer", complete=True, interval=dict(lower=1, upper=5))
        self.assertEqual(study.classify(fact, 2), "broad")
        self.assertEqual(study.classify(dict(fact, values=[1, 5]), 2), "wrong")
        self.assertEqual(study.classify(dict(fact, value=2), 2), "exact")
        self.assertEqual(study.classify(dict(fact, complete=False), 8), "unknown")

    def test_stability_and_evidence(self):
        suite = study.freeze()
        run = study.read(study.ROOT / "baseline.json")["run"]
        self.assertEqual(study.score(suite, run)["grades"],
                         study.read(study.ROOT / "baseline.scores.json")["grades"])
        records = next(iter(run["rows"].values()))
        records["repeat"]["line"] += 1
        with self.assertRaises(ValueError):
            study.score(suite, run)
        records["repeat"]["line"] -= 1
        for row in records.values():
            row["facts"]["state"]["evidence"] = [dict(file="Sketch.java", byteOffset=dict(start=0, end=0))]
        with self.assertRaises(ValueError):
            study.score(suite, run)
