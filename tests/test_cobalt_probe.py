"""Independent checks for the matched-frame score and the two frozen choices."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import cobalt_probe as p


def exercise(answer="literal-only"):
    actual = "6" if answer == "literal-only" else "n"
    rhs = "x+1" if answer != "unknown" else "x*2"
    call = f"more({actual})"
    source = f"def more(x): return {rhs}\ndef page(n):\n    tone={call}\n    return tone\n"
    origins = [[source.index("1"), source.index("1")+1, "literal"]] if "1" in rhs else []
    start = source.index("(n)") + 1 if actual == "n" else source.index("6")
    origins.append([start, start+1, "parameter" if actual == "n" else "literal"])
    first, last = source.index(rhs), source.index(call)
    anchor = source.rindex("tone")
    return dict(file="Paper.py", language="python", source=source, id="item", split="holdout",
                group="regular" if answer != "unknown" else "protection", start=anchor, end=anchor+4,
                expected=answer, origins=origins if answer != "unknown" else [],
                hops=[[last, last+len(call), first, first+len(rhs)]] if answer != "unknown" else [])


def sample(c):
    return p._capture([c], p.selector._points([c]))


class Scoring(TestCase):
    def test_each_outcome(self):
        for answer in ("literal-only", "parameter-component", "unknown"):
            c = exercise(answer)
            packet = sample(c)
            self.assertEqual(p.legacy(packet), p._capture([c], packet["anchors"], baseline=True))
            book = p._score([c], packet)
            self.assertEqual(book["total"], book["splits"]["holdout"])
            self.assertEqual(book["total"], book["languages"]["python"])
            part = book["total"]["after"]
            if answer == "unknown":
                self.assertEqual((part["refused"], part["guardFailures"]), (1, 0))
            else:
                self.assertEqual((part["matched"], part["visible"], part["exact"]), (1, 1, 1))
                self.assertEqual(part["TN" if answer == "literal-only" else "TP"], 1)

    def test_correct_label_is_insufficient(self):
        for name in ("origins", "hops"):
            case = exercise()
            original = sample(case)
            case[name] = []
            after = p._score([case], original)["total"]["after"]
            self.assertEqual((after["exact"], after["wrong"]), (0, 1))

    def test_forged_frame_is_rejected(self):
        case = exercise()
        packet = sample(case)
        nodes = packet["answers"]["item"][1]["answer"]["facts"][p.FACT]["nodes"]
        target = next(node for node in nodes if node["kind"] == "return-argument")
        target["frame"] = 0
        with self.assertRaises(ValueError):
            p._score([case], packet)

    def test_location_and_replies_must_remain_complete(self):
        case = exercise()
        original = sample(case)
        for key in ("anchors", "answers"):
            packet = deepcopy(original)
            packet[key].clear()
            with self.assertRaises(ValueError):
                p._score([case], packet)
        other = dict(case, start=0, end=3)
        row = p._score([other], sample(other))["total"]["after"]
        self.assertEqual(row["missed"], 1)

    def test_unsupported_guard_is_not_a_positive_or_negative(self):
        case = exercise("unknown")
        row = p._grade(case, dict(answer="literal-only", reason="solved", origins=[], hops=[]))
        self.assertEqual(row["outcome"], "failed")
        missing = p._grade(case, None)
        self.assertEqual(missing["outcome"], "missed")
