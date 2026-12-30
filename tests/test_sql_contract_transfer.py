"""Check the benchmark, without importing or calling an inspector."""
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.quality import sql_contract_transfer as bench


def mock_answer(case):
    if not case["truth"]:
        return {"facts": {}}
    fact = dict(case["truth"], complete=True)
    fact["evidence"] = [
        dict(role="sql-column", byteOffset=fact.pop("columnOffset")),
        dict(role="sql-value", byteOffset=case["start"]),
    ]
    return {"facts": {"storage_values": fact}}


class ContractTransfer(unittest.TestCase):
    def test_manifest(self):
        bank = list(bench.cases())
        self.assertEqual(bench.digest(bank),
                         "4df87027999abaeec4413cb00f7ba3fbb069f189879735d6ee5747847a216476")
        self.assertEqual(len(bank), 53)
        for case in bank:
            truth = case["truth"]
            if not truth:
                self.assertEqual(bench.score(case, {"facts": {}}), "guarded")
                self.assertEqual(bench.score(case, {}), "invalid")
                self.assertEqual(bench.score(case, {"facts": {"storage_values": {"complete": True}}}),
                                 "unguarded")
                continue
            src = case["source"].encode()
            col = truth["column"]
            offset = truth["columnOffset"]
            self.assertEqual(src[offset:offset + len(col)].lower(), col.encode())
            literal = src[case["start"]:case["end"]]
            self.assertIn(literal, [v[2].encode() for row in bench.ROWS for v in row])
            self.assertEqual(truth["comparison"] == "within",
                             truth["storageClass"] in case["contract"]["expected"][col])
            answer = mock_answer(case)
            self.assertEqual(bench.score(case, answer), "correct")
            answer["facts"]["storage_values"]["evidence"].pop()
            self.assertEqual(bench.score(case, answer), "sql-value")
            self.assertEqual(bench.score(case, {"facts": {}}), "incomplete")

    def test_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            bank = list(bench.cases())
            bench.save(out / "bank.json", bank)
            for name, order in bench.orders(len(bank)).items():
                bench.save(out / (name + ".json"), [[i, mock_answer(bank[i])] for i in order])
            bench.save(out / "summary.json", bench.recount(out))
            self.assertTrue(bench.verify(out)["passed"])
            repeat = out / "repeat.json"
            data = json.loads(repeat.read_bytes())
            data[0][1] = {}
            repeat.write_bytes(bench.encode(data))
            self.assertFalse(bench.recount(out)["stable"])
            with self.assertRaises(ValueError):
                bench.verify(out)
