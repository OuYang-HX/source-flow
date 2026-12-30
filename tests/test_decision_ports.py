"""Hand-table and refusal controls for decision_ports. No engine queries."""
from collections import Counter
from itertools import product
import unittest

from evaluation.quality import decision_ports as ports


class DecisionPorts(unittest.TestCase):

    def test_separate_population(self):
        q, y = ports.freeze()
        self.assertEqual(ports.digest(ports.manifest()),
                         "9a8cc759ea0867afe0ef0ba0bf2ed3b8a329972ebd961e9457c8b4e91067b0e6")
        self.assertEqual(len(ports.population(q)), 18)
        self.assertEqual(Counter(t["changed"] for t in y), {True: 6, False: 9, None: 9})
        for item in q:
            part, = item["parts"]
            raw = part["source"].encode()
            for r in part["requests"]:
                loc = r["site"]
                lo, hi = (loc["byteOffset"][k] for k in ("start", "end"))
                self.assertEqual(raw[:lo].count(b"\n") + 1, loc["line"])
                token = raw[lo:hi].decode()
                if r["role"] == "return":
                    self.assertTrue(token.startswith("return "))
                    self.assertEqual(token.endswith(";"), not part["file"].endswith(".rs"))
                if "contract" in r:
                    self.assertEqual("booleanInputs" in r["contract"], part["file"].endswith(".js"))

    def test_early_returns(self):
        q, y = ports.freeze()
        for item, label in zip(q, y, strict=True):
            table, = label["parts"]
            leaf = table["leaves"][1]["value"]
            actual = []
            rows = []
            for folded, rim, grid in product((False, True), repeat=3):
                if label["family"] == "excluded":
                    x, z = rim, rim
                elif label["family"] in ("mesh-width", "equal-mesh", "shared-width"):
                    x, z = grid, folded
                else:
                    x, z = folded, rim
                actual.append(8 if x else leaf if z else 91)
                rows.append(dict(args=[folded, rim, grid], result=actual[-1]))
            self.assertEqual(actual, table["results"])
            rows.extend([dict(leaf=8), dict(leaf=leaf, support=len(table["reached"])), dict(leaf=91)])
            verdict, evidence = ports.judge.decision(item["policy"], rows)
            self.assertIs(verdict, label["changed"])
            self.assertEqual(evidence["kind"], label["detail"])

    def test_legacy_and_explicit_are_separate(self):
        q, _ = ports.freeze()
        part = next(t["parts"][0] for t in q if t["parts"][0]["file"].endswith(".js"))
        rows = [{} for _ in part["requests"]]
        req = part["requests"][9]
        legacy = dict(file=part["file"], **req["site"], facts={"guarded_events": dict(
            complete=False, reasons=["unconfirmed inputs"])})
        rows[9] = dict(legacy=legacy, rejected={"type": "ValueError"})
        self.assertEqual(ports._js_guard(part["file"], part, rows), "legacy-only")
        legacy["facts"]["guarded_events"]["complete"] = True
        self.assertEqual(ports._js_guard(part["file"], part, rows), "wrong")
