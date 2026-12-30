"""Exercise the scorer with independent examples and damaged outputs."""
from copy import deepcopy
import unittest

from evaluation.quality import tempera_probe as study
from tests.test_text_choices import AXES, PY


def example(key, src, count, values, verdict):
    start = src.encode().rindex(b"tone")
    kind = "regular" if values is not None else "protection"
    return dict(id=key, family=key, language="python", file="Paint.py", group=kind,
                split="calibration", inputs=count, source=src, outputs=values,
                start=start, end=start+4, expected=verdict)


def examples():
    return [example("correlated", PY, 1, ["page"] * 2, "fixed"),
            example("reaching", AXES, 3, ["blue", "violet", "blue", "blue"] + [None]*4, "varies"),
            example("dynamic", PY.replace("x + y", "shade(s)"), 1, None, "unknown"),
            example("unchanged", PY.replace("x + y", "'frame'"), 1, ["frame"] * 2, "fixed")]


class ChoiceEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = examples()
        cls.points = study.selector._points(cls.cases)
        cls.packet = study._capture(cls.cases, cls.points)

    def test_wide_candidates_do_not_certify_variation(self):
        obs = study._score(self.cases, self.packet)
        rows = {r["id"]: r for r in obs["records"]}
        self.assertEqual(rows["correlated"]["before"]["outcome"], "unknown")
        self.assertTrue(rows["correlated"]["detail"]["candidateSet"])
        self.assertFalse(rows["correlated"]["detail"]["exactCandidates"])
        self.assertTrue(rows["reaching"]["detail"]["literalOnly"])
        self.assertEqual(rows["unchanged"]["before"], dict(outcome="exact", sent=False))
        self.assertEqual(obs["total"]["after"], dict(exact=3, wrong=0, unknown=0, missed=0, FP=0, FN=0,
                                                     TP=1, TN=2, refused=1, guardFailures=0))
        self.assertEqual(study.legacy(self.packet), study._capture(self.cases, self.points, baseline=True))

    def test_misclassified_partition_axis_and_reachability_never_pass(self):
        for key, value in (("excluded", []), ("groups", [[1], [0, 2, 3]]), ("comparison", "fixed"),
                           ("parameters", []), ("inputs", 7)):
            pkt = deepcopy(self.packet)
            pkt["answers"]["reaching"][-1]["answer"]["facts"][study.FACT][key] = value
            with self.subTest(key=key):
                obs = study._score(self.cases, pkt)["total"]["after"]
                self.assertEqual(obs["wrong"], 1)
                self.assertEqual(obs["FN"], int(key == "comparison"))

    def test_predicted_label_determines_confusion_suffix(self):
        for expected, sent, metric in (("fixed", True, "FP"), ("fixed", False, "TN"),
                                       ("varies", True, "TP"), ("varies", False, "FN")):
            arm = dict(outcome="unknown", sent=sent)
            row = dict(group="regular", expected=expected, before=arm, after=arm, detail={})
            result = study._summary([row])["after"]
            self.assertEqual({k for k in ("TP", "TN", "FN", "FP") if result[k]}, {metric})

    def test_missing_results_are_not_guards(self):
        pkt = deepcopy(self.packet)
        del pkt["answers"]["dynamic"]
        with self.assertRaisesRegex(ValueError, "incomplete queries"):
            study._score(self.cases, pkt)
        a, b, _ = study._answers(self.cases[1], None)
        self.assertEqual(a, b)
        row = dict(self.cases[1], before=a, after=b, detail={})
        self.assertEqual(study._summary([row])["after"]["FN"], 1)

    def test_never_collapse_exit_and_empty_text(self):
        self.assertEqual(study._groups(["", None, "", None]), ([[0, 2]], [1, 3]))
        self.assertEqual(study._axes(["", None, "a", None], 2), [[False, True], [True, False]])
        self.assertEqual(study._axes(["", None, None, "a"], 2), [[False, True], [False, True]])
