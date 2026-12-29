"""Type alias registration and scoring checks. No analyzer or TypeScript runtime."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import type_aliases as protocol


def _mock(query, label):
    offset = dict(zip(("start", "end"), query["span"], strict=True))
    complete = label["verdict"] != "unknown"
    fact = dict(complete=complete, verdict=label["verdict"], assumptions=list(label["required"]),
                reasons=[] if complete else ["outside proof"], byteOffset=offset.copy())
    return dict(language=query["language"], file=query["file"], line=query["line"],
                byteOffset=offset, facts={"declared_truth": fact})


class TypeAliasRegistration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = protocol.freeze()

    def test_sealed_population_and_positions(self):
        report = protocol.summary(self.inputs, self.labels)
        self.assertEqual((report["inputs"], report["labels"]), (protocol.INPUTS, protocol.LABELS))
        self.assertEqual((report["total"], report["distinct"]), (221, 221))
        self.assertEqual(report["basis"], {"declared": 75, "independent": 46, "mixed": 69,
                                           "empty": 10, "unsupported": 21})
        for i, (q, label) in enumerate(zip(self.inputs, self.labels, strict=True), 1):
            self.assertEqual(q["id"], i)
            self.assertEqual(label["id"], i)
            data = q["source"].encode()
            start, end = q["span"]
            self.assertEqual(data[:start].count(b"\n") + 1, q["line"])
            self.assertLess(len(data[:start].decode()), start)
            self.assertTrue(data[start:end].decode().strip())
            self.assertNotIn("§", q["source"])
            self.assertTrue(q["file"].endswith(".ts" if q["language"] == "typescript" else ".tsx"))

    def test_finite_witnesses_and_erasure(self):
        for label in self.labels:
            basis = label["basis"]
            with self.subTest(id=label["id"], basis=basis):
                expected = ["declared TypeScript types"] if basis == "declared" else []
                self.assertEqual(label["required"], expected)
                if basis == "unsupported":
                    self.assertFalse(label["witnesses"] or label["excluded"] or label["erased"])
                    continue
                normal = label["witnesses"]
                reached = {v for v, _, _ in normal}
                self.assertEqual(len(reached), len(normal))
                self.assertTrue(reached.isdisjoint(label["excluded"]))
                erased = {v: (final, truth) for v, final, truth in label["erased"]}
                self.assertTrue(set(label["excluded"]).isdisjoint(erased))
                for value, final, truth in normal:
                    self.assertEqual(erased[value], (final, truth))
                possible = {truth for _, _, truth in normal}
                all_values = {truth for _, truth in erased.values()}
                if basis == "mixed":
                    self.assertEqual(possible, {False, True})
                elif basis == "empty":
                    self.assertFalse(normal)
                    self.assertTrue(label["excluded"])
                else:
                    self.assertEqual(possible, {label["verdict"] == "always-true"})
                    self.assertEqual(all_values, {False, True} if basis == "declared" else possible)

    def test_chain_policy_and_uninitialized_controls(self):
        counts = Counter()
        for q, label in zip(self.inputs, self.labels, strict=True):
            if label["group"] in {"chain", "over-depth"}:
                depth = q["source"].count("type ")
                self.assertEqual(depth, label["depth"])
                self.assertEqual(label["basis"], "declared" if depth <= 16 else "unsupported")
                counts[depth] += 1
            if label["group"] in {"scope", "ambiguous", "cycle", "unresolved"}:
                self.assertEqual((label["basis"], label["verdict"]), ("unsupported", "unknown"))
        self.assertEqual(counts, {depth: 2 for depth in (*range(2, 9), 16, 17, 18)})

    def test_copies_and_overwrites(self):
        flipped = False
        for query, label in zip(self.inputs, self.labels, strict=True):
            if label["group"] == "saved-value":
                for original, final, _ in label["witnesses"]:
                    self.assertEqual(final, original)
            if label["group"] in {"overwrite", "two-writes"}:
                assigned = query["source"].rsplit("chip = ", 1)[1].split(";")[0]
                expected = "always-false" if assigned in ("0", "false") else "always-true"
                self.assertEqual(label["verdict"], expected)
                self.assertEqual(label["basis"], "independent")
                flipped |= any(original != final for original, final, _ in label["witnesses"])
        self.assertTrue(flipped)

    def _predictions(self):
        return dict(inputs=protocol.INPUTS,
                    rows=[dict(id=q["id"], answer=_mock(q, label))
                          for q, label in zip(self.inputs, self.labels, strict=True)])

    def test_mock_projection_and_unknowns(self):
        predictions = self._predictions()
        frozen = deepcopy(predictions)
        report = protocol.score(self.inputs, self.labels, predictions)
        self.assertEqual(Counter(r["outcome"] for r in report["rows"]),
                         {"declared": 75, "independent": 46, "protected": 100})
        self.assertEqual(predictions, frozen)
        cases = {label["basis"]: (q, label)
                 for q, label in zip(self.inputs, self.labels, strict=True)}
        for basis, outcome in (("mixed", "false-constant"), ("empty", "empty-direction"),
                               ("unsupported", "unsupported-direction")):
            q, label = cases[basis]
            mock = _mock(q, label)
            fact = mock["facts"]["declared_truth"]
            fact.update(complete=True, verdict="always-false", reasons=[])
            self.assertEqual(protocol.project(q, label, mock), outcome)
        for basis, assumptions, outcome in (("declared", [], "missing-assumption"),
                                             ("independent", [protocol.ASSUMPTION], "extra-assumptions")):
            q, label = cases[basis]
            mock = _mock(q, label)
            mock["facts"]["declared_truth"]["assumptions"] = assumptions
            self.assertEqual(protocol.project(q, label, mock), outcome)
        q, label = cases["declared"]
        mock = _mock(q, label)
        fact = mock["facts"]["declared_truth"]
        fact.update(complete=False, verdict="unknown")
        self.assertEqual(protocol.project(q, label, mock), "invalid")
        fact["reasons"] = ["unresolved declaration"]
        self.assertEqual(protocol.project(q, label, mock), "unresolved")
        fact["byteOffset"]["start"] += 1
        self.assertEqual(protocol.project(q, label, mock), "misplaced")

    def test_tampering_rejected(self):
        predictions = self._predictions()
        changed = deepcopy(self.labels)
        changed[0]["group"] = "stale"
        with self.assertRaises(ValueError):
            protocol.score(self.inputs, changed, predictions)
        predictions["rows"].reverse()
        with self.assertRaises(ValueError):
            protocol.score(self.inputs, self.labels, predictions)
        predictions["rows"].reverse()
        predictions["rows"].pop()
        with self.assertRaises(ValueError):
            protocol.score(self.inputs, self.labels, predictions)

    def test_only_public_position_and_selector(self):
        calls = []

        class FakeInspector:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((file, self.files[file], start, end, facts))
                raise LookupError

        predictions = protocol._query(self.inputs, FakeInspector)
        self.assertEqual(calls, [(q["file"], q["source"], *q["span"], "declared_truth") for q in self.inputs])
        report = protocol.score(self.inputs, self.labels, predictions)
        self.assertEqual(Counter(r["outcome"] for r in report["rows"]), {"exception": len(self.inputs)})
