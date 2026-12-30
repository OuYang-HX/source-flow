"""Synthetic decisions only. Drawing texts stay opaque."""
import json
import tempfile
import unittest
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.quality import graph_cost as g


def site(span):
    return dict(file=g.FILE, byteOffset=dict(start=span[0], end=span[1]))


def answer(arm, moved, status="solved"):
    solved = status == "solved"
    relation = "other" if moved else "entry"
    comparison = "no-copy" if moved else "all-copies"
    result = dict(status=status, complete=solved, reasons=[] if solved else ["limit"],
                  comparison=comparison if solved else "unknown", assumptions=[])
    leaf = dict(relation=relation, origin=site(spans["color"]))
    if arm == "A":
        result["routes"] = [dict(leaf, calls=list(map(site, calls)))
                            for calls in product(*levels)] if solved else []
    else:
        result.update(kind="transfer-graph", nodes=[])
        if solved:
            for i, layer in enumerate(levels):
                choices = [dict(to=i + 1, steps=[dict(call=site(span))]) for span in layer]
                result["nodes"].append(dict(id=i, choices=choices))
            result["nodes"].append(dict(leaf, id=len(levels)))
            n = str(CASE[1] ** CASE[0])
            result.update(root=0, pathCount=n, relationCounts={
                key: n if key == relation else "0" for key in g.RELATIONS})
    return result


CASE = (3, 2, 0)
text, spans, levels = g._drawing(*CASE)


class View:
    def __init__(self, files):
        self.calls = []

    def decide(self, req):
        file, start, end, fact, params = req
        moved = len(self.calls) == 2
        if len(self.calls) == 1:
            assert self.calls[0] is req
        assert [start, end] == spans["ink"]
        assert params["entry"]["start"] == spans["pen" if moved else "color"][0]
        self.calls.append(req)
        arm = "A" if fact == "input_transfer" else "B"
        status = "exhausted" if moved and arm == "A" else "solved"
        return SimpleNamespace(reason=SimpleNamespace(value=status),
                               answer={"facts": {fact: answer(arm, moved, status)}})


class Audit(unittest.TestCase):
    def test_log(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(g, "CASES", (CASE,)):
            path = Path(tmp) / "sample"
            g.collect(View, lambda *args: args, path)
            with self.assertRaises(FileExistsError):
                g.collect(View, tuple, path)
            group = g.summarize(path)["groups"][0]
            self.assertEqual(group["costs"]["move/exhausted/solved"]["n"], 16)
            self.assertEqual(group["costs"]["first/solved/solved"]["n"], 16)
            lines = path.read_bytes().splitlines(keepends=True)
            self.assertEqual(len(lines), 36)
            self.assertEqual("".join(json.loads(x)["arm"] for x in lines), "ABBA" * 9)
            self.assertNotIn("evidence", json.loads(lines[2])["results"][0])
            for changed in (lines[:-1], lines + lines[:1], lines[::-1]):
                path.write_bytes(b"".join(changed))
                with self.assertRaises(ValueError):
                    g.summarize(path)
            row = json.loads(lines[2])
            row["results"][0]["edges"] = 99
            del row["sha256"]
            row["sha256"] = g._hash(g._encode(row))
            lines[2] = g._encode(row) + b"\n"
            path.write_bytes(b"".join(lines))
            with self.assertRaisesRegex(ValueError, "reference"):
                g.summarize(path)

    def test_evidence(self):
        for arm in "AB":
            fact = answer(arm, False)
            if arm == "A":
                fact["routes"][1] = fact["routes"][0]
            else:
                choices = fact["nodes"][0]["choices"]
                choices[1] = choices[0]
            with self.assertRaises(ValueError):
                g._validate(arm, "first", fact, spans, levels)
            fact = answer(arm, False, "unsupported")
            g._validate(arm, "first", fact, spans, levels)
            fact["routes" if arm == "A" else "nodes"].append({})
            with self.assertRaises(ValueError):
                g._validate(arm, "first", fact, spans, levels)
        for change in (dict(pathCount="08"), dict(root=False), dict(complete=1),
                       dict(comparison="mixed"), dict(relationCounts={})):
            with self.assertRaises(ValueError):
                g._validate("B", "first", dict(answer("B", False), **change), spans, levels)

    def test_paired(self):
        stats = g._stats([(1, 5), (10, 10), (100, 20)])
        self.assertEqual(stats["median_B_over_A"], 1)
        self.assertEqual(g._stats([(1, 10), (2, 9), (20, 20)])["median_B_over_A"], 4.5)
