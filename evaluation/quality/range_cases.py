"""Finite-domain SQL scan fixtures. No database or analyzer required."""

import operator
from itertools import product

_COPIES = 2_000
_COMPARE = {"=": operator.eq, "<": operator.lt, "<=": operator.le,
            ">": operator.gt, ">=": operator.ge}

# Each string is one conjunction. Separate strings denote alternative scans.
_CALIBRATION = (
    ("point", "tile = 2 AND hue = 8"),
    ("threshold", "tile = 7"),
    ("suffix", "hue > 2 AND tile = 3 AND hue <= 6"),
    ("overlap", "tile = 4 AND hue <= 6", "tile = 4 AND hue >= 4"),
    ("empty", "tile = 1 AND hue > 8 AND hue < 9"),
    ("edge", "tile >= 9 AND hue = 0"),
    ("residual", "tile < 2 AND hue = 1"),
    ("bounded", "tile > 3 AND tile <= 5"),
    ("disjoint", "tile = 0", "tile = 9"),
    ("partial", "tile <= 2", "tile >= 2 AND tile < 4"),
    ("one-extra", "tile = 5", "tile = 6 AND hue = 3"),
    ("contained", "tile >= 5", "tile = 7 AND hue < 2"),
)

_HELDOUT = (
    ("deep", "tile < 8 AND hue = 1 AND ink = 3"),
    ("threshold", "ink = 6 AND hue <= 4"),
    ("gap-empty", "ink = 7 AND tile > 9", "ink = 4 AND hue = 5"),
    ("overlap", "ink = 2 AND hue < 3", "ink = 2 AND hue >= 1 AND hue <= 4"),
    ("middle", "ink = 3 AND hue > 4 AND hue < 9 AND tile = 7"),
    ("islands", "ink = 0 AND hue = 9", "ink = 9 AND hue < 4"),
    ("gap", "ink = 1 AND tile = 9"),
    ("residual", "tile = 3 AND hue = 1 AND ink >= 8"),
    ("bounded", "ink = 7 AND hue >= 3 AND hue <= 8 AND tile > 7"),
    ("partial", "ink = 3 AND hue <= 3", "ink = 3 AND hue >= 2 AND hue < 6"),
    ("one-extra", "ink = 1 AND hue >= 5", "ink = 1 AND hue = 4 AND tile = 0"),
    ("contained", "ink < 3", "ink = 2 AND hue = 0 AND tile = 8"),
)


def _measure(columns, keys, branches):
    universe = list(product(range(10), repeat=len(columns)))
    union = set()
    visits = 0
    for branch in branches:
        predicates = []
        equalities = set()
        for atom in branch.split(" AND "):
            name, op, value = atom.split()
            predicates.append((columns.index(name), _COMPARE[op], int(value)))
            if op == "=":
                equalities.add(name)

        matches = [row for row in universe
                   if all(compare(row[i], n) for i, compare, n in predicates)]
        if not matches:
            continue
        # Project matching tuples onto searchable keys, then expand each
        # projection back to its entire bucket, including residual failures.
        prefix = []
        for key in keys:
            index = columns.index(key)
            if not any(i == index for i, _, _ in predicates):
                break
            prefix.append(index)
            if key not in equalities:
                break
        if not prefix:
            raise ValueError("regular branch lacks leading key")

        project = operator.itemgetter(*prefix)
        buckets = {project(row) for row in matches}
        scanned = {row for row in universe if project(row) in buckets}
        union.update(scanned)
        visits += len(scanned)
    return len(union) * _COPIES, visits * _COPIES


def cases() -> list[dict]:
    result = []
    for split, columns, keys, limit, regular in (
        ("calibration", ("tile", "hue"), ("tile", "hue"), 20_000, _CALIBRATION),
        ("heldout", ("tile", "hue", "ink"), ("ink", "hue", "tile"), 100_000, _HELDOUT),
    ):
        first, second = keys[:2]
        protection = (
            ("column", f"{first} = {second}"),
            ("function", f"ABS({first}) < 2"),
            ("missing", f"{second} = 2"),
            ("mixed", f"{first} = 4", f"{second} >= 8"),
        )
        fields = ", ".join(f"{name} INT NOT NULL" for name in columns)
        head = (f"CREATE TABLE art ({fields});\n"
                f"CREATE INDEX brush ON art ({', '.join(keys)});\n"
                "SELECT * FROM ")
        start = len(head.encode("utf-8"))
        for group, specs in (("regular", regular), ("protection", protection)):
            for family, *branches in specs:
                where = " OR ".join(f"({branch})" for branch in branches)
                if len(branches) > 1:
                    where = f"({where})"
                rows = visits = None
                expected = "unknown"
                if group == "regular":
                    rows, visits = _measure(columns, keys, branches)
                    expected = "over-limit" if rows > limit else "within-limit"
                result.append(dict(
                    id=f"range-{split}-{family}", file="Art.sql", language="sql",
                    source=f"{head}art WHERE {where};\n", start=start, end=start + 3,
                    split=split, group=group, family=family, expected=expected,
                    rows=rows, visits=visits, maximumRows=limit,
                ))
    return result
