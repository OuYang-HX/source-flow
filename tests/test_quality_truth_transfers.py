"""Cross-check transfer witnesses and the scorer. No target evaluation."""
from collections import Counter
from itertools import product
import unittest

from evaluation.quality import truth_transfers as panel


def _masks(py):
    # A second derivation: bit i represents world i in 00, 01, 10, 11 order.
    u, v, all_bits = 0b1100, 0b1010, 0b1111
    nu, nv = all_bits ^ u, all_bits ^ v

    def merge(test, yes, no):
        return (test & yes) | ((all_bits ^ test) & no)

    def read(truth_bits, error_bits=0):
        return "".join("!" if error_bits & (1 << i) else "T" if truth_bits & (1 << i) else "F"
                       for i in range(4))

    missing = read(0, all_bits)
    unassigned = nu if py else 0
    return {
        "copy-chain": (read(u), read(u)),
        "source-reset": (read(nu), read(u)),
        "middle-reset": (read(v), read(u)),
        "branch-copy": (read(u), read(merge(v, u, nu))),
        "branch-agreement": (read(merge(u, v, nv)), read(merge(nu, nv, v))),
        "branch-opposition": (read(merge(v, nu, u)), read(merge(v, u, nu))),
        "simultaneous-inversion": (read(u ^ v), read(nu ^ v)),
        "two-writes": (read(u ^ v), read(u | v)),
        "swap": (read(u), read(u)),
        "sequential": (read(u), read(v)),
        "partial-write": (read(u & v, unassigned), read(v)),
        "gated-read": (read(u), read(u, unassigned)),
        "opposite-gate": (read(u), read(0, unassigned)),
        "later-shadow": (missing, read(u)),
        "shadow-gate": (read(u), missing),
        "captured-copy": (read(nu), read(u)),
        "captured-and-local": (read(v), read(u)),
        "captured-object": (read(nu), read(u)),
        "copy-before-write": (read(u), read(v)),
        "new-object": (read(v), read(nv)),
        "choose-peer": (read(u ^ v), read(nu ^ nv)),
        "nested-array": (read(v), read(v)),
        "drop-key": (missing if py else read(0), read(nu)),
        "conditional-drop": (read(0, u if py else 0), read(u)),
        "conditional-rebind": (read(merge(u, v, nv)), read(nv)),
        "complementary-deletion": (read(nu, u if py else 0), read(u, nu if py else 0)),
    }


def _mock(item, expected):
    start, end = item["span"]
    pos = dict(start=start, end=end)
    proved = expected["group"] in {"closed", "normal"}
    return dict(file=item["file"], language=item["language"], line=item["line"], byteOffset=pos,
                facts=dict(truth=dict(complete=proved, verdict=expected["verdict"], byteOffset=dict(pos),
                                      reasons=[] if proved else ["no constant"],
                                      assumptions=["normal evaluation"] if expected["group"] == "normal" else [])))


class TransferPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = panel.corpus()

    def test_independent_masks_and_pairs(self):
        for py in (True, False):
            masks = _masks(py)
            for card in panel._CARDS:
                left, right, direct, choice = panel.certify(card, py)
                self.assertEqual((left, right), masks.pop(card.name))
                self.assertEqual("".join("!" if c == "!" else card.arms[int(c == "F")] for c in direct),
                                 choice)
            self.assertFalse(masks)

    def test_bad_certificates_rejected(self):
        row = panel._CARDS[0]
        for word in range(4):
            fields = row.proof.split()
            fields[word] = "FTFT"
            with self.assertRaises(ValueError):
                panel.certify(row._replace(proof=" ".join(fields)), True)

    def test_all_possible_four_world_domains(self):
        for values in product("TF!", repeat=4):
            group, direction = panel.label("".join(values))
            seen = set(values) - {"!"}
            if not seen:
                self.assertEqual((group, direction), ("abrupt", "unknown"))
            elif len(seen) == 2:
                self.assertEqual((group, direction), ("mixed", "unknown"))
            else:
                self.assertEqual(group, "normal" if "!" in values else "closed")
                self.assertEqual(direction, "always-true" if seen == {"T"} else "always-false")
        with self.assertRaises(ValueError):
            panel.label("TTT")

    def test_locked_counts(self):
        self.assertEqual(panel.prior._digest(self.inputs), panel.INPUTS)
        self.assertEqual(panel.prior._digest(self.labels), panel.LABELS)
        self.assertEqual(len({row["source"] for row in self.inputs}), 104)
        self.assertEqual(Counter(i["language"] for i in self.inputs), {"python": 52, "javascript": 52})
        self.assertEqual(Counter(e["group"] for e in self.labels),
                         {"closed": 36, "normal": 28, "mixed": 20, "abrupt": 20})
        self.assertEqual(Counter(e["mode"] for e in self.labels), {"relation": 52, "choice": 52})

    def test_matched_mock_and_missing_position(self):
        rows = [dict(id=i["id"], answer=_mock(i, e)) for i, e in zip(self.inputs, self.labels, strict=True)]
        run = dict(inputs=panel.INPUTS, rows=rows)
        result = panel.score(self.inputs, self.labels, run)
        self.assertEqual(result["groups"], {"closed": {"unconditional": 36}, "normal": {"conditional": 28},
                                            "mixed": {"protected": 20}, "abrupt": {"protected": 20}})
        self.assertEqual(len(result["pairs"]), 52)
        self.assertTrue(all(set(v) == {"choice", "relation"} for v in result["pairs"].values()))
        rows.reverse()
        with self.assertRaises(ValueError):
            panel.score(self.inputs, self.labels, run)
        rows.reverse()
        rows.pop()
        with self.assertRaises(ValueError):
            panel.score(self.inputs, self.labels, run)

    def test_missing_assumptions_and_empty_domain(self):
        for item, label in zip(self.inputs, self.labels, strict=True):
            answer = _mock(item, label)
            fact = answer["facts"]["truth"]
            if label["group"] == "normal":
                fact["assumptions"] = []
                self.assertEqual(panel.prior.project(item, label, answer), "missing-assumption")
            elif label["group"] in {"mixed", "abrupt"}:
                fact.update(complete=True, reasons=[], assumptions=["normal evaluation"], verdict="always-true")
                self.assertEqual(panel.prior.project(item, label, answer), "false-constant")
            fact["byteOffset"]["start"] += 1
            self.assertEqual(panel.prior.project(item, label, answer), "misplaced")

    def test_mock_public_interface_only(self):
        calls = []

        class Mock:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((file, self.files[file], start, end, facts))
                raise RuntimeError("mock error")

        run = panel.predict(self.inputs, Mock)
        self.assertEqual(calls, [(q["file"], q["source"], *q["span"], "truth") for q in self.inputs])
        report = panel.score(self.inputs, self.labels, run)
        self.assertEqual(Counter(row["status"] for row in report["details"]), {"exception": 104})
        with self.assertRaises(ValueError):
            panel.predict(self.inputs[1:], Mock)
