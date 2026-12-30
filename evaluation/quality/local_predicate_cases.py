"""Fixed local expression inventory. No engine or real program is loaded."""
from __future__ import annotations

from hashlib import sha256
import json

DOMAINS = {"byte": (-128, 127), "short": (-32768, 32767), "char": (0, 65535),
           "int": (-(1 << 31), (1 << 31)-1), "long": (-(1 << 63), (1 << 63)-1)}
SAFE = (1 << 53)-1
BANDS = {"byte": (9, 14), "short": (17, 24), "char": (27, 31), "int": (35, 41), "long": (43, 51)}


def require(ok, note):
    if not ok:
        raise ValueError(note)


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def compact(runs):
    """Canonical disjoint closed intervals, with no domain-size expansion."""
    result = []
    for lo, hi in sorted(runs):
        require(type(lo) is type(hi) is int and lo <= hi, "invalid range")
        if result and lo <= result[-1][1] + 1:
            result[-1][1] = max(result[-1][1], hi)
        else:
            result.append([lo, hi])
    return result


def points(*values):
    return compact((v, v) for v in values)


def _ordered(t, a, b):
    """Closed forms for the support of the selected local read."""
    lo, hi = DOMAINS[t]
    full, band = [[lo, hi]], [[a, b]]
    c, d = a-3, b+4
    one, twins = points(a), points(c, d)
    cases = [
        ("below", "if (row < $A) return @row@;", [[lo, a-1]]),
        ("reversed", "if ($B < row) return @row@;", [[b+1, hi]]),
        ("equal", "if ($A == row) return @row@;", one),
        ("early-equality", "if (row != $A) return 3; return @row@;", one),
        ("two-guards", "if (row >= $A) { if ($B >= row) return @row@; }", band),
        ("strict-pair", "if ($A < row && row < $B) return @row@;", [[a+1, b-1]]),
        ("early-range", "if (row < $A || row > $B) return 3; return @row@;", band),
        ("split-range", "if (row > $B) return 4; if (row < $A) return 9; return @row@;", band),
        ("negated-range", "if (!(row < $A || $B < row)) return @row@;", band),
        ("rhs-and", "if (row >= $A && @row@ <= $B) return 6;", [[a, hi]]),
        ("rhs-or", "if (row > $B || @row@ == $A) return 4;", [[lo, b]]),
        ("rhs-nested", "if (row <= $B && (row < $A || @row@ == $B)) return 7;", band),
        ("left-first", "if (@row@ == $B && row > $A) return 9;", full),
        ("two-points", "if (row == $C || row == $D) return @row@;", twins),
        ("disconnected", "if (row == $C || (row >= $A && row <= $B)) return @row@;", [[c,c],[a,b]]),
        ("gap", "if (row < $A || $B < row) return @row@;", [[lo,a-1],[b+1,hi]]),
        ("sliced-gap", "if (row < $A) return 4; if (row == $B) return 7; return @row@;", [[a,b-1],[b+1,hi]]),
        ("through-parameter", "if (seed >= $A && seed <= $B) return @row@;", band),
        ("forward-copy", "$T copy = row; if (row >= $A && row <= $B) return @copy@;", band),
        ("backward-copy", "$T copy = row; if (copy >= $A && copy <= $B) return @row@;", band),
        ("copy-chain", "$T saved = row; $T next = saved; if (next < $A) return 0; return @row@;", [[a,hi]]),
        ("retained-copy", "$T copy = row; if (row != $A) return 7; row = $D; return @copy@;", one),
        ("overwritten", "$T copy = row; if (copy != $A) return 6; row = $D; return @row@;", points(d)),
        ("alias-rebind", "$T copy = row; copy = $A; if (copy == $A) return @row@;", full),
        ("new-input", "if (row == $A) { row = spare; return @row@; }", full),
        ("prior-write", "row = spare; if (seed == $A) return @row@;", full),
        ("parameter-reset", "seed = $B; if (seed == $B) return @row@;", full),
        ("clamp", "if (row < $A) row = $A; if (row > $B) row = $B; return @row@;", band),
        ("conditional-cap", "if (row > $B) row = $C; return @row@;", [[lo,b]]),
        ("overwrite-join", "if (row <= $A) row = $C; else row = $D; return @row@;", twins),
        ("correlated-join", "if (fold) row = $C; else row = $D; if (fold) return @row@;", points(c)),
        ("complementary", "if (fold) row = $C; if (!fold) row = $D; return @row@;", twins),
        ("early-join", "if (fold) { if (row != $C) return 4; } else { if (row != $D) return 6; } return @row@;", twins),
        ("partial-join", "if (fold) { if (row < $A) return 3; } return @row@;", full),
        ("unrelated", "if (spare < $A && fold) return @row@;", full),
        ("restored", "$T copy = row; if (row < $A) row = $B; row = copy; return @row@;", full),
        ("contradiction", "if (row < $A && row >= $A) return @row@;", []),
        ("flag-contradiction", "if (fold) return 6; if (fold) return @row@;", []),
        ("lost-path", "row = $D; if (row == $C) return @row@;", []),
        ("tautology", "if (row < $A || row >= $A) return @row@;", full),
        ("paired-names", "if (fold) { $T hue = $D; return hue; } else { $T hue = $C; return @hue@; }", points(c)),
        ("chosen-view", "$T shade = fold ? row : spare; if (!fold && row == $A) return @shade@;", full),
    ]
    for key, code, expected in cases:
        yield key, code, expected, t
    # Same source and method, three different selected reads.
    text = "if (row < $A) return {0}; if (row > $B) return {1}; return {2};"
    for i, bounds in enumerate(([[lo,a-1]], [[b+1,hi]], band)):
        body = text.format(*("@row@" if i == j else "row" for j in range(3)))
        yield "same-unit-" + str(i), body, bounds, t


