import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import nest_cost as cost


ENGINE = "b" * 64


def answer(size):
    return {"result": {"size": size, "detail": "private reply"}}


class Reply:
    def __init__(self, size):
        self.size = size

    def to_dict(self):
        return answer(self.size)


class TimingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "trace"
        self.jobs = [dict(id=str(i), file="private.draw", source="paint()", start=0,
                          end=7, size=i, maximum=9) for i in range(3)]
        self.expected = {str(i): answer(i) for i in range(3)}
        self.changed = {str(i): answer(int(i == 0)) for i in range(3)}
        self.groups = {"one": ["1"], "others": ["2", "0"]}
        self.views = []
        self.clock = 0
        test = self

        class View:
            def __init__(self, sources):
                test.assertEqual(sources, {"private.draw": "paint()"})
                test.views.append(self)
                test.clock += 10
                self.requests = []

            def decide(self, request):
                self.requests.append(request)
                test.clock += len(test.views) + len(self.requests)
                return Reply(request[-1]["size"])

        with patch.object(cost, "engine_digest", return_value=ENGINE), \
                patch.object(cost, "Inspector", View), \
                patch.object(cost, "Request", lambda *args: args), \
                patch.object(cost, "perf_counter_ns", lambda: self.clock):
            cost.measure(self.path, self.jobs)
            with self.assertRaises(FileExistsError):
                cost.measure(self.path, self.jobs)
        self.raw = self.path.read_bytes()

    def summary(self):
        return cost.summarize(self.path, self.jobs, self.expected, self.changed, ENGINE, self.groups)

    def test_design(self):
        self.assertEqual(len(self.views), 72)
        for n, view in enumerate(self.views):
            size = (n // 24 + n) % 3
            first, second, changed = view.requests
            self.assertIs(first, second)
            self.assertEqual(first, ("private.draw", 0, 7, "loop_work", {"size": size, "maximum": 9}))
            self.assertEqual(changed, (*first[:-1], {"size": int(size == 0), "maximum": 9}))
        for secret in (b"private", b"paint", b"detail"):
            self.assertNotIn(secret, self.raw)
        summary = self.summary()
        self.assertEqual(summary["all"]["cold"], dict(roundNs=[39 + 9*i for i in range(24)],
                                                       medianNs=142.5, p95Ns=237))
        self.assertEqual(summary["one"]["repeat"]["roundNs"][8], 27)
        self.assertEqual(summary["others"]["changed"]["roundNs"][0], 10)

    def test_reject_rehashed_rows(self):
        for field, value in (("index", False), ("position", 0.0), ("round", False),
                             ("ns", [1, True, 3]), ("ns", [1, 0, 3]), ("extra", 1)):
            self.reject(lambda rows: rows[0].update({field: value}))
        for mode in range(3):
            self.reject(lambda rows: rows[-1]["answersSha256"].__setitem__(mode, ENGINE))
        self.reject(lambda rows: rows.reverse())
        self.reject(lambda rows: rows.pop())

    def reject(self, mutate):
        data = json.loads(self.raw)
        mutate(data["rows"])
        data["rowsSha256"] = cost._digest(data["rows"])
        self.path.write_bytes(cost._compact(data))
        with self.assertRaises(ValueError):
            self.summary()

    def test_inputs(self):
        for field in ("size", "maximum", "start", "end"):
            with patch.dict(self.jobs[0], {field: False}), self.assertRaises(ValueError):
                self.summary()
        for groups in ({"all": ["1"]}, {"a": ["0", "0"]}, {"a": ["0"], "b": ["0"]},
                       {"a": ["unknown"]}):
            with patch.dict(self.groups, groups, clear=True), self.assertRaises(ValueError):
                self.summary()
        for answers in (self.expected, self.changed):
            with patch.dict(answers["0"]["result"], detail="different"), self.assertRaises(ValueError):
                self.summary()
        self.path.write_bytes(self.raw + b" ")
        with self.assertRaises(ValueError):
            self.summary()
