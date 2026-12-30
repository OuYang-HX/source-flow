"""Self-tests of the independent model and scorer. No data split is opened."""
import unittest

from evaluation.quality import partition_oracle as oracle


class PartitionOracleTests(unittest.TestCase):
    def test_order_and_int_arithmetic(self):
        q = oracle._Trace(dict(level=2))
        value = q.expr(oracle.call("pack", oracle.bump("post+", "level"),
                                   oracle.update("level", "*", 4), oracle.bump("pre-", "level")))
        self.assertEqual((value, q.env["level"]), (2*31 - 7*12 + 11, 11))
        self.assertEqual(oracle._calc("*", -(2**31), -1), -(2**31))
        self.assertEqual(oracle._calc("+", 2**31-1, 1), -(2**31))

    def test_selection_follows_only_arriving_paths(self):
        source, truth = oracle._emit((
            oracle.num("row", 9),
            oracle.branch("p", [oracle.ret(20)]),
            oracle.finish(oracle.mul("row", 3)),
        ))
        self.assertEqual(truth, dict(method=[27, 20], expression=[27]))
        raw, spans = oracle._markers(source)
        pos = spans["expression"]["byteOffset"]
        self.assertEqual(raw.encode()[pos["start"]:pos["end"]], b"row * 3")
        self.assertEqual(raw.encode()[:pos["start"]].count(b"\n")+1, spans["expression"]["line"])

    def test_ordering_and_scope(self):
        q = oracle._Trace({})
        self.assertEqual(q.run((
            oracle.num("panel", 4),
            oracle.block(oracle.num("offset", 5), oracle.put("panel", oracle.add("offset", 1))),
            oracle.block(oracle.num("offset", 2), oracle.put("panel", oracle.mul("panel", "offset"))),
            oracle.ret("panel"),
        )), 12)
        self.assertNotIn("offset", q.env)

    def test_two_apis_have_the_same_labels(self):
        unit = dict(id="q", file="Panel.java", byteOffset=dict(start=35, end=38), line=3,
                    family="test", stratum="simple", selection="method", values=[1, 4],
                    interval=dict(lower=1, upper=4))
        reference = dict(questions="testset", labels=[unit])
        ok = dict(complete=True, reasons=[])
        done = dict(ok, kind="finite", elementKind="integer", value=[1, 4])
        span = dict(ok, kind="integer", interval=dict(lower=1, upper=4))
        for pair in oracle._KEYS:
            a, b = pair.split(",")
            row = dict(file=unit["file"], byteOffset=unit["byteOffset"], line=3, language="java",
                       facts={a: done, b: span})
            data = dict(engine="test", facts=pair, questions="testset",
                        rows=[dict(id="q", first=row, repeat=row)])
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"exact": 1})
            row["facts"][a] = dict(done, value=[1, 2, 4])
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"wide": 1})
            row["facts"][a] = dict(done, value=[1, 2])
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"lost": 1})
            row["facts"][a] = dict(done, value=[True, 4])
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"schema": 1})
            row["facts"][a] = done
            row["facts"][b] = dict(span, interval=dict(lower=2, upper=4))
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"lost": 1})
            row["facts"][b] = dict(span, interval=dict(lower=1, upper=None))
            self.assertEqual(oracle.score(reference, data)["totals"]["joint"], {"wide": 1})
            with self.assertRaises(ValueError):
                oracle.score(reference, dict(data, rows=[]))

    def test_unresolved_is_different_from_a_wrong_claim(self):
        ok = dict(complete=True, reasons=[], kind="integer", value=3)
        missing = dict(complete=False, reasons=["out of scope"])
        self.assertEqual(oracle._classify({}, ok, "state"), "overclaim")
        self.assertEqual(oracle._classify({}, missing, "state"), "deferred")
        self.assertEqual(oracle._classify(dict(values=[1]), missing, "state"), "unknown")
        self.assertEqual(oracle._classify({}, dict(missing, value=3), "state"), "uncleared")
        self.assertEqual(oracle._joint("lost", "wide"), "lost")
        self.assertEqual(oracle._joint("exact", "unknown"), "unknown")


if __name__ == "__main__":
    unittest.main()
