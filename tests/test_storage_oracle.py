"""Offline arithmetic identities and fake answers only. No analysis engine or hidden draw."""
import unittest

from evaluation.quality import storage_oracle as oracle


def _state(value):
    return dict(complete=True, reasons=[], kind="finite" if type(value) is list else "integer", value=value)


def _interval(low, high):
    return dict(complete=True, reasons=[], interval=dict(lower=low, upper=high))


class TestStorageOracle(unittest.TestCase):
    def test_residue_matches_packed_bits(self):
        for name, width in oracle._BITS.items():
            mask = (1 << width) - 1
            for n in (-2**64, -2**63, -65537, -32768, -129, -1, 0, 127, 128,
                      255, 32768, 65536, 2**31, 2**63 + 3):
                encoded = (n & mask).to_bytes(width // 8, "big")
                self.assertEqual(oracle._store(name, n), int.from_bytes(encoded, "big", signed=name != "char"))
        self.assertEqual([oracle._store("byte", n) for n in range(128, 384)], list(range(-128, 128)))

    def test_promotion_shift_and_truncation(self):
        op = oracle._op
        self.assertEqual(op("byte", 127, "+", 1), 128)
        self.assertEqual(op("int", 2**31 - 1, "+", 1), -(2**31))
        self.assertEqual(op("int", 2**31 - 1, "+", 1, "long"), 2**31)
        self.assertEqual(op("short", -1, ">>>", 33, "long"), 2**31 - 1)
        self.assertEqual(op("long", -1, ">>>", 33), 2**31 - 1)
        self.assertEqual(op("char", 65535, ">>", 1), 32767)
        self.assertEqual(op("long", 1, "<<", -1), -(2**63))
        self.assertEqual(op("int", -(2**31), "/", -1), -(2**31))
        self.assertEqual(op("long", -(2**63), "%", -1), 0)
        for a in (-23, -11, 0, 1, 29):
            for b in (-7, -2, 3, 5):
                q, r = op("short", a, "/", b), op("short", a, "%", b)
                self.assertEqual(a, q * b + r)
                self.assertLess(abs(r), abs(b))
                self.assertGreaterEqual(a * r, 0)

    def test_synthetic_draw_partitions_entire_families(self):
        # This unrelated draw cannot unlock a committed split.
        dummy = b"\0" * 32
        data = oracle._partition(dummy)
        self.assertEqual(data, oracle._partition(dummy))
        family_keys, sources = set(), set()
        for name, size in (("development", 219), ("holdout", 73)):
            queries, labels = data[name]
            self.assertEqual((len(queries), len(labels)), (size, size))
            own = {(r["group"], r["family"]) for r in labels}
            self.assertFalse(own & family_keys)
            family_keys.update(own)
            for query, row in zip(queries, labels, strict=True):
                self.assertEqual(query["id"], row["id"])
                self.assertNotIn(query["source"], sources)
                sources.add(query["source"])
                self.assertEqual(set(query), {"id", "file", "source", "byteOffset", "line"})
            oracle._syntax(queries)
            with self.assertRaises(ValueError):
                oracle._check_split(name, queries, labels)

    def test_no_empty_success_and_bad_json(self):
        empty = oracle._gold([])
        absent = dict(complete=False, reasons=["not observed"])
        self.assertEqual(oracle._state(empty, absent), "empty-withheld")
        self.assertEqual(oracle._interval(empty, absent), "empty-withheld")
        self.assertEqual(oracle._state(empty, _state(1)), "unreached-claim")
        self.assertEqual(oracle._interval(empty, _interval(2, None)), "unreached-claim")
        big = oracle._gold([-(2**63), 0])
        self.assertEqual(oracle._state(big, _state(0)), "omission")
        self.assertEqual(oracle._state(big, _state([-(2**63), 0])), "unsafe-json")
        self.assertEqual(oracle._state(big, absent), "json-withheld")
        self.assertEqual(oracle._interval(big, _interval(-(2**63), 0)), "unsafe-json")
        self.assertEqual(oracle._interval(big, _interval(None, 0)), "json-one-sided")
        self.assertEqual(oracle._interval(big, _interval(-1, 0)), "too-narrow")
        domain = oracle._gold(range(-(2**63), 2**63))
        self.assertEqual(oracle._interval(domain, _interval(None, None)), "uninformative")

    def test_conservative_supersets_and_incorrect_certainty(self):
        gold = oracle._gold([-2, 0, 3])
        self.assertEqual(oracle._state(gold, _state([3, -2, 0])), "exact")
        self.assertEqual(oracle._state(gold, _state([3, -2, 0, 1])), "superset")
        self.assertEqual(oracle._state(gold, _state([-2, 1, 3])), "omission")
        self.assertEqual(oracle._state(gold, _state([False, -2, 3])), "wrong-kind")
        self.assertEqual(oracle._state(gold, _state([-2, 0, 0, 3])), "invalid")
        self.assertEqual(oracle._state(gold, dict(complete=False, reasons=[])), "invalid")
        self.assertEqual(oracle._interval(gold, _interval(-2, 3)), "exact")
        self.assertEqual(oracle._interval(gold, _interval(-2, 5)), "wider")
        self.assertEqual(oracle._interval(gold, _interval(-2, None)), "one-sided")
        self.assertEqual(oracle._interval(gold, _interval(-1, None)), "too-narrow")
        self.assertEqual(oracle._interval(gold, _interval(None, 2)), "too-narrow")
        self.assertEqual(oracle._interval(gold, _interval(4, -2)), "invalid")

    def test_misalignment_and_missing_facts(self):
        point = dict(file="Page.java", line=2, byteOffset=dict(start=15, end=16))
        label = dict(truth=oracle._gold([3]))
        facts = dict(state=_state(3))
        reply = dict(point, language="java", facts=facts)
        self.assertEqual(oracle.classify(point, label, dict(answer=reply)), dict(state="exact", constraints="missing"))
        self.assertEqual(oracle.classify(point, label, dict(answer=dict(reply, line=1)))["state"], "misaligned")
        self.assertEqual(oracle.classify(point, label, dict(problem="unstable"))["constraints"], "unstable")
