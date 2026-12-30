"""Exercise a local bound on an unrelated drawing expression without a compiler."""
from unittest import TestCase

from evaluation.quality import number_probe as prior, sienna_probe as current


class LocalBudgetStudyTests(TestCase):
    def test_projection_preserves_unresolved_rows_and_metadata(self):
        sample = dict(cases=[1, 2], answers={"0": ["z", "unknown"], "1": ["j", "ok"]})
        expected = dict(cases=[1, 2], answers={"0": ["unknown"], "1": ["ok"]})
        self.assertEqual(current._control(sample), expected)
        self.assertEqual(sample["answers"]["0"], ["z", "unknown"])
        self.assertEqual(current.RULE, prior.RULE)
        self.assertEqual(current.OLD, prior.NEW)
        self.assertEqual(current.NEW, dict(prior.NEW, budget="subtree"))

    def test_local_answers_and_repeated_locations(self):
        for ext in ("js", "tsx", "ts"):
            for padding in ("// 一\n", "frame(4);\n" * 2300):
                name = "swatch." + ext
                term = "(3<<5) | 1"
                src = padding + "draw(" + term + ");"
                start = src.encode().index(term.encode())
                sites = [(start, start + len(term), key) for key in ("x", "y")]
                old = prior._run(name, src, sites, [prior.NEW], False)
                new = current._measure(name, src, sites, old)
                self.assertEqual(new["x"], new["y"])
                self.assertEqual(new["x"][1]["answer"]["facts"]["number_bits"]["value"], 97)
                self.assertEqual(new["x"][0]["reason"], "solved" if len(padding) < 10 else "exhausted")
                self.assertEqual(current.legacy(dict(answers=new))["answers"], old)
                old["x"] = [None]
                with self.assertRaisesRegex(ValueError, "different expression-mode"):
                    current._measure(name, src, sites, old)
