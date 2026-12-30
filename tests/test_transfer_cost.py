"""Protocol tests only. No parser or engine required."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.quality import transfer_cost as cost


def request(file, start, end, fact, contract):
    assert (file, start, end, fact) == ("sketch.py", 8, 11, "input_transfer")
    return contract["entry"]


class Stub:
    def __init__(self, files):
        self.source = files["sketch.py"]
        self.first = None

    def decide(self, entry):
        def site(word):
            start = self.source.index(word)
            return dict(file="sketch.py", byteOffset=dict(start=start, end=start + len(word)))

        moved = self.source[entry["start"]:entry["end"]] == "pen"
        if moved:
            assert self.first and self.first is not entry
        elif self.first:
            assert self.first is entry
        else:
            self.first = entry
        if "stroke" in self.source:
            status = "exhausted"
            fact = dict(complete=False, comparison="unknown", reasons=["limit"], routes=[])
        else:
            status = "solved"
            route = dict(relation="other" if moved else "entry", origin=site("color"),
                         calls=[site("dot(color)")])
            fact = dict(complete=True, comparison="no-copy" if moved else "all-copies",
                        reasons=[], routes=[route])
        fact["status"] = status
        return SimpleNamespace(reason=SimpleNamespace(value=status),
                               answer=dict(facts=dict(input_transfer=fact)))


class Protocol(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "rows"
        patcher = patch.object(cost, "CASES", ((1, 1, 0), (7, 3, 48)))
        patcher.start()
        self.addCleanup(patcher.stop)
        cost.collect(Stub, request, self.path)

    def test_counts(self):
        a, b = cost.summarize(self.path)["groups"]
        self.assertEqual(a["costs"]["move/solved"]["n"], 16)
        self.assertEqual(b["counts"]["warm/repeat/exhausted"], 2)
        self.assertNotIn("first/solved", b["costs"])
        self.assertEqual(b["causes"], {"exhausted/limit": 54})

    def test_integrity(self):
        lines = self.path.read_text().splitlines(True)
        for damaged in (lines[:-1], lines + lines[:1], lines[::-1],
                        [lines[0].replace("solved", "unsupported")] + lines[1:]):
            self.path.write_text("".join(damaged))
            with self.assertRaises(ValueError):
                cost.summarize(self.path)

    def test_semantics_after_rehash(self):
        lines = self.path.read_text().splitlines(True)
        for index in (0, 1, 18):
            row = json.loads(lines[index])
            row.pop("sha256")
            if index == 0:
                row["ticks_ns"][1] = row["ticks_ns"][0]
            elif index == 1:
                row["results"][2]["routes"][0][2][0][0] += 1
            else:
                row["results"][0]["routes"] = [["entry", [0, 1], []]]
            row["sha256"] = cost._digest(cost._encode(row))
            changed = lines.copy()
            changed[index] = cost._encode(row) + "\n"
            self.path.write_text("".join(changed))
            with self.assertRaises(ValueError):
                cost.summarize(self.path)
