"""Synthetic data tests for the standalone tile grader."""
import unittest

from evaluation.quality.tiles_grading import grade


GOOD = dict(values=[0, 0, 0], shortfall=0, surplus=0, completeRows=1, trailing=0, misses=[])
EXTRA = dict(values=[0, 0, 0, 2, 1, 32767, 1, 2], shortfall=0, surplus=5,
             completeRows=2, trailing=2, misses=[[1, 0, 1], [1, 0, 2]])
SHORT = dict(values=[1], shortfall=2, surplus=0, completeRows=0, trailing=1, misses=[])
SPAN = [[0, 3], [3, 4]]


def item(cid="a", truth=GOOD, lang="one"):
    return dict(id=cid, language=lang, file="example", source="格x", start=0, end=3,
                layout=dict(width=3, rows=1, equal=[[0, 1], [0, 2]]),
                group="protection" if truth is None else "regular", truth=truth)


class TilesGradingTests(unittest.TestCase):
    def test_matrices(self):
        cases = [item(), item("b", EXTRA), item("c", SHORT), item("d", GOOD, "two"),
                 item("e", SHORT, "two"), item("f", GOOD, "two")]
        anchors = dict.fromkeys("abcdef", SPAN)
        anchors.update(e=[[3, 4]], f=[])
        report = grade(cases, anchors, dict(a=GOOD, b=EXTRA, c=GOOD, d=None))
        total = report["total"]
        self.assertEqual([total[k] for k in ("cases", "exact", "wrong", "unknown", "misses")],
                         [6, 2, 1, 1, 2])
        self.assertEqual(report["byLanguage"]["one"]["wrong"], 1)
        self.assertEqual(report["byLanguage"]["two"]["misses"], 2)
        self.assertEqual(len(report["issues"]), 4)
        self.assertEqual(len(report["details"]), 6)
        self.assertTrue(all(report["details"][3]["refined"].values()))
        for detail in report["details"][4:]:
            for stage in ("baseline", "refined"):
                self.assertFalse(any(detail[stage].values()))
        metrics = total["metrics"]
        self.assertEqual(metrics["any"]["baseline"], dict(TP=2, FP=2, TN=1, FN=1, queued=4))
        for key, counts in dict(shortfall=(0, 1, 3, 2), surplus=(1, 1, 4, 0),
                                misses=(1, 1, 4, 0), trailing=(1, 1, 2, 2),
                                any=(1, 1, 2, 2)).items():
            tp, fp, tn, fn = counts
            self.assertEqual(metrics[key]["refined"],
                             dict(TP=tp, FP=fp, TN=tn, FN=fn, queued=tp+fp))
            self.assertEqual(metrics[key]["unknown"], 1)
            self.assertEqual(metrics[key]["misses"], 2)

    def test_protection(self):
        report = grade([item(k, None) for k in "abc"], dict(a=SPAN, b=SPAN, c=[]),
                       dict(a=None, b=GOOD))
        total = report["total"]
        self.assertEqual([total[k] for k in ("guards", "passed", "answered", "guardMisses", "cases")],
                         [3, 1, 1, 1, 0])
        self.assertEqual([x["status"] for x in report["protections"]],
                         ["passed", "answered", "misses"])
        self.assertEqual(total["metrics"]["any"]["baseline"]["queued"], 0)

    def test_numeric_errors(self):
        for patch in [dict(values=[]), dict(values=[-1, 65536]), dict(completeRows=10),
                      dict(shortfall=-1), dict(misses=[[12, -3, 0]])]:
            report = grade([item()], dict(a=SPAN), dict(a=GOOD | patch))
            self.assertEqual(report["total"]["wrong"], 1)
        report = grade([item("a", EXTRA)], dict(a=SPAN), dict(a=EXTRA | dict(surplus=1)))
        self.assertEqual(report["total"]["wrong"], 1)
        self.assertEqual(report["total"]["metrics"]["surplus"]["exact"], 1)

    def test_strict_types(self):
        for patch in [dict(extra=1), dict(values=[False]), dict(trailing=True),
                      dict(misses=[[1, 2]]), dict(misses=[[0, False, 1]]), dict(values=(1,))]:
            bad = GOOD | patch
            self.assertRaises(ValueError, grade, [item()], dict(a=SPAN), dict(a=bad))
            self.assertRaises(ValueError, grade, [item("a", bad)], dict(a=[]), {})

    def test_truth_and_layout(self):
        for patch in [dict(values=[]), dict(values=[32768]*3), dict(values=[-1]*3),
                      dict(shortfall=1), dict(completeRows=0), dict(trailing=1),
                      dict(values=[1, 2, 2]), dict(surplus=3)]:
            self.assertRaises(ValueError, grade, [item("a", GOOD | patch)], dict(a=[]), {})
        for patch in [dict(width=1), dict(rows=True), dict(equal=[]), dict(equal=[[1, 1]]),
                      dict(equal=[[0, 3]]), dict(equal=[[0, 2], [0, 1]]),
                      dict(equal=[[0, 1], [0, 1]])]:
            case = item()
            case["layout"].update(patch)
            self.assertRaises(ValueError, grade, [case], dict(a=[]), {})
        for case in [item() | dict(extra=True), item() | dict(group="protection"),
                     item() | dict(truth=None), item() | dict(start=1)]:
            self.assertRaises(ValueError, grade, [case], dict(a=[]), {})

    def test_coordinates_and_coverage(self):
        for spans in [SPAN*2, [[0, 2]], [[1, 3]], [[0, 5]], [[3, 3]], [[False, 3]]]:
            self.assertRaises(ValueError, grade, [item()], dict(a=spans), dict(a=None))
        for anchors, results in [({}, {}), (dict(a=[]), dict(a=None)), (dict(a=SPAN), {}),
                                 (dict(a=[], b=[]), {}), (dict(a=[]), dict(b=None))]:
            self.assertRaises(ValueError, grade, [item()], anchors, results)
        self.assertRaises(ValueError, grade, [item(), item()], dict(a=[]), {})