def _finite(t):
    """The prelude exhaustively bounds the input, including both Boolean arms."""
    lo, hi = (0, 18) if t == "char" else (-9, 9)
    pre = "if (row < " + str(lo) + " || row > " + str(hi) + ") return 5;\n"
    promoted = "long" if t == "long" else "int"
    cube = list(range(lo, hi+1))
    ops = [
        ("scale", "return @row * 3@;", points(*(3*x for x in cube))),
        ("square", "return @row * row@;", points(*(x*x for x in cube))),
        ("paired-difference", "$T copy = row; return @copy - row@;", points(0)),
        ("paired-sum", "$T copy = row; return @copy + row@;", points(*(2*x for x in cube))),
        ("reverse", "return @7 - row@;", [[7-hi,7-lo]]),
        ("symmetric", "if (row < 0) return 7; return @-row@;", [[-hi,0]]),
        ("division", "return @row / 4@;", [[0,4]] if t == "char" else [[-2,2]]),
        ("remainder", "return @row % 5@;", [[0,4]] if t == "char" else [[-4,4]]),
        ("zero-denominator-removed", "return @row / row@;", points(1)),
        ("normal-only", "return @12 / row@;", points(0,1,2,3,4,6,12) if t == "char"
         else points(-12,-6,-4,-3,-2,-1,1,2,3,4,6,12)),
        ("mask", "return @row & 5@;", points(0,1,4,5)),
        ("flip", "return @~row@;", [[-hi-1,-lo-1]]),
        ("narrow-storage", "byte nib = (byte) (row + 125); return @nib@;",
         [[-128,hi-131],[lo+125,127]], "byte"),
        ("new-value", "$T copy = row; row = 4; return @copy + row@;", [[lo+4,hi+4]]),
        ("discrete-join", "if (fold) row = 1; else row = 3; return @row * 5@;", points(5,15)),
        ("guarded-transform", "if (row + 2 > 7) return @row - 2@;", [[4,hi-2]]),
        ("exception-dominates", "int s = (int) (5 / row); if (row == 0) return @row@;", [], t),
    ]
    for key, code, expected, *result_type in ops:
        yield key, pre + code, expected, result_type[0] if result_type else promoted


