import copy
import unittest

from evaluation.quality.palette_grading import grade


def state(before, after):
    return dict(initial=before, final=after, value=after[1], index=1, aliases=["red", "blue"])


def case(cid, truth, lang="palette"):
    return dict(id=cid, language=lang, file=cid, source="a红b", start=1, end=4,
                group="protection" if truth is None else "regular",
                truth=truth, marker=7, mode="shared", extra="ignored")


def solved(observed, prefix, loss=None, gain=None):
    checks = {"length-prefix": prefix}
    if loss is not None:
        checks.update({"no-loss": loss, "no-gain": gain})
    return dict(reason="solved", observed=observed, comparisons=checks)


class GradeTest(unittest.TestCase):
    def test_queues(self):
        a = state([1, 7], [1, 2])
        b = state([0, 1], [0, 7])
        cases = [case("a", a), dict(case("b", b), mode="value"),
                 case("c", [1], "sql"), case("d", [0], "sql")]
        anchors = {c["id"]: [[1, 4]] for c in cases}
        anchors["c"] = [[0, 5], [1, 5]]
        results = dict(a=solved(a, True, False, True),
                       b=solved(a, True, False, True), d=dict(reason="exhausted"))
        report = grade(cases, anchors, results)
        total = report["total"]
        self.assertEqual([total[k] for k in ("cases", "exact", "wrong", "unknown", "misses")],
                         [4, 1, 1, 1, 1])
        m = total["metrics"]["length-prefix"]
        self.assertEqual(m, dict(positives=2, negatives=2, wrong=1, unknown=1, misses=1,
                                 baseline=dict(TP=1, FP=2, TN=0, FN=1, queued=3),
                                 refined=dict(TP=0, FP=1, TN=1, FN=2, queued=1)))
        self.assertEqual(total["metrics"]["no-loss"]["refined"]["TP"], 1)
        self.assertEqual(total["metrics"]["no-gain"]["refined"]["FN"], 1)
        self.assertEqual(report["byMode"]["row"], report["byLanguage"]["sql"])
        self.assertEqual(report["byMode"]["value"]["wrong"], 1)
        self.assertEqual([d["status"] for d in report["issues"]], ["wrong", "misses", "unknown"])

    def test_guards(self):
        report = grade([case(k, None, "sql") for k in "abc"],
                       dict(a=[[1, 4]], b=[], c=[[1, 4]]),
                       dict(a=dict(reason="unsupported"), c=solved([0], True)))
        self.assertEqual([report["total"][k] for k in ("cases", "guards", "passed", "metrics")],
                         [0, 3, 1, {}])
        self.assertEqual([d["status"] for d in report["protections"]],
                         ["passed", "misses", "answered"])
        self.assertEqual([d["id"] for d in report["issues"]], ["b", "c"])

    def test_alias_order(self):
        truth = state([1, 7], [1, 7])
        result = solved(dict(truth, aliases=["blue", "red"]), True, True, True)
        total = grade([case("a", truth)], {"a": [[1, 4]]}, {"a": result})["total"]
        self.assertEqual(total["wrong"], 1)
        self.assertTrue(all(m["wrong"] == 0 for m in total["metrics"].values()))

    def test_validation(self):
        truth = state([1, 7], [1, 7])
        c = case("a", truth)
        anchors = {"a": [[1, 4]]}
        r = solved(copy.deepcopy(truth), True, True, True)
        results = {"a": r}
        for spans in ([[1, 4]] * 2, [[1, 2]], [[True, 4]], [[0, 6]], [[4, 4]], [[1]]):
            self.assertRaises(ValueError, grade, [c], {"a": spans}, {})
        for cases, loc, answers in [
            ([], {}, {}), ([c, c], anchors, results), ([c], {}, {}),
            ([c], anchors, {}), ([c], {"a": []}, results),
            ([dict(c, marker=True)], anchors, results),
            ([case("a", [False], "sql")], anchors, results),
            ([c], anchors, {"a": None}), ([c], anchors, {"a": dict(reason="other")}),
            ([c], anchors, {"a": dict(r, reason="indeterminate")}),
            ([c], anchors, {"a": solved(truth, 1, True, True)}),
            ([c], anchors, {"a": solved(truth, True, False, True)}),
            ([c], anchors, {"a": solved(truth, True)})]:
            self.assertRaises(ValueError, grade, cases, loc, answers)
        for invalid in [dict(index=True), dict(index=-1), dict(index=2), dict(value=1),
                        dict(value=True), dict(initial=[True, 7]), dict(final=[1]),
                        dict(aliases=["a", "a"]), dict(aliases=[]), dict(extra=True)]:
            bad = dict(r, observed=dict(truth, **invalid))
            self.assertRaises(ValueError, grade, [c], anchors, {"a": bad})
