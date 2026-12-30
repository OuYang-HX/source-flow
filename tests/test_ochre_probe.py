"""Audit the scoring adapter independently of the unseen case sources."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import ochre_probe as p


def board(label="literal-only", expression='x+"b"'):
    source = f'def page(n):\n    x="a"\n    y={expression}\n    return y\n'
    i = source.rindex("y")
    origins = []
    for word, kind in (("n", "parameter"), ('"a"', "literal"), ('"b"', "literal")):
        if ((word == "n" and "n" in expression) or (word == '"a"' and "x" in expression)
                or (word == '"b"' and word in expression)):
            a = source.index(word)
            origins.append([a, a+len(word), kind])
    return dict(id="drawing", file="paper.py", source=source, language="python", start=i, end=i+1,
                expected=label, group="protection" if label == "unknown" else "regular", cohort="text",
                split="calibration", origins=[] if label == "unknown" else sorted(origins))


def answers(case):
    return p._capture([case], p.selector._points([case]))


class ScoreOrigins(TestCase):
    def test_data_independent_registration(self):
        for label, expression in (("literal-only", 'x+"b"'), ("parameter-component", 'x+n'),
                                  ("unknown", "mix(n)")):
            with self.subTest(label=label):
                item = board(label, expression)
                packet = answers(item)
                self.assertEqual(p.legacy(packet), p._capture([item], packet["anchors"], baseline=True))
                scores = p._score([item], packet)
                totals = scores["total"]
                self.assertEqual(totals["after"]["exact"] + totals["after"]["refused"], 1)
                self.assertEqual(totals["before"]["exact"], 0)
                if label != "unknown":
                    self.assertEqual(totals["before"]["visible"], 1)
                self.assertEqual(p.project(scores), [])
                self.assertEqual(totals["after"]["FN"] + totals["after"]["FP"], 0)
                self.assertEqual(totals["after"]["TP"], int(label == "literal-only"))

    def test_comparison_alone_is_insufficient(self):
        case = board()
        packet = answers(case)
        case["origins"].pop()
        totals = p._score([case], packet)["total"]["after"]
        self.assertEqual((totals["wrong"], totals["exact"], totals["visible"]), (1, 0, 0))
        self.assertEqual(totals["TP"], 1)

    def test_lost_positive_and_unknown(self):
        item = board()
        item["start"] = 0
        item["end"] = 1
        scores = p._score([item], answers(item))["total"]
        self.assertEqual((scores["after"]["missed"], scores["after"]["FN"]), (1, 1))
        result = p._grade(item, {"answer": "unknown", "origins": [], "reason": "unsupported"})
        self.assertTrue(result["sent"])

    def test_guard_failure_and_missed_guard(self):
        item = board("unknown")
        self.assertEqual(p._score([item], answers(item))["total"]["after"]["guardFailures"], 1)
        item.update(start=0, end=1)
        self.assertEqual(p._score([item], answers(item))["total"]["after"]["guardFailures"], 1)

    def test_no_hidden_cycle_or_skipped_answer(self):
        c = board()
        packet = answers(c)
        for key in ("cycle", "missing", "node", "root", "selection"):
            bad = deepcopy(packet)
            graph = bad["answers"][c["id"]][1]["answer"]["facts"][p.FACT]
            if key == "cycle":
                graph["nodes"][0]["edges"][0]["to"] = 0
            elif key == "missing":
                bad["answers"].clear()
            elif key == "node":
                graph["nodes"].append(graph["nodes"][0])
            elif key == "root":
                graph["root"] = 1
            else:
                bad["anchors"][c["id"]].clear()
            with self.subTest(key=key), self.assertRaises(ValueError):
                p._score([c], bad)

    def test_only_full_text_contracts_receive_a_cell(self):
        row = dict(regular=24, protection=4, regressions=0,
                   after=dict(exact=24, refused=4, TP=12, TN=12, FP=0, FN=0))
        report = dict(languages={"text": {"python": row}, "number": {"c": row}})
        self.assertEqual([(r["cwe"], r["language"]) for r in p.project(report)], [(1051, "python")])
        row["after"]["refused"] -= 1
        self.assertFalse(p.project(report))