def _edges(t):
    """Signed arithmetic is reduced at the promoted width, never at Python's width."""
    lo, hi = DOMAINS[t]
    sx = "L" if t == "long" else ""
    low, high = str(lo)+sx, str(hi)+sx
    a, b = str(lo+2)+sx, str(hi-2)+sx
    return [
        ("top", f"if (row == {high}) return @row@;", points(hi), t),
        ("bottom", f"if (row == {low}) return @row@;", points(lo), t),
        ("edge-up", f"if (row >= {b}) return @row + 1@;", points(hi-1,hi,lo), t),
        ("edge-down", f"if (row <= {a}) return @row - 1@;", points(hi,lo,lo+1), t),
        ("negate", f"if (row <= {a}) return @-row@;", points(lo,hi,hi-1), t),
        ("quotient", f"if (row <= {a}) return @row / -1@;", points(lo,hi,hi-1), t),
        ("double", f"if (row >= {b}) return @row * 2@;", points(-6,-4,-2), t),
        ("increment-test", "if (row + 1 < row) return @row@;", points(hi), t),
        ("decrement-test", "if (row - 1 > row) return @row@;", points(lo), t),
        ("wrapped-compare", "if (row + 1 > row) return @row@;", [[lo,hi-1]], t),
        ("never-less", f"if (row < {low}) return @row@;", [], t),
        ("closed-limit", f"if (row <= {high}) return @row@;", [[lo,hi]], t),
        ("last-positive", f"if (row > {b}) return @row@;", [[hi-1,hi]], t),
        ("first-negative", f"if (row < {a}) return @row@;", [[lo,lo+1]], t),
    ] + ([
        ("promoted-before", f"if (row >= {b}) return @row + 1L@;", [[hi-1,hi+1]], "long"),
        ("promoted-after", f"if (row >= {b}) return @(long) (row + 1)@;", points(hi-1,hi,lo), "long"),
    ] if t == "int" else [
        ("wire-below", f"if (row >= {SAFE-2}L && row <= {SAFE}L) return @row@;", [[SAFE-2,SAFE]], "long"),
        ("wire-above", f"if (row >= {SAFE}L && row <= {SAFE+2}L) return @row@;", [[SAFE,SAFE+2]], "long"),
    ])


_TOTAL = {"early-equality", "early-range", "split-range", "sliced-gap", "copy-chain", "retained-copy",
          "overwritten", "clamp", "conditional-cap", "overwrite-join", "complementary", "early-join",
          "partial-join", "restored", "paired-names", "same-unit-0", "same-unit-1", "same-unit-2"}


def _render(t, track, family, template):
    a, b = BANDS[t]
    body = template
    for key, value in {"T":t, "A":a, "B":b, "C":a-3, "D":b+4}.items():
        body = body.replace("$"+key, str(value))
    require(body.count("@") == 2 and "$" not in body, "bad markers")
    total = (track == "bounded" and family in {
        "scale", "square", "paired-difference", "paired-sum", "reverse", "symmetric",
        "division", "remainder", "zero-denominator-removed", "normal-only", "mask",
        "flip", "narrow-storage", "new-value", "discrete-join"}) or (track == "ordered" and family in _TOTAL)
    if not total:
        body += "\nreturn 6;"
    text = ("// 色阶与留白\nclass Sheet {\n"
            f"    static long paint({t} seed, {t} spare, boolean fold) {{\n"
            f"        {t} row = seed;\n"
            "        " + body.replace("\n", "\n        ") + "\n    }\n}\n")
    before, target, after = text.split("@")
    start = len(before.encode())
    return dict(file="Sheet.java", source=before+target+after,
                site=dict(line=before.count("\n")+1, byteOffset=dict(start=start,end=start+len(target.encode()))))


def _label(t, track, family, exact, declared):
    exact = compact(exact)
    low, high = DOMAINS[declared]
    require(all(low <= a <= b <= high for a,b in exact), "answer outside expression type")
    size = sum(b-a+1 for a,b in exact)
    if not exact:
        mode = "empty"
    elif exact == [[low,high]]:
        mode = "full"
    elif exact[0][0] == low and exact[-1][1] == high:
        mode = "full-hull"
    else:
        mode = "narrow"
    transport = bool(exact) and ((exact[0][0] != low and abs(exact[0][0]) > SAFE)
                                 or (exact[-1][1] != high and abs(exact[-1][1]) > SAFE))
    return dict(inputType=t, track=track, family=family, storage=declared, runs=exact,
                size=str(size), mode=mode, transport=transport)


def freeze():
    q, y = [], []
    for kind in DOMAINS:
        plans = [("ordered", _ordered(kind, *BANDS[kind])), ("bounded", _finite(kind))]
        if kind in {"int", "long"}:
            plans.append(("extrema", _edges(kind)))
        for track, formulas in plans:
            for family, body, answer, typ in formulas:
                item = _render(kind, track, family, body)
                uid = digest(item)
                q.append(dict(id=uid, **item))
                y.append(dict(id=uid, **_label(kind, track, family, answer, typ)))
    require(len({item["id"] for item in q}) == len(q), "duplicate location")
    return q, y

