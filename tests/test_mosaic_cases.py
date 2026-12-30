import hashlib
import json
import re
import unittest
from pathlib import Path
from collections import Counter, defaultdict
from evaluation.quality.mosaic_cases import cases

REG = Path(__file__).resolve().parents[1]/"evaluation/quality/results/mosaic_cases/registration.json"


def branches(s):
    if s.startswith("("):
        assert s.endswith(")")
        depth = 0
        for match in re.finditer(r"\(|\)| AND | OR ", s[1:-1]):
            token = match.group()
            if token == "(":
                depth += 1
            elif token == ")":
                depth -= 1
            elif not depth:
                left = branches(s[1:1+match.start()])
                right = branches(s[1+match.end():-1])
                return left+right if token == " OR " else [x+y for x in left for y in right]
    x, op, y = s.split()
    if x.isdigit():
        x, y = y, x
        op = op.translate(str.maketrans("<>", "><"))
    assert x in list("abcd") and 0 <= int(y) <= 100
    return [[(x, op, int(y))]]


def oracle(source):
    keys = re.findall(r"ON paints \(([a-d, ]+)\)", source)
    result = []
    for branch in branches(source.split(" WHERE ")[1].strip()[:-1]):
        sizes = {}
        # Two representatives per unbounded tail preserve zero/one/many.
        for col in "abcd":
            sizes[col] = sum(all({"=": v == n, ">": v > n, "<": v < n,
                                  "<=": v <= n, ">=": v >= n}[op]
                                 for c, op, n in branch if c == col)
                             for v in range(-2, 103))
        if min(sizes.values()) == 0:
            continue
        best = 0
        for key in keys:
            length = 0
            for c in key.split(", "):
                length += sizes[c] < 105
                if sizes[c] != 1:
                    break
            best = max(best, length)
        result.append(best)
    return result


def registration(rows):
    def digest(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",",":"),
                                         ensure_ascii=False).encode()).hexdigest()
    return dict(cases_sha256=digest(rows),
                inputs_sha256=digest([{k:v for k,v in row.items() if k not in ("expected","prefixes")} for row in rows]),
                labels_sha256=digest([{k:r[k] for k in ("id","expected","prefixes")} for r in rows]),
                counts=dict(Counter(r["expected"] for r in rows)), total=len(rows))


class Mosaic(unittest.TestCase):
    def test_labels(self):
        for r in cases():
            with self.subTest(case=r["id"]):
                s = r["source"]
                self.assertEqual(s.encode().index(b" FROM paints ")+6, r["start"])
                self.assertEqual(r["end"], r["start"]+6)
                if r["group"] == "regular":
                    p = oracle(s)
                    self.assertEqual(r["prefixes"], p)
                    self.assertEqual(r["expected"], "empty" if not p else "covered" if all(p) else "uncovered")
                else:
                    self.assertRegex(s, r" SELECT [a-d] FROM |\+| IN | ORDER BY |\nSELECT [a-d] FROM ")
                    self.assertEqual((r["expected"],r["prefixes"]), ("unknown",[]))

    def test_groups(self):
        rows = cases()
        for k in ("id","file","source"):
            self.assertEqual(len({r[k] for r in rows}),112)
        families = defaultdict(list)
        for r in rows:
            families[r["family"]].append(r)
        self.assertEqual(len(families),20)
        self.assertEqual(Counter((r["group"],r["split"]) for r in rows),
                         {("regular","calibration"):72, ("regular","heldout"):24,
                          ("protection","calibration"):8, ("protection","heldout"):8})
        for group in families.values():
            self.assertEqual(len({(r["split"],r["group"]) for r in group}),1)
            regular = group[0]["group"] == "regular"
            self.assertEqual(len(group),6 if regular else 4)
            if regular:
                for label in ("covered","uncovered"):
                    self.assertGreaterEqual(sum(r["expected"] == label for r in group),2)

    def test_frozen(self):
        self.assertEqual(registration(cases()), json.loads(REG.read_text()))
