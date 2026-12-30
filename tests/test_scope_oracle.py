"""Scoring controls. No Java code is compiled or run, and no analyzer is needed."""
from copy import deepcopy
import unittest

from evaluation.quality import scope_oracle as panel


_SAMPLE = """
void arrange() [[{m]]
    int [[s:a:宽度:m]] = [[+a]]5[[-a]];
    mark([[r:a]]);
    try [[{t]] mark([[r:a]]); [[}t]]
    catch (IllegalArgumentException [[e:l:note:c]]) [[{c]]
        mark([[r:l]]);
    [[}c]]
    catch (IllegalStateException [[e:r:note:d]]) [[{d]]
        [[w:r]] = null;
        mark([[r:r]]);
    [[}d]]
    mark([[?:field:note]]);
[[}m]]"""


def _simulated(inputs, labels):
    rows = []
    for y in labels:
        expected = y["expected"]
        answer = (dict(complete=False, reasons=["outside the local contract"], symbols=[]) if expected is None
                  else dict(complete=True, reasons=[], symbols=[deepcopy(expected)]))
        first = dict(node="identifier", exact=True, clean=True, file="Canvas.java", **y["selected"], answer=answer)
        rows.append(dict(first=first, key=y["key"], same=True))
    return dict(fact="symbols", inputs=panel.digest(inputs), rows=rows)


class ScopeOracleTests(unittest.TestCase):
    def setUp(self):
        self.inputs, self.labels = map(list, zip(*panel._render("example/blocks", _SAMPLE), strict=True))
        self.response = _simulated(self.inputs, self.labels)

    def score(self):
        return panel.score(self.inputs, self.labels, self.response)

    def row(self, i):
        return self.response["rows"][i]["first"]

    def test_exact_anchors_and_lexical_groups(self):
        raw = self.inputs[0]["source"].encode()
        for q, y in zip(self.inputs, self.labels, strict=True):
            name = raw[q["start"]:q["end"]].decode()
            self.assertEqual(name, y["expected"]["name"] if y["expected"] else "note")
            self.assertEqual(y["selected"]["line"], raw[:q["start"]].count(b"\n") + 1)
        self.assertEqual(self.inputs[0]["end"] - self.inputs[0]["start"], len("宽度".encode()))
        left, right = (self.labels[i]["expected"] for i in (3, 5))
        self.assertEqual(left["name"], right["name"])
        self.assertNotEqual(left["scope"], right["scope"])
        self.assertNotEqual(left["declaration"], right["declaration"])
        self.assertEqual(left["writes"], [])
        self.assertEqual(right["writes"], [self.labels[6]["selected"]])
        self.assertFalse(self.labels[5]["isWrite"])
        self.assertTrue(self.labels[6]["isWrite"])
        self.assertEqual(self.score()["totals"], {"exact": 8, "protected": 1})
        self.assertEqual(self.score()["completeFamilies"], 1)

    def test_same_spelling_is_not_identity(self):
        self.row(4)["answer"] = deepcopy(self.row(7)["answer"])
        mismatch = self.score()["rows"][4]
        self.assertEqual(mismatch["grade"], "mismatch")
        self.assertEqual(set(mismatch["mismatch"]), {"declaration", "scope", "reads", "writes", "isRead"})
        self.assertEqual(self.score()["completeFamilies"], 0)

    def test_read_write_and_initializer_are_verifiable_separately(self):
        self.row(0)["answer"]["symbols"][0]["reads"].reverse()
        self.row(1)["answer"]["symbols"][0].pop("initializer")
        self.row(2)["answer"]["symbols"][0]["stable"] = 1
        self.row(5)["answer"]["symbols"][0]["initializer"] = None
        self.row(6)["answer"]["symbols"][0]["writes"] = []
        summary = self.score()
        self.assertEqual(summary["totals"]["mismatch"], 5)
        self.assertEqual(summary["mismatches"],
                         {"writes": 1, "isWrite": 1, "reads": 1, "initializer": 2, "stable": 1})

    def test_uncertainty_and_partial_responses(self):
        self.row(1)["answer"] = dict(complete=False, reasons=["no declaration"])
        self.row(2)["answer"].update(complete=False, reasons=["incomplete"])
        self.row(3)["answer"].update(complete=False, reasons=[])
        self.row(4)["answer"]["symbols"].clear()
        self.row(8)["answer"]["symbols"] = deepcopy(self.row(5)["answer"]["symbols"])
        self.assertEqual(self.score()["totals"], {"exact": 4, "unknown": 1, "unknown-partial": 1, "schema": 1,
                                                  "wrong-count": 1, "uncleared": 1})
        self.row(8)["answer"].update(complete=True, reasons=[])
        self.assertEqual(self.score()["totals"]["overclaim"], 1)

    def test_selection_errors_and_repeat_drift_remain_in_inventory(self):
        self.row(0)["exact"] = False
        self.row(1)["line"] += 1
        self.row(2)["node"] = "block"
        self.row(3)["clean"] = False
        self.row(4)["error"] = "ValueError"
        self.response["rows"][5]["same"] = False
        self.assertEqual(self.score()["totals"], {"wrong-selection": 4, "exact": 3, "error": 1, "protected": 1})
        self.assertEqual(self.score()["unstable"], 1)
        self.assertEqual(self.score()["inventory"]["requests"], 9)

    def test_query_names_do_not_change_scoring_or_accept_misalignment(self):
        old = self.score()
        self.response["fact"] = "scoped_symbols"
        self.assertEqual(old["rowsSha256"], self.score()["rowsSha256"])
        self.response["rows"].reverse()
        with self.assertRaises(ValueError):
            self.score()
        self.response["rows"].reverse()
        self.inputs[0]["end"] += 1
        with self.assertRaises(ValueError):
            self.score()
