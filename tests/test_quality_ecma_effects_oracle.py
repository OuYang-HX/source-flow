"""Registration, public request and mocked positional projection. No analyzer."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import ecma_effects_oracle as oracle


def _mock(q, label):
    def point(p):
        return dict(file=q["file"], line=p["line"], byteOffset=p["byteOffset"].copy())

    def bound(p, number):
        return dict(**point(p), slot=1, block=2, id=number)

    complete = label["status"] != "unknown"
    uses = [bound(p, i) for i, p in enumerate(label["firstUses"])]
    stops = [dict(kind="overwrite", definition=i + 1, **point(p))
             for i, p in enumerate(label["overwrites"])]
    stops.extend(dict(kind=k) for k in label["ends"])
    fact = dict(kind="local-write-uses", complete=complete, status=label["status"],
                assumptions=[], reasons=[] if complete else ["outside domain"],
                definition=bound(q, 0) if complete else None, firstUses=uses, stops=stops)
    return dict(**point(q), language=q["language"], facts={"use_paths": fact})


class ECMAScriptEffectsOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queries, cls.labels = oracle.freeze()

    def _pairs(self):
        return zip(self.queries, self.labels, strict=True)

    def _find(self, predicate):
        q, label = next((q, label) for q, label in self._pairs() if predicate(label))
        mock = _mock(q, label)
        return q, label, mock, mock["facts"]["use_paths"]

    def _predictions(self):
        return dict(inputs=oracle.INPUTS, rows=[dict(id=q["id"], answer=_mock(q, label))
                                               for q, label in self._pairs()])

    def test_inputs_and_utf8_locations(self):
        stats = oracle.summary(self.queries, self.labels)
        self.assertEqual((stats["inputs"], stats["labels"]), (oracle.INPUTS, oracle.LABELS))
        self.assertEqual((stats["total"], stats["uniqueTemplates"]), (306, 111))
        self.assertEqual(len({q["source"] for q in self.queries}), 301)
        seen = set()
        for i, (q, label) in enumerate(self._pairs(), 1):
            self.assertEqual((q["id"], label["id"]), (i, i))
            point = label["points"]["D"]
            self.assertEqual((q["line"], q["byteOffset"]), (point["line"], point["byteOffset"]))
            data = q["source"].encode()
            tokens = set()
            for p in label["points"].values():
                start, end = p["byteOffset"]["start"], p["byteOffset"]["end"]
                self.assertEqual(p["line"], 1 + data[:start].count(b"\n"))
                self.assertLess(len(data[:start].decode()), start)
                tokens.add(data[start:end].decode())
            self.assertEqual(len(tokens), 1)
            self.assertTrue(next(iter(tokens)).isidentifier())
            seen.add((q["language"], q["source"], q["byteOffset"]["start"]))
        self.assertEqual(len(seen), 306)

    def test_complete_path_witnesses(self):
        for _, label in self._pairs():
            if label["status"] == "unknown":
                self.assertFalse(label["paths"] or label["firstUses"] or label["overwrites"] or label["ends"])
                continue
            with self.subTest(id=label["id"]):
                points = label["points"]
                self.assertEqual(set(points), set("".join(label["paths"]).upper()) - {"!", "*"})
                events = set()
                for word in label["paths"]:
                    self.assertFalse(set(word[:-1]) & {"!", "*"})
                    if "D" in word:
                        events.add((word + "!")[word.index("D") + 1])
                self.assertTrue(events)
                direction = {char.islower() for char in events}
                status = "may" if len(direction) == 2 else "must" if True in direction else "never"
                self.assertEqual(label["status"], status)
                self.assertCountEqual(label["firstUses"], [points[k.upper()] for k in events if k.islower()])
                self.assertCountEqual(label["overwrites"], [points[k] for k in events if k.isupper()])
                self.assertCountEqual(label["ends"], [{"!": "exit", "*": "cycle"}[k] for k in events if k in "!*"])

    def test_perfect_mock_and_reordered_requests(self):
        predictions = self._predictions()
        report = oracle.score(self.queries, self.labels, predictions)
        self.assertEqual(report["outcomes"], {"correct": 271, "guarded": 35})
        self.assertEqual(report["exactByConditions"], {"none": 271})
        predictions["rows"].reverse()
        with self.assertRaises(ValueError):
            oracle.score(self.queries, self.labels, predictions)
        predictions["rows"].reverse()
        predictions["rows"].pop()
        with self.assertRaises(ValueError):
            oracle.score(self.queries, self.labels, predictions)
        changed = deepcopy(self.labels)
        changed[0]["points"].clear()
        with self.assertRaises(ValueError):
            oracle.score(self.queries, changed, self._predictions())

    def test_status_and_assumptions_are_distinct(self):
        q, label, answer, fact = self._find(lambda r: r["status"] == "may")
        fact["assumptions"] = ["normal evaluation"]
        row = oracle.project(q, label, answer)
        self.assertEqual((row["outcome"], row["conditions"]), ("correct", "conditional"))
        del fact["assumptions"]
        self.assertEqual(oracle.project(q, label, answer)["conditions"], "absent")
        fact["status"] = "never"
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "misleading")
        fact.update(complete=False, status="unknown", reasons=["no proof"])
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "unresolved")
        fact["reasons"].clear()
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "invalid")
        q, label, answer, fact = self._find(lambda r: r["status"] == "unknown")
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "guarded")
        fact.update(complete=True, status="must", reasons=[],
                    definition=dict(file=q["file"], line=q["line"], byteOffset=q["byteOffset"], slot=2, block=0, id=3))
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "guard-direction")

    def test_exact_start_and_binding_identity(self):
        q, label, answer, fact = self._find(lambda r: bool(r["firstUses"]))
        answer["line"] += 1
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "wrong-position")
        answer["line"] -= 1
        fact["definition"]["id"] = False
        self.assertEqual(oracle.project(q, label, answer)["outcome"], "wrong-definition")
        fact["definition"]["id"] = 0
        fact["firstUses"][0]["slot"] += 1
        self.assertEqual(oracle.project(q, label, answer)["evidence"], "invalid-read")
        fact["firstUses"].clear()
        result = oracle.project(q, label, answer)
        self.assertEqual((result["outcome"], result["evidence"]), ("correct", "different-evidence"))
        self.assertTrue(result["changes"]["reads"]["missing"])

    def test_stops_scored_by_position_or_kind(self):
        q, label, answer, fact = self._find(lambda r: bool(r["overwrites"]))
        fact["stops"][0]["definition"] = -1
        self.assertEqual(oracle.project(q, label, answer)["evidence"], "invalid-overwrite")
        fact["stops"].pop(0)
        self.assertEqual(oracle.project(q, label, answer)["evidence"], "different-evidence")
        q, label, answer, fact = self._find(lambda r: "cycle" in r["ends"])
        fact["stops"].append(dict(kind="cycle", block=5))
        self.assertEqual(oracle.project(q, label, answer)["evidence"], "exact")
        fact["stops"] = [s for s in fact["stops"] if s["kind"] != "cycle"]
        self.assertEqual(oracle.project(q, label, answer)["evidence"], "different-evidence")

    def test_mock_public_api_and_per_item_exceptions(self):
        calls = []

        class FakeInspector:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((self.files[file], file, start, end, facts))
                raise ValueError("simulated")

        rows = oracle._query(self.queries, FakeInspector)
        self.assertEqual(calls, [(q["source"], q["file"], q["byteOffset"]["start"],
                                  q["byteOffset"]["end"], "use_paths") for q in self.queries])
        report = oracle.score(self.queries, self.labels, rows)
        self.assertEqual(report["outcomes"], Counter(exception=len(calls)))
