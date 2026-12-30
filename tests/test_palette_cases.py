"""Check inert text by tracing each cell backwards through writes and bindings."""
import importlib.util
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1] / "evaluation/quality"
spec = importlib.util.spec_from_file_location("paint_records", ROOT / "palette_cases.py")
board = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board)


def trace(record, target):
    births, roots, writes = {}, {}, []
    referenced = set()

    def cell(text):
        name, index = re.fullmatch(r"([a-z])\[(\d+)\]", text).groups()
        referenced.add(name)
        assert int(index) < births[roots[name]][1]
        return roots[name], int(index)

    for line in record["source"].splitlines():
        if "=" not in line:
            continue
        left, right = re.split(r" :?= ", line.strip().rstrip(";"))
        if re.fullmatch(r"[a-z]\[\d+\]", left):
            writes.append((cell(left), int(right) if right.isdecimal() else cell(right)))
            continue
        name = re.search(r"([a-z])(?:\[\]|: number\[\])?$", left)[1]
        assert name not in roots
        if right.isalpha():
            referenced.add(right)
            parent = roots[right]
            if record["mode"] == "shared":
                roots[name] = parent
                continue
            origin, size = parent, births[parent][1]
        else:
            origin = tuple(map(int, re.search(r"[\[{]([0-9, ]+)[\]}]$", right)[1].split(",")))
            size = len(origin)
            assert 2 <= size <= 8 and all(0 <= x <= 12 for x in origin)
        roots[name] = name
        births[name] = len(writes), size, origin

    def lookup(root, index, time):
        start, _, origin = births[root]
        for i in reversed(range(start, time)):
            dst, src = writes[i]
            if dst == (root, index):
                return src if isinstance(src, int) else lookup(*src, i)
        return origin[index] if isinstance(origin, tuple) else lookup(origin, index, start)

    root, index = cell(target)
    assert referenced == set(roots)
    start, size, _ = births[root]
    return dict(initial=[lookup(root, i, start) for i in range(size)],
                final=[lookup(root, i, len(writes)) for i in range(size)],
                index=index, value=lookup(root, index, len(writes)),
                aliases=[x for x in roots if roots[x] == root])


class BoardTest(unittest.TestCase):
    def test_records(self):
        cases = board.frozen()
        self.assertEqual(len(set(x["id"] for x in cases)), 363)
        self.assertEqual(len(cases), 363)
        coverage = {}
        for x in cases:
            key = x["language"], x["mode"]
            stats = coverage.setdefault(key, [0, 0, set(), set()])
            target = x["source"].encode()[x["start"]:x["end"]].decode()
            self.assertEqual(x["source"].split("return ")[1].splitlines()[0].rstrip(";"), target)
            t = x["truth"]
            if x["group"] == "protection":
                self.assertIsNone(t)
                stats[1] += 1
                continue
            self.assertEqual(t, trace(x, target))
            stats[0] += 1
            delta = t["final"].count(x["marker"]) - t["initial"].count(x["marker"])
            stats[2].add((delta > 0) - (delta < 0))
            stats[3].add(t["final"][0] == len(t["final"]) - 1)
        self.assertEqual(len(coverage), 11)
        for stats in coverage.values():
            self.assertEqual(stats, [30, 3, {-1, 0, 1}, {True, False}])

    def test_registration(self):
        self.assertEqual(board.registration(), json.loads(
            (ROOT / "results/palette_cases/registration.json").read_text()))


if __name__ == "__main__":
    unittest.main()
