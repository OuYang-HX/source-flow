"""Exercise the measurement harness only, using artificial responses."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace

from evaluation.quality.decision_panel import collect, dump, panel, score


class Artificial:
    def __init__(self, sources):
        self.labels = {dump(c["args"]): c["reason"] for c in panel()[1]}

    def decide(self, req):
        file, start, end, fact, _ = req
        reason = self.labels[dump(req)]
        if reason == "observe":
            reason = "indeterminate"
        answer = None
        if reason in ("solved", "indeterminate"):
            answer = dict(file=file, byteOffset=dict(start=start, end=end),
                          facts={fact: dict(complete=reason == "solved")})
        return SimpleNamespace(answer=answer, reason=SimpleNamespace(value=reason))

    def decide_many(self, requests):
        return [self.decide(req) for req in requests]


def list_request(*args):
    return list(args)


class TestDecisionPanel(unittest.TestCase):
    def test_registration(self):
        sources, cases = panel()
        assert len(set(c["id"] for c in cases)) == len(cases) == 38
        for c in cases:
            name, start, end, _, _ = c["args"]
            if name in sources:
                data = sources[name]
                if isinstance(data, str):
                    data = data.encode()
                assert 0 <= start < end <= len(data)

    def test_agreement(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        tmp_path = Path(temp.name)
        collect(Artificial, list_request, tmp_path)
        result = score(tmp_path)
        assert result["passed"]
        assert result["conformance"]["matched"] == 152
        assert result["full_row_agreement"]["matched"] == 114



    def test_faults(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        tmp_path = Path(temp.name)
        class Faulty(Artificial):
            def decide_many(self, requests):
                if len(requests) > 38:
                    raise RuntimeError("synthetic")
                rows = super().decide_many(requests)
                rows[0].answer["extra"] = 12
                rows[1].reason.value = "solved"
                rows[4].answer["byteOffset"]["start"] += 1
                return rows[:-1]

        collect(Faulty, list_request, tmp_path)
        result = score(tmp_path)
        assert not result["passed"]
        assert result["conformance"]["matched"] == 73
        assert result["full_row_agreement"]["matched"] == 34
        assert result["reason_retention"]["invalid_input"]["matched"] == 21
        assert "synthetic" in (tmp_path / "raw.json").read_text()

