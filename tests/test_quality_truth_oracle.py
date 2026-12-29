"""Test the independent protocol against mock public answers only."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import truth_oracle as oracle


def mock_answer(item, expected):
    a, b = item["span"]
    offset = dict(start=a, end=b)
    known = expected["verdict"] != "unknown"
    assumptions = ["normal evaluation"] if expected["group"] == "normal" else []
    truth = dict(complete=known, verdict=expected["verdict"], assumptions=assumptions,
                 reasons=[] if known else ["no proof"], byteOffset=offset.copy())
    return dict(file=item["file"], language=item["language"], line=item["line"],
                byteOffset=offset, facts=dict(truth=truth))


class TruthProtocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queries, cls.labels = oracle.corpus()

    def record(self, group):
        for item, label in zip(self.queries, self.labels, strict=True):
            if label["group"] == group:
                return item, label, mock_answer(item, label)
        self.fail("missing group")

    def test_frozen_totals_and_offsets(self):
        self.assertEqual(oracle._digest(self.queries), oracle.INPUTS)
        self.assertEqual(oracle._digest(self.labels), oracle.LABELS)
        self.assertEqual(len({q["id"] for q in self.queries}), 599)
        expressions = set()
        for item in self.queries:
            data = item["source"].encode()
            a, b = item["span"]
            self.assertLess(a, b)
            self.assertEqual(data[:a].count(b"\n") + 1, item["line"])
            expressions.add(data[a:b].decode())
        self.assertEqual(len(expressions), 284)
        self.assertEqual(Counter(l["group"] for l in self.labels),
                         dict(closed=326, normal=76, mixed=52, abrupt=145))

    def test_truth_tables_by_demand(self):
        for a, b, c in product("TF!", repeat=3):
            # Demand arguments only when control transfers to them.
            self.assertEqual(oracle.combine("and", a, b), b if a == "T" else a)
            self.assertEqual(oracle.combine("or", a, b), b if a == "F" else a)
            self.assertEqual(oracle.choose(a, b, c), "!" if a == "!" else b if a == "T" else c)

    def test_exhaustive_classification(self):
        for states in product("TF!", repeat=3):
            group, direction = oracle.label("".join(states))
            if states.count("!") == 3:
                self.assertEqual((group, direction), ("abrupt", "unknown"))
            elif "T" in states and "F" in states:
                self.assertEqual((group, direction), ("mixed", "unknown"))
            else:
                self.assertEqual(group, "normal" if "!" in states else "closed")
                self.assertEqual(direction, "always-true" if "T" in states else "always-false")
        for invalid in ("", "FT", "TTFT", "?FF"):
            with self.assertRaises(ValueError):
                oracle.label(invalid)

    def test_complete_unconditional_needs_no_qualifier(self):
        q, label, answer = self.record("closed")
        self.assertEqual(oracle.project(q, label, answer), "unconditional")
        truth = answer["facts"]["truth"]
        truth["assumptions"] = ["normal evaluation"]
        self.assertEqual(oracle.project(q, label, answer), "extra-assumptions")
        truth.update(complete=False, verdict="unknown", reasons=["insufficient"])
        self.assertEqual(oracle.project(q, label, answer), "unresolved")

    def test_conditional_requires_explicit_normality(self):
        q, label, answer = self.record("normal")
        truth = answer["facts"]["truth"]
        self.assertEqual(oracle.project(q, label, answer), "conditional")
        for other in ([], ["sample context"], ["not normal evaluation"]):
            truth["assumptions"] = other
            self.assertEqual(oracle.project(q, label, answer), "missing-assumption")
        truth["assumptions"] = ["normal evaluation", "sample context"]
        self.assertEqual(oracle.project(q, label, answer), "extra-assumptions")
        truth["verdict"] = "always-false" if label["verdict"] == "always-true" else "always-true"
        self.assertEqual(oracle.project(q, label, answer), "wrong-direction")

    def test_no_constant_from_mixed_or_empty_normal_domain(self):
        for group in ("mixed", "abrupt"):
            q, label, answer = self.record(group)
            self.assertEqual(oracle.project(q, label, answer), "protected")
            data = answer["facts"]["truth"]
            data.update(complete=True, reasons=[], assumptions=["normal evaluation"])
            for direction in ("always-true", "always-false"):
                data.update(verdict=direction)
                self.assertEqual(oracle.project(q, label, answer), "false-constant")

    def test_internal_external_positions_and_invalid_answers(self):
        q, label, answer = self.record("abrupt")
        for inner in (True, False):
            broken = deepcopy(answer)
            pos = broken["facts"]["truth"] if inner else broken
            pos["byteOffset"]["start"] += 1
            self.assertEqual(oracle.project(q, label, broken), "misplaced")
        for change in (dict(complete=0), dict(reasons=[]), dict(reasons=[""]), dict(assumptions=None),
                       dict(verdict="unreachable"), dict(complete=True, reasons=[])):
            broken = deepcopy(answer)
            broken["facts"]["truth"].update(change)
            self.assertEqual(oracle.project(q, label, broken), "invalid")
        self.assertEqual(oracle.project(q, label, dict(exception="mock")), "exception")
        self.assertEqual(oracle.project(q, label, None), "invalid")

    def test_score_only_mock_data_and_reject_gaps(self):
        rows = [dict(id=q["id"], answer=mock_answer(q, e))
                for q, e in zip(self.queries, self.labels, strict=True)]
        run = dict(inputs=oracle.INPUTS, rows=rows)
        report = oracle.score(self.queries, self.labels, run)
        self.assertEqual(report["groups"], {"closed": {"unconditional": 326},
                                            "normal": {"conditional": 76},
                                            "mixed": {"protected": 52}, "abrupt": {"protected": 145}})
        rows[1], rows[2] = rows[2], rows[1]
        with self.assertRaises(ValueError):
            oracle.score(self.queries, self.labels, run)
        rows[1], rows[2] = rows[2], rows[1]
        rows.pop()
        with self.assertRaises(ValueError):
            oracle.score(self.queries, self.labels, run)
        with self.assertRaises(ValueError):
            oracle.score(self.queries, self.labels[:-1], run)

    def test_frozen_files_not_overwritten_or_silently_accepted(self):
        with TemporaryDirectory(dir=".") as path:
            artifact = Path(path, "trial.json")
            oracle._write(artifact, self.labels)
            self.assertEqual(oracle._load(artifact, oracle.LABELS), self.labels)
            with self.assertRaises(FileExistsError):
                oracle._write(artifact, [])
            with self.assertRaises(ValueError):
                oracle._load(artifact, oracle.INPUTS)
