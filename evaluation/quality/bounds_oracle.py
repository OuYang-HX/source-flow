"""Blind, source-only checks of Java integer information beyond static bounds."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest


BASELINE = "891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b"
OLD = "partition_constraints"
NEW = "inferred_constraints"
LIMIT = (1 << 53) - 1
TYPES = {kind: (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)
         for kind, bits in (("byte", 8), ("short", 16), ("int", 32), ("long", 64))}
TYPES["char"] = (0, 65535)
FROZEN = {"dev": "ea64b16c5f13e261158ebb4d816bdb39bfb1404be7e796c59586ab37c9117fe6",
          "blind": "414eb13ddb1f6aa93d821dff4dcd5e34499094cb4a9edc229f36b4c5ffbac93e"}
FILE = "Panel.java"


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _save(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def _all(kind):
    lo, hi = TYPES[kind]
    return range(lo, hi + 1)


def _wrap(value, kind):
    lo, hi = TYPES[kind]
    return lo + (value - lo) % (hi - lo + 1)


def _divide(x, y):
    magnitude = abs(x) // abs(y)
    return -magnitude if (x < 0) != (y < 0) else magnitude


def _rem(x, y):
    return x - _divide(x, y) * y


def _expect(kind, values):
    """Ranges denote a proved dense image. Other iterables enumerate the full image."""
    low, high = TYPES[kind]
    support = None
    if isinstance(values, range) and values.step == 1:
        lo, hi = values.start, values.stop - 1
    else:
        image = sorted(set(values))
        if not image:
            return dict(type=kind, mode="empty")
        lo, hi = image[0], image[-1]
        if hi - lo + 1 != len(image):
            if len(image) > 4096:
                raise ValueError("sparse enumeration too large")
            support = [str(v) for v in image]
    if not low <= lo <= hi <= high:
        raise ValueError("invalid teaching domain")
    if (low, high) == (lo, hi):
        mode = "full" if support is None else "finite-only"
    elif not ((lo > low and abs(lo) <= LIMIT) or (hi < high and abs(hi) <= LIMIT)):
        mode = "outside-json"
    else:
        mode = "narrow"
    # The test archive uses decimal strings, even for large oracle-only values.
    return dict(type=kind, mode=mode, minimum=str(lo), maximum=str(hi), support=support)


def _case(family, kind, args, body, values, helper=""):
    left, expr, right = body.split("@")
    prefix = "// 色卡\nabstract class Panel {\n  "
    if helper:
        prefix += helper + "\n  "
    prefix += "long draw(" + args + ") {\n    " + left
    source = prefix + expr + right + "\n  }\n}\n"
    start = len(prefix.encode())
    site = dict(file=FILE, language="java", line=prefix.count("\n") + 1,
                byteOffset=dict(start=start, end=start + len(expr.encode())))
    return dict(id=_digest([source, site]), family=family, source=source, site=site,
                expected=_expect(kind, values))


def _dev():
    c = _case
    for kind in TYPES:
        domain = _all(kind)
        yield c("parameter", kind, kind + " depth", "return @depth@;", domain)
        yield c("copy", kind, kind + " height", kind + " level = height; return @level@;", domain)
    for kind in ("byte", "short", "char", "int"):
        yield c("promotion", "int", kind + " step", "return @+step@;", _all(kind))
        yield c("promotion", "long", kind + " radius", "return @(long)radius@;", _all(kind))
    yield c("promotion", "int", "byte x, byte y", "return @x + y@;",
            (x + y for x in _all("byte") for y in _all("byte")))
    yield c("promotion", "int", "char angle", "return @angle - 4@;", (x - 4 for x in _all("char")))
    yield c("promotion", "long", "int index", "return @index + 5L@;", range(-2147483643, 2147483653))
    yield c("promotion", "int", "int index", "return @index + 5@;", _all("int"))
    yield c("open-return", "int", "", "return @spacing()@;", _all("int"), "abstract int spacing();")
    yield c("open-return", "byte", "", "return @shade()@;", _all("byte"), "abstract byte shade();")
    yield c("open-return", "int", "", "int n = Tile.count(); return @n@;", _all("int"))
    yield c("open-return", "int", "", "int n = 12; n = Tile.count(); return @n@;", _all("int"))
    yield c("open-return", "short", "", "short n = measure(); return @n@;", _all("short"),
            "abstract short measure();")
    yield c("open-return", "long", "", "long n = spacing(); return @n@;", _all("int"),
            "abstract int spacing();")
    yield c("open-return", "int", "", "int n = Tile.count(); if (n < 0) return 0; return @n@;",
            range(0, 1 << 31))
    yield c("open-return", "int", "", "int n = Tile.count(); n = 5; return @n@;", [5])
    yield c("source-constants", "int", "", "return @7@;", [7])
    yield c("source-constants", "int", "", "return @(-11 / 3)@;", [-3])
    yield c("source-constants", "byte", "", "byte w = 11; return @w@;", [11])
    yield c("source-constants", "short", "", "short w = (short)65537; return @w@;", [1])
    yield c("source-constants", "char", "", "char tone = 'p'; return @tone@;", [112])
    yield c("source-constants", "int", "", "int n = 2147483647; return @n + 1@;", [-(1 << 31)])
    yield c("source-constants", "long", "", "return @2147483647 + 1L@;", [1 << 31])
    yield c("source-constants", "long", "", "long n = 18L; long k = n - 8; return @k@;", [10])
    for kind in TYPES:
        low, high = TYPES[kind]
        yield c("guard", kind, kind + " x", "if (x > 8) return 0; return @x@;", range(low, 9))
        yield c("guard", kind, kind + " x", "if (x < 4) return 0; return @x@;", range(4, high + 1))
    yield c("guard", "int", "int n", "if (n < -4 || n > 6) return 0; return @n@;", range(-4, 7))
    yield c("guard", "int", "int n", "if (n == 7) return @n@; return 0;", [7])
    yield c("guard", "int", "int n", "if (n >= 1 && n < 10) return @n * n@; return 0;",
            (x * x for x in range(1, 10)))
    yield c("guard", "int", "int n", "if (n < 2) return 0; n = 3; return @n@;", [3])
    yield c("enum-byte", "int", "byte x", "return @x & 15@;", (x & 15 for x in _all("byte")))
    yield c("enum-byte", "int", "byte x", "return @x * x@;", (x * x for x in _all("byte")))
    yield c("enum-byte", "int", "byte x", "return @x - x@;", [0])
    yield c("enum-byte", "int", "byte x", "return @x % 5@;", (_rem(x, 5) for x in _all("byte")))
    yield c("enum-byte", "int", "byte x", "return @x / -3@;", (_divide(x, -3) for x in _all("byte")))
    yield c("enum-byte", "byte", "byte x", "return @(byte)(x + 1)@;",
            (_wrap(x + 1, "byte") for x in _all("byte")))
    yield c("enum-byte", "byte", "byte x", "return @(byte)(x & 15)@;", (x & 15 for x in _all("byte")))
    yield c("enum-byte", "byte", "byte x", "x += 4; return @x@;", (_wrap(x + 4, "byte") for x in _all("byte")))
    yield c("enum-byte", "byte", "byte x", "x /= 4; return @x@;", (_divide(x, 4) for x in _all("byte")))
    yield c("multipath", "int", "boolean wide", "int n = wide ? 2 : 17; return @n@;", [2, 17])
    yield c("multipath", "int", "boolean wide", "int n = 8; if (wide) n = 4; return @n@;", [4, 8])
    yield c("multipath", "int", "boolean wide", "return @wide ? 7 : -3@;", [7, -3])
    yield c("multipath", "byte", "boolean wide", "byte n = (byte)(wide ? -128 : 127); return @n@;",
            [-128, 127])
    yield c("multipath", "int", "boolean wide",
            "int n = wide ? 2147483647 : -2147483648; return @n@;", [-2147483648, 2147483647])
    yield c("multipath", "int", "boolean wide, int x", "int n = wide ? 7 : x; return @n@;", _all("int"))
    yield c("multipath", "int", "boolean wide, int x",
            "int n = 7; if (!wide) n = x; return @n@;", _all("int"))
    yield c("multipath", "int", "boolean wide, byte x",
            "int n = wide ? x : 250; return @n@;", [*_all("byte"), 250])
    yield c("updates", "byte", "", "byte x = 127; ++x; return @x@;", [-128])
    yield c("updates", "short", "", "short x = -32768; return @--x@;", [32767])
    yield c("updates", "int", "", "int x = 7; return @x++@;", [7])
    yield c("updates", "int", "", "int x = 7; return @++x@;", [8])
    yield c("updates", "char", "", "char x = 65535; x++; return @x@;", [0])
    yield c("updates", "int", "int x", "if (x < 2 || x > 9) return 0; x += 3; return @x@;", range(5, 13))
    yield c("json", "long", "", "return @9007199254740991L@;", [LIMIT])
    yield c("json", "long", "", "return @9007199254740992L@;", [LIMIT + 1])
    yield c("json", "long", "", "return @-9007199254740992L@;", [-LIMIT - 1])
    yield c("json", "long", "boolean wide", "long n = wide ? 9L : 9007199254740993L; return @n@;",
            [9, LIMIT + 2])
    yield c("json", "long", "boolean wide", "long n = wide ? -9007199254740993L : 7L; return @n@;",
            [-LIMIT - 2, 7])
    yield c("json", "long", "long x", "if (x > 9007199254740992L) return 0; return @x@;",
            range(-(1 << 63), LIMIT + 2))
    yield c("json", "long", "long x", "if (x < 9007199254740991L) return 0; return @x@;",
            range(LIMIT, 1 << 63))
    yield c("impossible", "int", "int x", "if (x > 3 && x < 1) return @x@; return 0;", [])
    yield c("impossible", "int", "byte x", "if (x > 200) return @7@; return 1;", [])
    yield c("impossible", "int", "int n", "if (n != 0) return 0; int k = 7 / n; return @k@;", [])


def _blind():
    c = _case
    b = _all("byte")
    s = _all("short")
    ch = _all("char")
    yield c("paired-guards", "int", "boolean axis",
            "int a = axis ? 4 : 10; int b = axis ? 6 : 0; return @a + b@;", [4 + 6, 10 + 0])
    yield c("paired-guards", "int", "boolean axis",
            "int r = 3; if (axis) r = 9; if (axis) return @r@; return 1;", [9])
    yield c("paired-guards", "int", "boolean axis",
            "int r = 3; if (axis) r = 9; if (!axis) return @r@; return 1;", [3])
    yield c("paired-guards", "int", "boolean axis, int x",
            "int r = axis ? x : 12; if (axis) return @r@; return 1;", _all("int"))
    yield c("paired-guards", "int", "boolean axis, int x",
            "int r = axis ? x : 12; if (axis) return 1; return @r@;", [12])
    yield c("paired-guards", "int", "boolean axis",
            "if (axis) { if (!axis) return @11@; } return 3;", [])
    yield c("type-choice", "byte", "byte x, boolean first", "return @first ? x : 0@;", b)
    yield c("type-choice", "short", "byte x, boolean first",
            "return @first ? (short)300 : x@;", [300, *b])
    yield c("type-choice", "int", "byte x, boolean first", "return @first ? x : 300@;", [*b, 300])
    yield c("type-choice", "char", "char x, boolean first", "return @first ? 65 : x@;", ch)
    yield c("type-choice", "int", "char x, boolean first", "return @first ? -1 : x@;",
            range(-1, 65536))
    yield c("type-choice", "long", "short x, boolean first",
            "return @first ? 10L : x@;", s)
    yield c("target-wrap", "short", "int n", "short k = (short)n; return @k@;", s)
    yield c("target-wrap", "int", "long n", "int k = (int)n; return @k@;", _all("int"))
    yield c("target-wrap", "int", "char n", "int k = (byte)n; return @k@;", b)
    yield c("target-wrap", "char", "byte n", "char k = (char)n; return @k@;", (_wrap(x, "char") for x in b))
    yield c("target-wrap", "int", "byte n", "int k = (char)n; return @k@;", (_wrap(x, "char") for x in b))
    yield c("target-wrap", "byte", "byte n", "n *= 2; return @n@;", (_wrap(2 * x, "byte") for x in b))
    yield c("target-wrap", "int", "short n", "return @(int)(short)(n + 13)@;",
            (_wrap(x + 13, "short") for x in s))
    yield c("target-wrap", "int", "int n", "if (n <= 2147483644) return 0; return @n + 1@;",
            (_wrap(x + 1, "int") for x in range(2147483645, 2147483648)))
    yield c("target-wrap", "long", "long n",
            "if (n <= 9223372036854775805L) return 0; return @n + 2L@;",
            (_wrap(x + 2, "long") for x in range((1 << 63) - 2, 1 << 63)))
    yield c("steps", "int", "byte n", "return @n >>> 29@;", ((x % (1 << 32)) >> 29 for x in b))
    yield c("steps", "int", "short n", "return @n >> 36@;", (x // 16 for x in s))
    yield c("steps", "int", "int n", "return @n >>> 32@;", _all("int"))
    yield c("steps", "int", "int n", "return @n >>> 16@;", ch)
    yield c("steps", "long", "long n", "return @n >>> 60@;", range(16))
    yield c("steps", "int", "byte n", "return @1 << n@;", (_wrap(1 << (x % 32), "int") for x in b))
    yield c("steps", "long", "byte n", "return @1L << n@;", (_wrap(1 << (x % 64), "long") for x in b))
    yield c("steps", "byte", "byte n", "n <<= 32; return @n@;", b)
    yield c("steps", "char", "char n", "n >>= 6; return @n@;", (x >> 6 for x in ch))
    yield c("cancel", "int", "int n", "return @n ^ n@;", [0])
    yield c("cancel", "int", "int n", "return @n | ~n@;", [-1])
    yield c("cancel", "int", "int n", "return @~n@;", _all("int"))
    yield c("cancel", "int", "short n", "return @~n@;", (~x for x in s))
    yield c("cancel", "int", "byte n", "return @n / n@;", (_divide(x, x) for x in b if x))
    yield c("cancel", "int", "int n", "return @n % 1@;", [0])
    yield c("cancel", "int", "int n", "return @(n + 1) - 1@;", _all("int"))
    yield c("change-scope", "int", "boolean p",
            "if (p) { int x = 5; return x; } int x = 14; return @x@;", [14])
    yield c("change-scope", "int", "boolean p, int z",
            "if (p) { int x = 3; return x; } int x = z; return @x@;", _all("int"))
    yield c("change-scope", "int", "int n",
            "if (n < 0) return 0; int k = n; n = -1; return @k@;", range(0, 1 << 31))
    yield c("change-scope", "int", "int n, int k",
            "if (n < 0) return 0; n = k; return @n@;", _all("int"))
    yield c("change-scope", "int", "int n",
            "if (n > 10) return 0; n = Tile.span(); return @n@;", _all("int"))
    yield c("change-scope", "int", "int n, int k",
            "if (n < 3 || n > 7) return 0; k = n; return @k@;", range(3, 8))
    yield c("normal-output", "int", "int n",
            "if (n > 5 || n < -5) return 0; int r = 33 / n; return @r@;",
            (_divide(33, x) for x in range(-5, 6) if x))
    yield c("normal-output", "int", "byte n",
            "if (n == 0) return 1; return @54 % n@;", (_rem(54, x) for x in b if x))
    yield c("normal-output", "int", "byte n",
            "if (n < 5 || n > 5) return 2; int s = 30 / (n - 5); return @s@;", [])
    yield c("normal-output", "int", "int n",
            "if (n < 4 || n > 4) return 2; return @30 / (n - 4)@;", [])
    yield c("normal-output", "int", "int n",
            "if (n != -2147483648) return 0; return @n / -1@;", [-2147483648])
    yield c("finite-call", "int", "boolean p",
            "int k = meter(p); return @k@;", [-12, 19],
            "private static int meter(boolean p) { if (p) return -12; return 19; }")
    yield c("finite-call", "int", "byte x",
            "return @blend(x)@;", (x * 2 + 3 for x in b),
            "private static int blend(int x) { return x * 2 + 3; }")
    yield c("finite-call", "short", "",
            "short k = layer(2); return @k@;", s, "abstract short layer(int pos);")
    yield c("finite-call", "int", "int x",
            "int k = measure(x); return @k@;", _all("int"),
            "private static int measure(int x) { return x; }")
    yield c("finite-call", "int", "boolean p",
            "int n = p ? 1 : span(); return @n@;", _all("int"), "abstract int span();")
    yield c("finite-call", "int", "", "int n = layer(1); return @n@;", s, "abstract short layer(int pos);")
    yield c("finite-call", "int", "", "return @lane(4)@;", [21],
            "private static int lane(int p) { return 21; } private static int lane(long p) { return -7; }")
    yield c("chain-of-tests", "int", "int n",
            "if (n < 0) return 0; if (n > 7) return 7; return @n@;", range(8))
    yield c("chain-of-tests", "short", "short n",
            "if (n == 7) return 1; if (n == 7) return @n@; return 3;", [])
    yield c("chain-of-tests", "int", "int n",
            "if (n > 0) return 0; if (n < -9) return 1; return @-n@;", range(10))
    yield c("chain-of-tests", "int", "int n",
            "if (n != 2 && n != 8 && n != 13) return 0; return @n@;", [2, 8, 13])
    yield c("chain-of-tests", "int", "byte n",
            "if (n < -9 || n > 5) return 1; if (n == 0) return 1; return @n * 8@;",
            (8 * x for x in range(-9, 6) if x))
    yield c("chain-of-tests", "long", "long n",
            "if (n < -9007199254740992L) return 1; if (n > 4) return 1; return @n@;", range(-LIMIT - 1, 5))
    yield c("chain-of-tests", "long", "long n",
            "if (n <= 9007199254740990L) return 1; if (n > 9007199254740992L) return 2; return @n@;",
            [LIMIT, LIMIT + 1])


def inventory(cohort):
    rows = list({"dev": _dev, "blind": _blind}[cohort]())
    if _digest(rows) != FROZEN[cohort] or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("frozen Java questions changed")
    return dict(cohort=cohort, digest=FROZEN[cohort], rows=rows)


def _safe(value):
    return type(value) is int and abs(value) <= LIMIT


def _grade(expected, fact, legacy=False):
    """Intervals are judged against the expression type, before the return conversion."""
    mode = expected["mode"]
    lo, hi = TYPES[expected["type"]]
    complete = fact.get("complete")
    reasons = fact.get("reasons")
    if type(complete) is not bool or not isinstance(reasons, list) or bool(reasons) == complete:
        return "malformed"
    if not complete:
        if "interval" in fact or "values" in fact:
            return "retained-claim"
        if not all(isinstance(s, str) and s for s in reasons):
            return "malformed"
        return {"full": "withheld", "empty": "unreachable-withheld", "narrow": "missed",
                "finite-only": "no-enumeration", "outside-json": "json-withheld"}[mode]
    if "interval" not in fact and "values" not in fact:
        return "legacy-no-data" if legacy else "no-information"
    if "interval" in fact:
        interval = fact["interval"]
        if not isinstance(interval, dict) or not {"lower", "upper"} <= interval.keys():
            return "malformed"
        lower, upper = interval["lower"], interval["upper"]
        if any(v is not None and not _safe(v) for v in (lower, upper)):
            return "unsafe-endpoint"
        if lower is not None and upper is not None and lower > upper:
            return "reversed"
    else:
        lower = upper = None
    lower = lo if lower is None else max(lower, lo)
    upper = hi if upper is None else min(upper, hi)
    values = None
    if "values" in fact:
        values = fact["values"]
        if (not isinstance(values, list) or not values or not all(_safe(v) for v in values)
                or len(set(values)) != len(values)):
            return "invalid-set"
        values = set(values)
    if mode == "empty":
        return "unreachable-claim"
    minimum, maximum = int(expected["minimum"]), int(expected["maximum"])
    if lower > minimum or upper < maximum:
        return "too-narrow"
    exact_set = False
    if values is not None:
        if expected["support"] is None:
            size = maximum - minimum + 1
            if sum(minimum <= v <= maximum for v in values) != size:
                return "missing-value"
            exact_set = len(values) == size
        else:
            support = set(map(int, expected["support"]))
            if not support <= values:
                return "missing-value"
            exact_set = values == support
        if min(values) < lower or max(values) > upper:
            return "inconsistent-set"
    if (lo, hi) == (lower, upper) and (values is None or len(values) == hi - lo + 1):
        return "legacy-type" if legacy else "no-information"
    if mode == "outside-json":
        return "json-estimate"
    if exact_set:
        return "exact-set"
    if values is not None:
        return "wider-set"
    if (lower, upper) == (minimum, maximum):
        return "tight"
    if (lower == minimum or not _safe(minimum)) and (upper == maximum or not _safe(maximum)):
        return "wire-tight"
    return "wider"


USEFUL = {"tight", "wire-tight", "wider", "exact-set", "wider-set", "json-estimate"}
WITHHELD = {"withheld", "unreachable-withheld"}


def _query(source, site, fact):
    from jstring import Inspector
    start = perf_counter_ns()
    view = Inspector({FILE: source})
    result = view.at(FILE, **site["byteOffset"], facts=fact)
    cold = perf_counter_ns() - start
    start = perf_counter_ns()
    repeated = view.at(FILE, **site["byteOffset"], facts=fact)
    warm = perf_counter_ns() - start
    row = dict(response=result)
    if _digest(repeated) != _digest(result):
        row.update(unstable=True, repeated=repeated)
    return row, cold, warm


def measure(data, fact, engine_sha256, reverse=False):
    import jstring
    directory = Path(jstring.__file__).parent
    if fact == OLD and engine_sha256 != BASELINE:
        raise ValueError("expect released partition baseline")
    if engine_digest(directory) != engine_sha256:
        raise ValueError("wrong engine")
    queries = sorted((r["id"], r["source"], r["site"]) for r in data["rows"])
    answers, cold, warm = {}, 0, 0
    for key, source, site in (reversed(queries) if reverse else queries):
        try:
            row, first, again = _query(source, site, fact)
            cold += first
            warm += again
        except Exception as exc:
            row = dict(error=type(exc).__name__)
        answers[key] = row
    if engine_digest(directory) != engine_sha256:
        raise ValueError("engine changed")
    return dict(engine=engine_sha256, fact=fact, cohort=data["cohort"], inventory=data["digest"],
                reverse=reverse, answers=answers, digest=_digest(answers), coldNs=cold, repeatNs=warm)


def _coverage(expected, fact):
    low, high = TYPES[expected["type"]]
    interval = fact.get("interval", {})
    lower, upper = interval.get("lower"), interval.get("upper")
    if "values" in fact:
        return min(fact["values"]), max(fact["values"])
    return low if lower is None else max(lower, low), high if upper is None else min(upper, high)


def _assess(row, answer, name):
    if answer is None:
        return "missing", {}
    if answer.get("unstable"):
        return "unstable", {}
    if "error" in answer:
        return "error", {}
    response = answer.get("response", {})
    if any(response.get(k) != v for k, v in row["site"].items()):
        return "wrong-site", {}
    result = response.get("facts", {}).get(name)
    if not isinstance(result, dict):
        return "missing", {}
    if "byteOffset" in result and result["byteOffset"] != row["site"]["byteOffset"]:
        return "wrong-site", {}
    return _grade(row["expected"], result, legacy=name == OLD), result


def _same(data, run):
    if (run["cohort"] != data["cohort"] or run["inventory"] != data["digest"]
            or _digest(run["answers"]) != run["digest"]):
        raise ValueError("wrong run or altered response")


def score(data, run, baseline=None):
    _same(data, run)
    if baseline is not None:
        _same(data, baseline)
        if baseline["engine"] != BASELINE or baseline["fact"] != OLD:
            raise ValueError("unexpected comparison run")
    grades, modes, families, changes = Counter(), {}, {}, Counter()
    rows = []
    for row in data["rows"]:
        key, family, expected = row["id"], row["family"], row["expected"]
        grade, answer = _assess(row, run["answers"].get(key), run["fact"])
        item = dict(id=key, family=family, mode=expected["mode"], grade=grade)
        if baseline is not None:
            old, before = _assess(row, baseline["answers"].get(key), OLD)
            if old in USEFUL and grade not in USEFUL:
                delta = "lost-bound"
            elif old in USEFUL:
                old_lo, old_hi = _coverage(expected, before)
                new_lo, new_hi = _coverage(expected, answer)
                if new_lo < old_lo or new_hi > old_hi:
                    delta = "weakened"
                elif new_lo > old_lo or new_hi < old_hi:
                    delta = "strengthened"
                else:
                    delta = "retained"
            elif grade in USEFUL:
                delta = "new-bound"
            elif old in WITHHELD and grade not in WITHHELD:
                delta = "lost-protection"
            elif grade in WITHHELD and old not in WITHHELD:
                delta = "new-protection"
            else:
                delta = "other"
            item.update(previous=old, delta=delta)
            changes[delta] += 1
        rows.append(item)
        grades[grade] += 1
        modes.setdefault(expected["mode"], Counter())[grade] += 1
        families.setdefault(family, Counter())[grade] += 1
    extras = sorted(set(run["answers"]) - {r["id"] for r in data["rows"]})
    return dict(cohort=data["cohort"], inventory=data["digest"], engine=run["engine"], fact=run["fact"],
                responses=run["digest"], baseline=None if baseline is None else baseline["digest"],
                count=len(rows), useful=sum(grades[g] for g in USEFUL), grades=grades, modes=modes,
                families=families, changes=changes, extras=extras, rows=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    predict = commands.add_parser("measure")
    grade = commands.add_parser("score")
    for p in (freeze, predict, grade):
        p.add_argument("--cohort", choices=tuple(FROZEN), required=True)
        p.add_argument("--out", type=Path, required=True)
    predict.add_argument("--fact", choices=(OLD, NEW), required=True)
    predict.add_argument("--engine-sha256", required=True)
    predict.add_argument("--reverse", action="store_true")
    grade.add_argument("--run", type=Path, required=True)
    grade.add_argument("--baseline", type=Path)
    args = cli.parse_args()
    data = inventory(args.cohort)
    if args.command == "freeze":
        obj = data
    elif args.command == "measure":
        obj = measure(data, args.fact, args.engine_sha256, args.reverse)
    else:
        prior = json.loads(args.baseline.read_bytes()) if args.baseline else None
        obj = score(data, json.loads(args.run.read_bytes()), prior)
    _save(args.out, obj)
    print(json.dumps({k: v for k, v in obj.items() if k not in {"rows", "answers", "families"}}, sort_keys=True))


if __name__ == "__main__":
    main()
