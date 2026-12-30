import ctypes
import hashlib
import json
from itertools import product
from pathlib import Path
import re
import unittest

from evaluation.quality import ruler_cases as rc

ROOT = Path(rc.__file__).parent / "results/ruler_cases"
CAST = {"byte": ctypes.c_int8, "int": ctypes.c_int32, "long": ctypes.c_int64}


class Rulers(unittest.TestCase):
    def test_registration(self):
        rows = rc.cases()
        frozen = (ROOT / "registration.json").read_bytes()
        self.assertEqual(hashlib.sha256(frozen).hexdigest(), "40d69c82985a9c027002e6d872cef4f56146b83d5bcee932142af829860d0718")
        self.assertEqual(json.loads(frozen), rc.registration(rows))
        self.assertEqual(len(rows), 116)
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), len(rows))

    def test_independent_reference(self):
        for row in rc.cases():
            with self.subTest(case=row["id"]):
                self.check_row(row)

    def check_row(self, row):
        src = row["source"]
        header, method, *lines, ret, close, end = src.splitlines()
        self.assertEqual((header, close, end), ("class Paint {", "  }", "}"))
        kind, extra = re.fullmatch(r"  static (int|long) width\(byte x(, byte y)?\) \{", method).groups()
        selected = src.encode()[row["start"]:row["end"]].decode()
        self.assertEqual(ret, "    return " + selected + ";")
        self.assertEqual(row["start"], src.encode().rindex(selected.encode()))
        left, right = selected.split(" - ")
        types = {"x": "byte"}
        if extra:
            types["y"] = "byte"
        low, high = -128, 127
        ops = []
        for line in lines:
            cut = re.fullmatch(r"    if \(x ([<>]) (-?\d+)\) return 0;", line)
            if cut:
                self.assertFalse(ops)
                n = int(cut[2])
                if cut[1] == "<":
                    low = max(low, n)
                else:
                    high = min(high, n)
                continue
            decl, dst, cast, base, op, literal, suffix = re.fullmatch(
                r"    (?:(byte|int|long) )?(\w+) = (\(byte\) )?(\w+)(?: ([+-]) (\d+)(L?))?;", line
            ).groups()
            self.assertEqual(decl is None, dst in types)
            target = decl or types[dst]
            if literal:
                self.assertLessEqual(int(literal), 2**(63 if suffix else 31) - 1)
            promote = "long" if suffix or types[base] == "long" else "int"
            self.assertEqual(bool(cast), target == "byte")
            if promote == "long":
                self.assertTrue(cast or target == "long")
            types[dst] = target
            ops.append((dst, base, int((op or "+") + (literal or "0")), CAST[promote], CAST[target]))
        self.assertEqual(kind, "long" if "long" in (types[left], types[right]) else "int")
        self.assertEqual(row["storage"], kind)
        domain = range(-128, 128)
        self.assertEqual(row["inputs"], 65536 if extra else 256)
        seen = set()
        count = 0
        for x, y in product(range(low, high + 1), domain if extra else (0,)):
            v = {"x": x, "y": y}
            for dst, base, delta, promote, convert in ops:
                raw = v[base] + delta
                self.assertLess(abs(raw), 2**53)
                v[dst] = convert(promote(raw).value).value
            seen.add(CAST[kind](v[left] - v[right]).value)
            count += 1
        self.assertTrue(0 < len(seen) <= 2048)
        self.assertLess(max(map(abs, seen)), 2**53)
        self.assertEqual((count, sorted(seen)), (row["reached"], row["values"]))
