"""Synthetic protocol checks. Never load the subject implementation."""
from collections import Counter
from itertools import permutations, product
import unittest

from evaluation.quality import truth_bindings as panel


def answer(item, expected):
    a, b = item["span"]
    offset = dict(start=a, end=b)
    known = expected["verdict"] != "unknown"
    assumptions = ["normal evaluation"] if expected["group"] == "normal" else []
    return dict(file=item["file"], language=item["language"], line=item["line"], byteOffset=offset,
                facts=dict(truth=dict(complete=known, verdict=expected["verdict"],
                                      reasons=[] if known else ["unresolved"],
                                      assumptions=assumptions, byteOffset=offset.copy())))


class TruthBindings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = panel.corpus()

    def test_locked_partitions_and_locations(self):
        self.assertEqual(panel.prior._digest(self.inputs), panel.INPUTS)
        self.assertEqual(panel.prior._digest(self.labels), panel.LABELS)
        self.assertEqual(len({q["id"] for q in self.inputs}), 708)
        self.assertEqual(Counter(q["language"] for q in self.inputs), {k: 177 for k in panel.LANGUAGES})
        self.assertEqual(Counter(e["group"] for e in self.labels),
                         dict(closed=415, normal=108, mixed=69, abrupt=116))
        self.assertEqual(len({q["source"] for q in self.inputs}), 354)
        self.assertEqual(len({q["source"].encode()[slice(*q["span"])] for q in self.inputs}), 74)
        for q, e in zip(self.inputs, self.labels, strict=True):
            self.assertEqual(q["id"], e["id"])
            self.assertEqual(q["source"].encode()[:q["span"][0]].count(b"\n") + 1, q["line"])

    def test_all_read_subsets_and_truth_outcomes(self):
        for size in (1, 2, 3):
            for reads in permutations("TF!", size):
                for states in product("TF!", repeat=size):
                    group, verdict = panel.classify("".join(reads), "".join(states))
                    possible = set(states) - {"!"}
                    if len(possible) == 1:
                        self.assertEqual(verdict, "always-true" if "T" in possible else "always-false")
                        self.assertEqual(group, "normal" if "!" in states else "closed")
                    else:
                        self.assertEqual(verdict, "unknown")
                        self.assertEqual(group, "mixed" if possible else "abrupt")
        for bad in [("", ""), ("TF", "F"), ("TT", "TT"), ("!", "X"), ("?", "!")]:
            with self.assertRaises(ValueError):
                panel.classify(*bad)

    def test_unbound_not_rescued_by_outer_or_global_values(self):
        unavailable = [e for e in self.labels if e["scope"] in {"deleted", "shadow-local"}]
        self.assertEqual(len(unavailable), 60)
        for row in unavailable:
            self.assertEqual(row["reads"], "!")
            self.assertIsNone(row["absent"])
            self.assertEqual(row["group"], "closed" if row["family"] in {"skipped", "deferred"} else "abrupt")
        ready = [e for e in self.labels if e["scope"] in {"rebound", "deleted-property", "hoisted", "let-ready"}]
        self.assertEqual({e["reads"] for e in ready}, {"F"})

    def test_unreached_does_not_change_local_question(self):
        for language in panel.LANGUAGES:
            rows = [(q, e) for q, e in zip(self.inputs, self.labels, strict=True) if q["language"] == language]

            def projection(scope):
                return [(q["source"].encode()[slice(*q["span"])], e["outcomes"], e["group"])
                        for q, e in rows if e["scope"] == scope]

            self.assertEqual(projection("parameter"), projection("unreached"))
            self.assertEqual(projection("parameter"), projection("shadow-parameter"))
            self.assertEqual(projection("parameter"), projection("captured"))

    def test_free_absence_partition_and_mock_summary(self):
        records = [dict(id=q["id"], answer=answer(q, e))
                   for q, e in zip(self.inputs, self.labels, strict=True)]
        result = panel.score(self.inputs, self.labels, dict(inputs=panel.INPUTS, rows=records))
        self.assertEqual(result["groups"], dict(closed={"unconditional": 415},
                                                normal={"conditional": 108},
                                                mixed={"protected": 69}, abrupt={"protected": 116}))
        for where in ("free-script", "free-function"):
            subset = [e for e in self.labels if e["scope"] == where]
            self.assertEqual(len(subset), 48)
            self.assertEqual(sum(e["absent"] == "!" for e in subset), 36)
            self.assertEqual(result["freeAbsent"][where + "/!/normal"], {"conditional": 24})
            self.assertEqual(result["freeAbsent"][where + "/!/abrupt"], {"protected": 4})
            self.assertTrue(all(e["absent"] != "!" for e in subset if e["group"] == "closed"))

    def test_required_assumption_and_empty_domain(self):
        for item, expected in zip(self.inputs, self.labels, strict=True):
            if expected["group"] not in {"normal", "abrupt"}:
                continue
            mock = answer(item, expected)
            fact = mock["facts"]["truth"]
            if expected["group"] == "normal":
                fact["assumptions"] = []
                self.assertEqual(panel.prior.project(item, expected, mock), "missing-assumption")
                fact["assumptions"] = ["normal evaluation", "external binding"]
                self.assertEqual(panel.prior.project(item, expected, mock), "extra-assumptions")
            else:
                fact.update(complete=True, reasons=[], verdict="always-true", assumptions=["normal evaluation"])
                self.assertEqual(panel.prior.project(item, expected, mock), "false-constant")

    def test_mock_public_queries_do_not_drop_errors(self):
        calls = []

        class Mock:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((file, self.files[file], start, end, facts))
                raise RuntimeError("synthetic failure")

        run = panel.predict(self.inputs, Mock)
        expected = [(q["file"], q["source"], *q["span"], "truth") for q in self.inputs]
        self.assertEqual(calls, expected)
        report = panel.score(self.inputs, self.labels, run)
        self.assertEqual(Counter(r["status"] for r in report["details"]), {"exception": 708})
        run["rows"].reverse()
        with self.assertRaises(ValueError):
            panel.score(self.inputs, self.labels, run)
        run["rows"].reverse()
        run["rows"].pop()
        with self.assertRaises(ValueError):
            panel.score(self.inputs, self.labels, run)
        with self.assertRaises(ValueError):
            panel.predict(self.inputs[:-1], Mock)
