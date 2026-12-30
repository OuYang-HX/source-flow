"""Source-only Java integer probes. Labels and predictions are separate files."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from math import prod
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest


BASELINE = "de993b1ec5f046837862b3aa646e25d1dedf6e8df427a013103db44d2aaeb55a"
LOCKS = {
    "dev": ("568f4b6ce16857a434f25e407c7bf427a702108531fabe8d4c98a51e59bc7bd3",
            "e00d9f2118812e46798edcf66aa168a1f96fa50b47a897e93f1ce255d4ac0e13"),
    "sealed": ("e3aa1331a13771a8985db274746ae93f3da78e80817728ded88ec6028793bb53",
               "8901879a7fb2e3f8a8d7a898c0f614bf80599b3f0dd645d3380f6b3d62b3f17a"),
}
FACT = "inferred_constraints"
FILE = "sketch/Sheet.java"
SAFE = (1 << 53) - 1
TYPES = {"byte": (-128, 127), "short": (-32768, 32767), "char": (0, 65535),
         "int": (-(1 << 31), (1 << 31) - 1), "long": (-(1 << 63), (1 << 63) - 1)}
BYTE, FLAGS = range(-128, 128), (False, True)


def _sha(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2)
        stream.write("\n")


def _merge(spans):
    result = []
    for a, b in sorted(spans):
        if type(a) is not int or type(b) is not int or a > b:
            raise ValueError("bad integer run")
        if result and a <= result[-1][1] + 1:
            result[-1] = result[-1][0], max(result[-1][1], b)
        else:
            result.append((a, b))
    return result


def _count(spans):
    return sum(b - a + 1 for a, b in spans)


def _overlap(left, right):
    """Cardinality of intersection, linear in the number of disjoint runs."""
    i = j = shared = 0
    while i < len(left) and j < len(right):
        a, b = left[i]
        c, d = right[j]
        shared += max(0, min(b, d) - max(a, c) + 1)
        if b < d:
            i += 1
        else:
            j += 1
    return shared


def _closed(*runs):
    return _merge((x, x) if type(x) is int else x for x in runs), 0, None


def _enum(fn, *axes):
    """Use independent integer/Boolean mathematics, never interpret the source."""
    steps = prod(len(a) for a in axes)
    if not 0 < steps <= 65536:
        raise ValueError("enumeration exceeds per-example cap")
    results, normal = set(), 0
    for values in product(*axes):
        value = fn(*values)
        if value is not None:
            if type(value) is not int:
                raise ValueError("expected an integer or no normal result")
            results.add(value)
            normal += 1
    return _merge((x, x) for x in results), steps, normal


def _narrow(value, kind):
    lo, hi = TYPES[kind]
    return (value - lo) % (hi - lo + 1) + lo


def _quot(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _rem(a, b):
    return a - _quot(a, b) * b


def _shape(kind, image):
    runs, steps, normal = image
    lo, hi = TYPES[kind]
    if any(not lo <= a <= b <= hi for a, b in runs) or len(runs) > 4096:
        raise ValueError("unexpected image")
    if not runs:
        mode = "empty"
    elif runs == [(lo, hi)]:
        mode = "full"
    elif runs[0][0] == lo and runs[-1][1] == hi and abs(lo) <= SAFE and hi <= SAFE:
        mode = "set-only"
    elif ((runs[0][0] > lo and abs(runs[0][0]) <= SAFE)
          or (runs[-1][1] < hi and abs(runs[-1][1]) <= SAFE)):
        mode = "bound"
    else:
        mode = "off-wire"
    return dict(type=kind, mode=mode, runs=[[str(a), str(b)] for a, b in runs],
                size=str(_count(runs)), steps=steps, normal=normal)


def _case(family, kind, params, statement, image, *, helpers="", lib=None, proof=""):
    left, selected, right = statement.split("@")
    prefix = "package sketch;\n// 纸张与色样\nclass Sheet {\n"
    if helpers:
        prefix += "  " + helpers + "\n"
    prefix += "  static long sample(" + params + ") {\n    " + left
    files = {FILE: prefix + selected + right + "\n  }\n}\n", **(lib or {})}
    if len(files) > 3 or sum(len(v.encode()) for v in files.values()) > 1024:
        raise ValueError("source budget")
    start = len(prefix.encode())
    query = dict(sources=files, file=FILE, line=prefix.count("\n") + 1,
                 byteOffset=dict(start=start, end=start + len(selected.encode())))
    if not proof and not image[1]:
        raise ValueError("mathematical images need an explanation")
    return dict(id=_sha(query), query=query,
                label=dict(family=family, proof=proof, **_shape(kind, image)))


def _dev():
    # Bounded rectangle, local rewrites and explicit joins.
    f = "rectangle"
    guard = "if (u < -4 || u > 6 || v < 1 || v > 4) return 0;\n    "
    uv = (range(-4, 7), range(1, 5))
    yield _case(f, "int", "int u, int v", guard + "int p = 3 * u + v; return @p@;",
                _enum(lambda u, v: 3 * u + v, *uv))
    yield _case(f, "int", "int u, int v", guard + "if (u > v) u = v; return @u - v@;",
                _enum(lambda u, v: min(u, v) - v, *uv))
    yield _case(f, "int", "int u, int v", guard + "int p = u; p += v; p *= v; return @p@;",
                _enum(lambda u, v: (u + v) * v, *uv))
    yield _case(f, "int", "int u, int v", guard + "if (u + v > 6) return @u * v@; return 0;",
                _enum(lambda u, v: u * v if u + v > 6 else None, *uv))
    yield _case(f, "int", "int u, int v", guard + "return @(u - v) / v@;",
                _enum(lambda u, v: _quot(u - v, v), *uv))
    yield _case(f, "int", "int u, int v", guard + "int d = v - u; return @d * (v - u)@;",
                _enum(lambda u, v: (v - u) ** 2, *uv))
    yield _case(f, "byte", "byte n", "byte t = n; t += 127; t /= -2; return @t@;",
                _enum(lambda x: _quot(_narrow(x + 127, "byte"), -2), BYTE))
    yield _case(f, "int", "int n", "int before = n++; return @n - before@;", _closed(1),
                proof="Successor minus its input is one modulo 2^32, including wraparound.")
    yield _case(f, "int", "int n", "int k = n * 5 + 17; return @k@;", _closed(TYPES["int"]),
                proof="An odd multiplier and translation permute residues modulo 2^32.")

    # Conditional type at the selected expression precedes return conversion.
    f = "constant-operand"
    yield _case(f, "byte", "boolean mark, byte n", "final int cap = 1 << 6; return @mark ? cap : n@;",
                _enum(lambda mark, n: 64 if mark else n, FLAGS, BYTE))
    yield _case(f, "int", "boolean mark, byte n", "int cap = 1 << 6; return @mark ? cap : n@;",
                _enum(lambda mark, n: 64 if mark else n, FLAGS, BYTE))
    yield _case(f, "int", "boolean mark, short n", "return @mark ? (1 << 15) : n@;",
                _closed((-32768, 32768)), proof="32768 exceeds short by one, hence int promotion.")
    yield _case(f, "short", "boolean mark, short n", "return @mark ? (1 << 15) - 1 : n@;",
                _closed(TYPES["short"]), proof="The other int operand is a representable constant.")
    yield _case(f, "char", "boolean mark, char n", "final int white = 0xffff; return @mark ? n : white@;",
                _closed(TYPES["char"]), proof="The constant variable is representable as char.")
    yield _case(f, "int", "boolean mark, char n", "int white = 0xffff; return @mark ? n : white@;",
                _closed(TYPES["char"]), proof="A non-final local is not a constant expression. Type is int.")
    yield _case(f, "int", "boolean mark", "return @mark ? (short)-17 : (char)65000@;",
                _enum(lambda b: -17 if b else 65000, FLAGS))
    yield _case(f, "short", "boolean mark", "return @mark ? (short)-11 : (byte)-3@;",
                _enum(lambda b: -11 if b else -3, FLAGS))
    yield _case(f, "long", "boolean mark, char n", "return @mark ? n : (1L << 20)@;",
                _closed(TYPES["char"], 1 << 20), proof="The long operand promotes the result, with a gap.")

    # Distinct declarations and a pure directory of scalar teaching methods.
    f = "static-target"
    library = {"palette/Rule.java": "package palette;\npublic class Rule { "
               "public static int depth(int x){return 31;} public static int depth(long x){return 47;} "
               "public static short index(short n){return n;} }"}
    yield _case(f, "int", "byte step", "return @palette.Rule.depth(step)@;", _closed(31), lib=library,
                proof="Widening from byte chooses the more specific int overload.")
    yield _case(f, "int", "int step", "return @palette.Rule.depth(step + 0L)@;", _closed(47), lib=library,
                proof="The long arithmetic argument selects the long overload.")
    yield _case(f, "int", "short step", "int band = palette.Rule.index(step); return @band@;",
                _closed(TYPES["short"]), lib=library, proof="Identity on short followed by widening into int.")
    yield _case(f, "short", "short step", "return @palette.Rule.index(step)@;", _closed(TYPES["short"]),
                lib=library, proof="The selected invocation still has full declared short type.")
    by_name = dict(library, **{"sketch/Rule.java": "package sketch; class Rule { static int depth(int x){return 8;} }"})
    yield _case(f, "int", "int p", "return @Rule.depth(p) + palette.Rule.depth(p)@;", _closed(39),
                lib=by_name, proof="The unqualified same-package method and fully qualified target differ.")
    yield _case(f, "short", "byte n", "return @expand(n)@;", _enum(lambda x: (3 * x) - 1, BYTE),
                helpers="static short expand(byte k){return (short)(3*k-1);}")
    yield _case(f, "int", "boolean b", "return @edge(b) - edge(b)@;", _closed(0),
                helpers="static int edge(boolean b){return b ? 32 : 96;}",
                proof="The two pure calls have identical arguments and results.")
    yield _case(f, "int", "int n", "int t = wrap(n); return @t@;", _closed(TYPES["int"]),
                helpers="static int wrap(int n){return ~n;}", proof="Bitwise complement is an involution.")

    f = "normal-gate"
    yield _case(f, "int", "boolean a, boolean b",
                "if (!a || b) return 2; if (b) return @13@; return 3;",
                _enum(lambda a, b: 13 if a and not b and b else None, FLAGS, FLAGS))
    yield _case(f, "int", "boolean a, boolean b",
                "if (a && b) return 2; if (a) return @b ? 17 : 23@; return 0;",
                _enum(lambda a, b: (17 if b else 23) if a and not (a and b) else None, FLAGS, FLAGS))
    yield _case(f, "int", "boolean thick, int d",
                "if (d != 0) return 0; if (thick || 9 / d == 1) return @thick ? 6 : 2@; return 0;",
                _enum(lambda t: 6 if t else None, FLAGS))
    yield _case(f, "int", "boolean thick, int d",
                "if (d != 0) return 0; if (thick && 9 / d == 1) return @22@; return 0;",
                _enum(lambda t: None, FLAGS))
    yield _case(f, "byte", "byte delta",
                "if (delta < -4 || delta > 4) return 0; int p = 24 / delta; return @delta@;",
                _enum(lambda d: d if d else None, range(-4, 5)))
    yield _case(f, "int", "byte step", "int d = step - step; int k = 12 % d; return @k@;",
                _enum(lambda x: None, BYTE))
    yield _case(f, "int", "int left, int right", "if (left > right) return 0; "
                "if (left > right + 1 && right < 20) return @4@; return 0;", _closed(),
                proof="When right < 20, adding one cannot overflow. The first guard already proves left <= right.")
    yield _case(f, "int", "int left, int right", "if (left > right) return 0; "
                "if (left > right + 1) return @right@; return 0;", _closed((1 << 31) - 1),
                proof="Only MAX_VALUE wraps right+1 to MIN_VALUE. A zero left witnesses reachability.")

    f = "bit-window"
    yield _case(f, "int", "byte n", "return @(n & 0x25) + 2@;", _enum(lambda n: (n & 0x25) + 2, BYTE))
    yield _case(f, "int", "byte n", "return @(n | 0xf0)@;", _enum(lambda n: n | 240, BYTE))
    yield _case(f, "int", "byte n", "return @((n & 7) << 29)@;",
                _enum(lambda n: _narrow((n & 7) << 29, "int"), BYTE))
    yield _case(f, "int", "byte n", "return @((n & 3) << 31) >>> 27@;",
                _enum(lambda n: 16 if n & 1 else 0, BYTE))
    yield _case(f, "int", "byte width", "return @(0x80000000 >>> width) & 0x2a@;",
                _enum(lambda n: ((1 << 31) >> (n % 32)) & 42, BYTE))
    yield _case(f, "int", "short v", "return @v >>> 31 << 5@;",
                _enum(lambda v: 32 if v < 0 else 0, range(-32768, 32768)))
    yield _case(f, "int", "byte v, byte mask", "return @((v ^ mask) & 0x15) << 1@;",
                _enum(lambda v, mask: ((v ^ mask) & 21) * 2, BYTE, BYTE))
    yield _case(f, "long", "byte n", "return @(0x100000000L >>> (n + 64)) & 0x55L@;",
                _enum(lambda n: ((1 << 32) >> (n % 64)) & 85, BYTE))
    yield _case(f, "int", "int n", "return @(n ^ 0x301) + 1@;", _closed(TYPES["int"]),
                proof="Exclusive-or and modular increment each permute the whole int type.")

    f = "long-window"
    yield _case(f, "long", "byte n", "return @0x20000000000000L + n@;",
                _enum(lambda x: (1 << 53) + x, BYTE))
    yield _case(f, "long", "byte n", "return @-0x20000000000000L - n@;",
                _enum(lambda x: -(1 << 53) - x, BYTE))
    yield _case(f, "long", "byte n", "return @(1L << 59) + (n & 7)@;",
                _enum(lambda x: (1 << 59) + (x & 7), BYTE))
    yield _case(f, "long", "byte n", "long q = 0x7ffffffffffffffcL; q += n & 7; return @q@;",
                _enum(lambda x: _narrow((1 << 63) - 4 + (x & 7), "long"), BYTE))
    yield _case(f, "long", "boolean dark", "return @dark ? (1L << 52) : -(1L << 52)@;",
                _enum(lambda d: (1 << 52) if d else -(1 << 52), FLAGS))
    yield _case(f, "long", "long n", "long q = n ^ 0x0f00000000000000L; return @q@;",
                _closed(TYPES["long"]), proof="Exclusive-or with a constant is an involution on all long values.")


    yield _case("bit-window", "int", "int x", "return @(x >> 31) ^ 0x80000000@;",
                _closed(TYPES["int"][0], TYPES["int"][1]),
                proof="The signed right shift yields zero or all ones. Flipping the sign bit gives both endpoints.")
    yield _case("bit-window", "byte", "byte shade",
                "if ((shade & 3) == 1) shade = 0; return @shade@;",
                _enum(lambda x: 0 if x & 3 == 1 else x, BYTE))
    yield _case("normal-gate", "int", "byte t", "return @-128 / (t & 3)@;",
                _enum(lambda x: _quot(-128, x & 3) if x & 3 else None, BYTE))


def _sealed():
    f = "evaluated-arm"
    yield _case(f, "int", "boolean a, int p",
                "if (p != 2) return 1; if (a | (6 / (p - 2) > 1)) return @2@; return 0;",
                _enum(lambda flag: None, FLAGS))
    yield _case(f, "int", "byte n",
                "int p = n == 3 ? 10 : 18 / (n - 3); return @p@;",
                _enum(lambda n: 10 if n == 3 else _quot(18, n - 3), BYTE))
    yield _case(f, "int", "byte n",
                "if (n != 2 && n != 4) return 0; int t = n == 2 ? n + 1 : 24 / (n - 4); return @n + t@;",
                _enum(lambda n: 5 if n == 2 else None, (2, 4)))
    yield _case(f, "int", "boolean p, int n",
                "int d = p ? 1 : 0; if (n == 3 && 8 / d > 0) return @d@; return 0;",
                _enum(lambda p: 1 if p else None, FLAGS))
    yield _case(f, "int", "byte step", "int p = step > 0 ? 0 : 1; if (p == 0) return @14 / p@; return 3;",
                _enum(lambda x: None, BYTE))
    yield _case(f, "int", "byte x", "int t = x & 1; int s = 3 % t; return @s + t@;",
                _enum(lambda x: 1 if x & 1 else None, BYTE))
    yield _case(f, "int", "int x", "int d = x & 1; int t = d == 0 ? x / 2 : (x - 1) / 2; return @t@;",
                _closed((-(1 << 30), (1 << 30) - 1)),
                proof="Even inputs attain the full interval. The odd case decreases by one safely.")
    yield _case(f, "int", "int x", "int d = x != 0 ? x : 4; int t = 0 / d; return @x + t@;",
                _closed(TYPES["int"]), proof="The selected nonzero denominator makes the added term zero.")

    f = "dispatch-type"
    overload = ("static int pick(short n){return 2;} static int pick(int n){return 3;} "
                "static int pick(long n){return 5;}")
    yield _case(f, "int", "boolean turn, short x", "return @pick(turn ? x : 30000)@;",
                _closed(2), helpers=overload, proof="30000 is a short constant. The argument type is short.")
    yield _case(f, "int", "boolean turn, short x", "return @pick(turn ? x : 0x8001)@;",
                _closed(3), helpers=overload, proof="The other int operand exceeds the short range.")
    yield _case(f, "int", "boolean turn, byte x", "return @pick(turn ? (short)111 : x)@;",
                _closed(2), helpers=overload, proof="The special short/byte rule yields short.")
    yield _case(f, "int", "boolean turn, byte x", "return @pick(turn ? 3L : x)@;",
                _closed(5), helpers=overload, proof="The long branch forces a long argument.")
    yield _case(f, "int", "boolean turn, char x", "return @pick(turn ? (short)19 : x)@;",
                _closed(3), helpers=overload, proof="A char and a short promote to int.")
    yield _case(f, "int", "boolean turn", "return @pick(turn ? 14 : 21)@;",
                _closed(3), helpers=overload, proof="Neither int constant is narrowed by invocation conversion.")
    yield _case(f, "int", "boolean turn, byte x",
                "short v = 5; return @pick(turn ? +(byte)v : x)@;",
                _closed(3), helpers=overload, proof="The unary plus promotes a nonconstant operand to int.")

    f = "two-stage"
    library = {
        "paper/Curve.java": "package paper; public class Curve { "
                            "public static int rise(int x, int y){return y - x;} }",
        "paper/Fold.java": "package paper; public class Fold { "
                           "public static int area(int x){return Curve.rise(x, x+9);} "
                           "public static int span(int x){return Curve.rise(1,x);} }",
    }
    yield _case(f, "int", "int n", "return @paper.Fold.area(n)@;", _closed(9), lib=library,
                proof="Modulo 2^32, subtracting the input from its translated copy leaves nine.")
    yield _case(f, "int", "int n", "return @paper.Fold.span(n)@;", _closed(TYPES["int"]), lib=library,
                proof="Subtracting one permutes the entire int domain.")
    yield _case(f, "int", "byte n", "int h = paper.Fold.span(n); return @h@;",
                _enum(lambda x: x - 1, BYTE), lib=library)
    yield _case(f, "long", "int n", "long h = paper.Fold.span(n); return @h@;",
                _closed(TYPES["int"]), lib=library, proof="A full int result is widened into long.")
    yield _case(f, "int", "int n", "return @paper.Curve.rise(paper.Fold.span(n), n)@;",
                _closed(1), lib=library, proof="Both arguments retain the same original integer.")
    yield _case(f, "int", "int n", "int k = dims(n); return @k@;", _closed(TYPES["int"]),
                helpers="static int dims(int k){return Missing.width(k);}",
                proof="An omitted declaration supplies an opaque normal int result.")
    yield _case(f, "int", "int n", "int k = dims(n); if (k > -4) return 1; return @k@;",
                _closed((TYPES["int"][0], -4)), helpers="static int dims(int k){return Missing.width(k);}",
                proof="The guard restricts the assigned opaque int result.")

    f = "stored-lanes"
    yield _case(f, "byte", "byte n", "byte v = n; v >>>= 6; return @v@;",
                _enum(lambda n: _narrow((n % (1 << 32)) >> 6, "byte"), BYTE))
    yield _case(f, "short", "short n", "n &= 0x0305; n <<= 5; return @n@;",
                _enum(lambda n: _narrow((n & 773) * 32, "short"), range(-32768, 32768)))
    yield _case(f, "char", "char n", "n ^= 0xaaaa; n += 13; return @n@;",
                _closed(TYPES["char"]), proof="Both operations permute 16-bit residues.")
    yield _case(f, "char", "char n", "n |= 0x100; n %= 31; return @n@;",
                _enum(lambda n: (n | 256) % 31, range(65536)))
    yield _case(f, "byte", "byte n", "if (n < 0) n &= -4; return @n@;",
                _enum(lambda n: n & -4 if n < 0 else n, BYTE))
    yield _case(f, "byte", "byte n", "int t = n & 3; n <<= t; return @n@;",
                _enum(lambda n: _narrow(n << (n & 3), "byte"), BYTE))
    yield _case(f, "short", "short n", "if (n < 32760) return 0; n++; n++; return @n@;",
                _enum(lambda n: _narrow(n + 2, "short"), range(32760, 32768)))
    yield _case(f, "int", "int n", "if (n < 2147483640) return 0; int v = ++n; return @v >>> 30@;",
                _enum(lambda n: ((n + 1) % (1 << 32)) >> 30, range((1 << 31) - 8, 1 << 31)))
    yield _case(f, "int", "byte n", "byte b = n; int a = b++; return @b - a@;",
                _enum(lambda n: _narrow(n + 1, "byte") - n, BYTE))

    f = "folded-mask"
    yield _case(f, "int", "byte n", "return @((n & 3) + (n & 4)) ^ (n & 7)@;",
                _enum(lambda n: ((n & 3) + (n & 4)) ^ (n & 7), BYTE))
    yield _case(f, "int", "byte n", "return @((n << 28) >>> 30) & n@;",
                _enum(lambda n: (((n << 28) % (1 << 32)) >> 30) & n, BYTE))
    yield _case(f, "int", "byte n", "return @((n >> 1) & 5) | ((n & 1) << 4)@;",
                _enum(lambda n: ((n // 2) & 5) | ((n & 1) * 16), BYTE))
    yield _case(f, "int", "byte n", "return @3 << ((n & 5) - 2)@;",
                _enum(lambda n: _narrow(3 << ((n & 5) - 2) % 32, "int"), BYTE))
    yield _case(f, "int", "int n", "return @n ^ (n << 1)@;", _closed(TYPES["int"]),
                proof="Each bit is recoverable from the lowest bit up, hence a bijection.")
    yield _case(f, "long", "byte n", "return @((-7L << n) >>> 60) ^ 4L@;",
                _enum(lambda n: (((-7 << (n % 64)) % (1 << 64)) >> 60) ^ 4, BYTE))
    yield _case(f, "int", "byte n, byte k", "return @((n | 0x11) & k) & 0x69@;",
                _enum(lambda n, k: ((n | 17) & k) & 105, BYTE, BYTE))

    f = "clipped-wire"
    yield _case(f, "long", "byte n", "return @((long)n << 23) >>> 4@;",
                _enum(lambda n: ((n * (1 << 23)) % (1 << 64)) >> 4, BYTE))
    yield _case(f, "long", "long n", "if (n >= -9007199254740991L) return 0; return @n + 2L@;",
                _closed((-(1 << 63) + 2, -(1 << 53) + 2)), proof="The translated interval has a safe upper endpoint.")
    yield _case(f, "long", "byte n", "return @0x4000000000000000L * (n & 3)@;",
                _enum(lambda n: _narrow((1 << 62) * (n & 3), "long"), BYTE))
    yield _case(f, "long", "int n", "return @9007199254740990L + (n & 1)@;", _closed((SAFE - 1, SAFE)),
                proof="Both parity bits occur, and both resulting values are representable.")
    yield _case(f, "long", "long n", "long p = n - 2; return @p + 2@;", _closed(TYPES["long"]),
                proof="Modular subtraction followed by addition restores every input.")
    yield _case(f, "long", "boolean ink", "return @ink ? 0x7fffffffffffffffL : -0x7fffffffffffffffL@;",
                _enum(lambda b: (1 << 63) - 1 if b else 1 - (1 << 63), FLAGS))

    f = "exclusion"
    yield _case(f, "int", "int n", "if ((n + n & 1) != 0) return @n@; return 0;", _closed(),
                proof="Even parity survives signed 32-bit overflow.")
    yield _case(f, "int", "boolean a, boolean b",
                "if (a != b) return 0; if (a && !b) return @9@; return 0;",
                _enum(lambda a, b: 9 if a == b and a and not b else None, FLAGS, FLAGS))
    yield _case(f, "int", "int n",
                "if (n == 3 || n == 9) return 0; if (n >= 2 && n <= 9) return @n@; return 1;",
                _enum(lambda n: n if n not in (3, 9) else None, range(2, 10)))
    yield _case(f, "byte", "byte r", "if (r < -2 || r > 1) return 0; if (r != 0) return 1; return @r@;",
                _enum(lambda r: r if r == 0 else None, range(-2, 2)))
    yield _case(f, "int", "int n", "if (n >= 0) return 0; if (-n < 0) return @n@; return 0;",
                _closed(-(1 << 31)), proof="The only negative value equal to its modular negative is MIN_VALUE.")
    yield _case(f, "int", "int n", "if (n >= 0) return 0; if (~n < 0) return @n@; return 0;",
                _closed(), proof="Complement swaps the sign bit.")
    yield _case(f, "int", "byte n",
                "boolean p = n >= 0; p = !p; if (p) return @5 - n@; return 1;",
                _enum(lambda n: 5 - n if n < 0 else None, BYTE))


def _build(cohort):
    rows = list({"dev": _dev, "sealed": _sealed}[cohort]())
    if (not 0 < len(rows) <= 96 or sum(r["label"]["steps"] for r in rows) > 262144
            or len({_sha(r["query"]["sources"]) for r in rows}) != len(rows)):
        raise ValueError("invalid probe budget or repeated source")
    labels = {r["id"]: r["label"] for r in rows}
    queries = {r["id"]: r["query"] for r in rows}
    return queries, labels


def freeze(cohort):
    queries, labels = _build(cohort)
    if (_sha(queries), _sha(labels)) != LOCKS[cohort]:
        raise ValueError("changed questions or answers")
    return queries, labels


def _safe(value):
    return type(value) is int and abs(value) <= SAFE


def _comparison(truth, claim):
    shared = _overlap(truth, claim)
    return {"extra": str(_count(claim) - shared), "missing": str(_count(truth) - shared)}


def _decision(label, fact):
    """Judge every published claim, including a simultaneous interval and set."""
    mode = label["mode"]
    complete, reasons = fact.get("complete"), fact.get("reasons")
    if (type(complete) is not bool or not isinstance(reasons, list) or complete == bool(reasons)
            or not all(isinstance(reason, str) and reason for reason in reasons)):
        return "malformed", {}, []
    if not complete:
        if "interval" in fact or "values" in fact:
            return "leak", {}, []
        return {"empty": "empty-withheld", "full": "withheld", "set-only": "set-missed",
                "off-wire": "wire-withheld", "bound": "missed"}[mode], {}, []
    if mode == "empty":
        return "empty-claim", {}, []
    if "interval" not in fact and "values" not in fact:
        return "no-information", {}, []
    truth = [(int(a), int(b)) for a, b in label["runs"]]
    floor, ceiling = TYPES[label["type"]]
    lower, upper = floor, ceiling
    details = {}
    if "interval" in fact:
        interval = fact["interval"]
        if not isinstance(interval, dict) or not {"lower", "upper"} <= interval.keys():
            return "malformed", {}, []
        a, b = interval["lower"], interval["upper"]
        if not all(v is None or _safe(v) for v in (a, b)):
            return "unsafe-endpoint", {}, []
        if a is not None and b is not None and a > b:
            return "reversed", {}, []
        lower = floor if a is None else max(a, floor)
        upper = ceiling if b is None else min(b, ceiling)
        details["interval"] = _comparison(truth, [(lower, upper)] if lower <= upper else [])
    claim = [(lower, upper)] if lower <= upper else []
    if "values" in fact:
        values = fact["values"]
        if (not isinstance(values, list) or not 0 < len(values) <= 65536 or not all(map(_safe, values))
                or len(set(values)) != len(values)):
            return "invalid-set", details, []
        claim = _merge((v, v) for v in values)
        details["values"] = _comparison(truth, claim)
    if any(int(v["missing"]) for v in details.values()):
        return "too-narrow", details, []
    if claim[0][0] < lower or claim[-1][1] > upper:
        return "inconsistent", details, []
    if claim == [(floor, ceiling)]:
        return "no-information", details, []
    if mode == "off-wire":
        return "wire-estimate", details, claim
    if "values" in fact:
        return ("exact-set" if claim == truth else "wider-set"), details, claim
    lo, hi = truth[0][0], truth[-1][1]
    if claim == truth:
        return "exact-interval", details, claim
    if lower == lo and upper == hi:
        return "hull-only", details, claim
    if (lower == lo or not _safe(lo)) and (upper == hi or not _safe(hi)):
        return "wire-hull", details, claim
    return "wider-interval", details, claim


def _grade(query, label, record):
    if not record:
        return "absent", {}, []
    if "exception" in record:
        return "exception", {}, []
    if "repeat" in record:
        return "unstable", {}, []
    result = record.get("response", {})
    fields = ("file", "line", "byteOffset")
    if result.get("language") != "java" or any(_sha(query[k]) != _sha(result.get(k)) for k in fields):
        return "misaligned", {}, []
    fact = result.get("facts", {}).get(FACT)
    if not isinstance(fact, dict):
        return "absent", {}, []
    if "byteOffset" in fact and _sha(fact["byteOffset"]) != _sha(query["byteOffset"]):
        return "misaligned", {}, []
    grade, details, claim = _decision(label, fact)
    if fact.get("storageType") not in (None, label["type"]):
        details["typeMismatch"] = True
    return grade, details, claim


def _measure(queries, engine_sha256, reverse=False):
    import jstring
    from jstring import Inspector

    directory = Path(jstring.__file__).parent
    if engine_digest(directory) != engine_sha256:
        raise ValueError("unexpected candidate package")
    answers, cold, warm = {}, 0, 0
    for key in sorted(queries, reverse=reverse):
        query = queries[key]
        try:
            start = perf_counter_ns()
            view = Inspector(query["sources"])
            result = view.at(query["file"], **query["byteOffset"], facts=FACT)
            cold += perf_counter_ns() - start
            digest = _sha(result)
            start = perf_counter_ns()
            repeat = view.at(query["file"], **query["byteOffset"], facts=FACT)
            warm += perf_counter_ns() - start
            answers[key] = dict(response=result)
            if _sha(repeat) != digest or _sha(result) != digest:
                answers[key].update(repeat=repeat)
        except Exception as exc:
            answers[key] = dict(exception=type(exc).__name__)
    if engine_digest(directory) != engine_sha256:
        raise ValueError("changed candidate package")
    return dict(engine=engine_sha256, fact=FACT, questions=_sha(queries), reverse=reverse,
                digest=_sha(answers), answers=answers, coldNs=cold, repeatNs=warm)


def _delta(old, new):
    if old[2] and new[2]:
        common = _overlap(old[2], new[2])
        left, right = _count(old[2]), _count(new[2])
        if common == left == right:
            return "equal"
        if common == left:
            return "weaker"
        if common == right:
            return "stronger"
        return "incomparable"
    if old[2] or new[2]:
        return "lost" if old[2] else "new"
    protection = {"withheld", "empty-withheld"}
    if old[0] in protection and new[0] not in protection:
        return "lost-protection"
    if old[0] not in protection and new[0] in protection:
        return "new-protection"
    return "other"


def _validate(run, queries):
    if run["questions"] != _sha(queries) or run["fact"] != FACT or _sha(run["answers"]) != run["digest"]:
        raise ValueError("unmatched questions or altered responses")


def _score(queries, labels, run, baseline=None):
    _validate(run, queries)
    if labels.keys() != queries.keys():
        raise ValueError("mismatched labels")
    if baseline is not None:
        _validate(baseline, queries)
        if baseline["engine"] != BASELINE:
            raise ValueError("unexpected baseline")
    rows, groups, modes, grades, counts, changes = {}, {}, {}, Counter(), Counter(), Counter()
    for key, query in queries.items():
        label = labels[key]
        now = _grade(query, label, run["answers"].get(key))
        grade, details, claim = now
        item = dict(grade=grade, details=details, family=label["family"], mode=label["mode"])
        if baseline is not None:
            before = _grade(query, label, baseline["answers"].get(key))
            change = _delta(before, now)
            item.update(previous=before[0], change=change)
            changes[change] += 1
        rows[key] = item
        groups.setdefault(label["family"], Counter())[grade] += 1
        modes.setdefault(label["mode"], Counter())[grade] += 1
        grades[grade] += 1
        counts["useful"] += int(bool(claim))
        counts["typeMismatch"] += int(bool(details.get("typeMismatch")))
        for field in ("interval", "values"):
            if field in details:
                counts[field] += 1
                for part in ("extra", "missing"):
                    counts[field + "-" + part] += int(int(details[field][part]) > 0)
    return dict(engine=run["engine"], questions=_sha(queries), labels=_sha(labels), responses=run["digest"],
                baseline=baseline["digest"] if baseline else None, size=len(queries), grades=grades, counts=counts,
                modes=modes, groups=groups, changes=changes, extras=sorted(set(run["answers"]) - set(queries)),
                rows=rows)


def _read(path, expected=None):
    data = json.loads(path.read_bytes())
    if expected is not None and _sha(data) != expected:
        raise ValueError("changed inventory file")
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    save = commands.add_parser("freeze")
    measure = commands.add_parser("measure")
    grade = commands.add_parser("score")
    for cmd in (save, measure, grade):
        cmd.add_argument("--cohort", required=True, choices=tuple(LOCKS))
        cmd.add_argument("--questions", type=Path, required=True)
    for cmd in (save, grade):
        cmd.add_argument("--labels", type=Path, required=True)
    for cmd in (measure, grade):
        cmd.add_argument("--out", type=Path, required=True)
    measure.add_argument("--engine-sha256", required=True)
    measure.add_argument("--reverse", action="store_true")
    grade.add_argument("--run", type=Path, required=True)
    grade.add_argument("--baseline", type=Path)
    args = cli.parse_args()
    qhash, lhash = LOCKS[args.cohort]
    if args.command == "freeze":
        questions, labels = freeze(args.cohort)
        _write(args.questions, questions)
        _write(args.labels, labels)
        return
    queries = _read(args.questions, qhash)
    if args.command == "measure":
        result = _measure(queries, args.engine_sha256, args.reverse)
    else:
        before = _read(args.baseline) if args.baseline else None
        result = _score(queries, _read(args.labels, lhash), _read(args.run), before)
    _write(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"answers", "rows", "groups"}}, sort_keys=True))


if __name__ == "__main__":
    main()
