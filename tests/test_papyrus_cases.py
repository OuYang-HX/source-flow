import ctypes
import hashlib
import itertools
import json
import re
import unittest
from collections import Counter
from pathlib import Path

from evaluation.quality import papyrus_cases as cases


T = dict(byte=ctypes.c_int8, short=ctypes.c_int16, char=ctypes.c_uint16,
         int=ctypes.c_int32, long=ctypes.c_int64)


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = cases.frozen()

    def test_partition(self):
        self.assertEqual(len(self.rows), 96)
        for key in ("source", "id"):
            self.assertEqual(len({r[key] for r in self.rows}), 96)
        for r in self.rows:
            self.assertEqual(set(r), set("id group split family source target values inputs storage".split()))
            self.assertRegex(r["id"], r"^[a-z0-9_]+$")
        for split, n in (("calibration", 8), ("holdout", 4)):
            subset = [r for r in self.rows if r["split"] == split]
            regular = [r for r in subset if r["group"] == "regular"]
            guard = [r for r in subset if r["group"] == "protection"]
            self.assertEqual(Counter(r["family"] for r in regular),
                             dict.fromkeys("chain fork promotion boundary narrow copy".split(), n))
            self.assertEqual(len(guard), 12)
            self.assertEqual({r["family"] for r in guard}, set("roots mixed rewrite deep square".split()))
            self.assertTrue(any(len(r["values"]) > 1 for r in guard))
            self.assertTrue(all(1 <= len(r["values"]) <= 8 for r in regular))
            self.assertTrue(any(max(map(abs, r["values"])) > 2**31 for r in regular))
            self.assertTrue(any(r["values"] == [0] for r in regular))
            for kind in ("byte", "short", "char"):
                self.assertTrue(any(f"({kind})(" in r["source"] for r in regular))

    def test_registration(self):
        path = Path(cases.__file__).parent / "results/papyrus_cases/registration.json"
        reg = cases.registration()
        self.assertEqual(path.read_text(), json.dumps(reg, sort_keys=True, indent=2,
                                                     ensure_ascii=False) + "\n")
        self.assertEqual(reg["count"], len(self.rows))
        for key, fields in (("input_sha256", set(self.rows[0]) - {"values"}),
                            ("labels_sha256", {"id", "values"})):
            payload = [{k: r[k] for k in fields} for r in self.rows]
            raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(), reg[key])

    def test_text_and_exhaustive_values(self):
        for row in self.rows:
            with self.subTest(case=row["id"]):
                self.check_row(row)

    def check_row(self, row):
        source = row["source"]
        lines = source.splitlines()
        self.assertEqual(lines[0], "class Paper {")
        pair = ", byte y" in lines[1]
        self.assertEqual(lines[1], "    static long draw(byte x" + (", byte y" if pair else "") + ") {")
        self.assertEqual(lines[-2:], ["    }", "}"])
        types = {"x": "byte"}
        if pair:
            types["y"] = "byte"
        depth = dict.fromkeys(types, 0)
        instructions = []
        regular = row["group"] == "regular"
        if regular:
            self.assertFalse(pair)
        for line in lines[2:-3]:
            decl, rhs = line.strip().removesuffix(";").split(" = ")
            self.assertTrue(line.endswith(";"))
            if " " in decl:
                kind, name = decl.split()
                self.assertNotIn(name, types)
            else:
                self.assertFalse(regular)
                name = decl
                kind = types[name]
            cast = re.fullmatch(r"\((byte|short|char)\)\((.+)\)", rhs)
            if cast:
                self.assertEqual(kind, cast[1])
                rhs = cast[2]
            parts = rhs.split()
            a = parts[0]
            op = literal = b = None
            width = types[a]
            if len(parts) > 1:
                a, op, b = parts
                self.assertIn(op, "+-" if regular else "+-*")
                if b in types:
                    self.assertFalse(regular)
                    t = types[b]
                else:
                    self.assertRegex(b, r"^-?\d+L?$")
                    t = "long" if b.endswith("L") else "int"
                    literal = int(b.rstrip("L"))
                    self.assertEqual(T[t](literal).value, literal)
                width = "long" if "long" in (width, t) else "int"
            if not cast:
                self.assertTrue(kind == width or kind == "long" or
                                (kind == "int" and width != "long"))
            types[name] = kind
            depth[name] = depth[a] + 1
            instructions.append((name, a, op, b, literal, T[width], T[kind]))
        if regular:
            self.assertLessEqual(max(depth.values()), 8)
        if row["family"] == "deep":
            self.assertGreater(max(depth.values()), 8)
        match = re.fullmatch(r"        return ((\w+) - (\w+));", lines[-3])
        expr, left, right = match.groups()
        self.assertNotEqual(left, right)
        start = source.encode().index(b"return ") + 7
        self.assertEqual(row["target"], [start, start + len(expr.encode())])
        self.assertEqual(row["storage"], "long" if "long" in (types[left], types[right]) else "int")
        result = T["long" if "long" in (types[left], types[right]) else "int"]
        domain = range(-128, 128)
        seen = set()
        count = 0
        for x, y in itertools.product(domain, domain if pair else (0,)):
            env = {"x": x, "y": y}
            for name, a, op, b, literal, width, dest in instructions:
                v = env[a]
                if op:
                    w = env[b] if literal is None else literal
                    v = width(v + w if op == "+" else v - w if op == "-" else v * w).value
                env[name] = dest(v).value
            seen.add(result(env[left] - env[right]).value)
            count += 1
        self.assertEqual(row["inputs"], count)
        self.assertEqual(row["values"], sorted(seen))
