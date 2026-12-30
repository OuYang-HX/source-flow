import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import palette_cost as cost


class PaletteCostTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "raw"
        self.jobs = [dict(id=k, file="hidden.file", source="private", start=0, end=1)
                     for k in "abc"]
        self.expected = {k: {f: dict(reason="answer", detail=[f, k]) for f in
                             ("state", "sequence_state")} for k in "abc"}
        self.engine = "a" * 64
        calls = []

        def trial(jobs, fact):
            pair = len(calls) // 2
            ids = "".join(job["id"] for job in jobs)
            calls.append((ids, fact))
            factor = pair + 1 if fact == "state" else 24 - pair
            ns = [factor * ("abc".index(k) + 1) for k in ids]
            return dict(cold=ns, repeat=[2 * n for n in ns],
                        answersSha256=cost._digest([[k, self.expected[k][fact]] for k in ids]))

        with patch.object(cost, "engine_digest", return_value=self.engine), \
                patch.object(cost, "_trial", trial):
            cost.measure(self.path, self.jobs)
            self.calls = calls.copy()
            with self.assertRaises(FileExistsError):
                cost.measure(self.path, self.jobs)

    def summary(self, **groups):
        return cost.summarize(self.path, self.jobs, self.expected, self.engine, groups)

    def test_rotation(self):
        for i in range(24):
            order = ("abc", "bca", "cab")[i // 8]
            facts = ["state", "sequence_state"]
            self.assertEqual(self.calls[2*i:2*i+2], [(order, f) for f in
                                                    (facts[::-1] if i % 2 else facts)])
        for value in ("private", "hidden.file", "detail"):
            self.assertNotIn(value, self.path.read_text())
        result = self.summary(one=["a"], two=["a", "b"], empty=[])
        self.assertEqual(result["all"]["cold"]["state"], list(range(6, 145, 6)))
        self.assertEqual(result["two"]["repeat"]["sequence_state"], list(range(144, 0, -6)))
        one = result["one"]["cold"]
        self.assertEqual(one["stateP95Ns"], 23)
        self.assertEqual(one["sequenceMedianNs"], 12.5)
        self.assertEqual(one["medianRatio"], (12/13 + 13/12)/2)
        self.assertIsNone(result["empty"]["repeat"]["medianRatio"])
        self.assertEqual(result["empty"]["cold"]["state"], [0] * 24)

    def test_inventory(self):
        for group in (["a", "a"], ["x"], [True], "a"):
            with self.assertRaises(ValueError):
                self.summary(bad=group)
        with self.assertRaises(ValueError):
            self.summary(all=[])
        self.expected["c"]["sequence_state"]["detail"].append(1)
        with self.assertRaises(ValueError):
            self.summary()

    def test_tampering(self):
        raw = self.path.read_bytes()
        for key, value in (("pair", False), ("fact", "sequence_state"), ("offset", False),
                           ("cold", [True, 2, 3]), ("repeat", [0, 2, 3]), ("extra", 0),
                           ("answersSha256", json.loads(raw)["rows"][16]["answersSha256"])):
            data = json.loads(raw)
            data["rows"][0][key] = value
            del data["checksum"]
            data["checksum"] = cost._digest(data)
            self.path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                self.summary()
        self.path.write_bytes(raw + b" ")
        with self.assertRaises(ValueError):
            self.summary()
