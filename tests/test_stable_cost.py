"""Non-executable fragments, independent snapshots sharing a file name."""
from hashlib import sha256
import json

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import stable_cost as cost
from jstring import Inspector, Request


def _inputs():
    jobs, expected = [], {}
    for key, name in (("paint", "brush"), ("count", "dots")):
        source = f"class Sketch {{ int draw(int {name}) {{ return {name}; }} }}"
        start = source.rindex(name)
        file = "Sketch.java"
        end = start + len(name)
        jobs.append(dict(id=key, file=file, source=source, start=start, end=end))
        expected[key] = {fact: Inspector({file: source}).decide(
            Request(file, start, end, fact)).to_dict() for fact in cost._FACTS}
    return jobs, expected


class StableCostTest(unittest.TestCase):
    def test_cost(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tmp_path = Path(temp.name)
        jobs, expected = _inputs()
        engine = cost.engine_digest()
        path = cost.measure(tmp_path / "cost.json", jobs, pairs=2)
        raw = path.read_bytes()
        assert b"Sketch" not in raw and b"brush" not in raw
        result = cost._summarize(path, jobs, expected, engine, pairs=2)
        groups = result["groups"]
        assert groups["all"]["count"] == 2
        assert len(groups["all"]["cold"]["oldNs"]) == 2
        assert "medianNewOverOld" not in groups["other"]["repeat"]
        assert groups["solvedBoth"]["count"] + groups["other"]["count"] == 2
        with self.assertRaises(ValueError):
            cost.summarize(path, jobs, expected, engine)
        with self.assertRaises(ValueError):
            cost._summarize(path, jobs[::-1], expected, engine, pairs=2)
        with self.assertRaises(ValueError):
            cost._summarize(path, jobs * 2, expected, engine, pairs=2)

        def reject(change):
            data = json.loads(raw)
            change(data["rows"])
            del data["checksum"]
            data["checksum"] = sha256(cost._compact(data)).hexdigest()
            path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                cost._summarize(path, jobs, expected, engine, pairs=2)

        reject(lambda rows: rows.pop())
        reject(lambda rows: rows.reverse())
        reject(lambda rows: rows.__setitem__(1, rows[0]))
        reject(lambda rows: rows[0].update(answersSha256="0" * 64))
        reject(lambda rows: rows[0]["repeat"].pop())
        for bad in (0, -1, True, 1.5, 2**63):
            reject(lambda rows: rows[0]["cold"].__setitem__(0, bad))
