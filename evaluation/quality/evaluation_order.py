"""Straight-line Java argument evaluation at integer representation boundaries.

The handwritten columns give the first, second and third supplied number,
then the final stored value. Only the selected classroom expression is queried.
"""
from __future__ import annotations

from collections import Counter

from .replay import _check, _json
from .structural import _sha

_TYPES = dict(byte=(8, True), short=(16, True), char=(16, False), int=(32, True), long=(64, True))
_COLUMNS = (
    ("k++, k, k", (0, 1, 1, 1)),
    ("++k, k, k--", (1, 1, 1, 0)),
    ("k--, --k, k", (0, -2, -2, -2)),
    ("k, --k, k++", (0, -1, -1, 0)),
    ("k--, k++, k", (0, -1, 0, 0)),
    ("k += 3, k++, k -= 7", (3, 3, -3, -3)),
    ("k -= 4, --k, ++k", (-4, -5, -4, -4)),
    ("k, k = (TYPE)(k+2), k", (0, 2, 2, 2)),
    ("k = k++, ++k, k", (0, 1, 1, 1)),
    ("(k--), (k += 9), (k--)", (0, 8, 8, 7)),
    ("k, k = (TYPE)(k++ + 1), k++", (0, 1, 1, 2)),
    ("(k = (TYPE)(--k - 3)), k--, k", (-4, -4, -5, -5)),
)


def _signed(v, bits, signed):
    half = 2**(bits-1) if signed else 0
    return (v+half) % (2**bits)-half


def freeze():
    queries, labels = [], []
    expr = "result*17+(int)k"
    for token, (bits, signed) in _TYPES.items():
        lo = -(2**(bits-1)) if signed else 0
        hi = lo + 2**bits - 1
        for n in (lo, lo+1, 9, hi-1, hi):
            for form, offsets in _COLUMNS:
                source = (
                    "// 编织\nclass Weave {"
                    " static int ribbon(long a,long b,long c){return (int)(31L*a+7L*b+c);}"
                    f" static int layout(){{ {token} k={n}{'L' if token == 'long' else ''};"
                    f" int result=ribbon({form.replace('TYPE', token)});"
                    f" return {expr};}}}}")
                pos = source.encode().index(expr.encode())
                row = dict(file="Weave.java", source=source, span=[pos, pos+len(expr)])
                tag = _sha(_json(row))
                a, b, c, last = [_signed(n+v, bits, signed) for v in offsets]
                # Only the low 32 bits are observed. Addition and
                # multiplication preserve congruence modulo 2**32.
                expected = _signed((31*a+7*b+c)*17+last, 32, True)
                queries.append(dict(id=tag, **row))
                labels.append(dict(id=tag, storage=token, expected=expected))
    _check(len(queries) == len({q["id"] for q in queries}) == 300, "repeated argument expression")
    return queries, labels


def measure(queries, *, name="partition", reverse=False):
    from jstring import Inspector

    rows = []
    for q in queries[::-1] if reverse else queries:
        view = Inspector({q["file"]: q["source"]})
        keys = name+"_state,"+name+"_constraints"
        args = q["file"], *q["span"]
        answer = view.at(*args, facts=keys)
        _check(answer == view.at(*args, facts=keys), "unstable repeat")
        state, interval = [answer["facts"][k] for k in keys.split(",")]
        _check(answer["byteOffset"] == dict(zip(("start", "end"), q["span"], strict=True)),
               "wrong observation location")
        rows.append(dict(id=q["id"], state=state.get("value"), interval=interval.get("interval"),
                         complete=[state["complete"], interval["complete"]],
                         reasons=[state["reasons"], interval["reasons"]],
                         evidence=_sha(_json([state["evidence"], interval["evidence"]]))))
    return rows[::-1] if reverse else rows


def grade(labels, answers):
    groups, totals, errors = Counter(), Counter(), []
    for y, a in zip(labels, answers, strict=True):
        _check(y["id"] == a["id"], "misaligned argument position")
        v, bounds, expected = a["state"], a["interval"], y["expected"]
        if (a["complete"] == [True, True] and type(v) is int and v == expected
                and bounds == dict(lower=expected, upper=expected)):
            outcome = "exact"
        elif ((v is not None and expected not in (v if isinstance(v, list) else [v])) or
              (bounds and (bounds["lower"] is not None and expected < bounds["lower"] or
                           bounds["upper"] is not None and expected > bounds["upper"]))):
            outcome = "excluded"
            errors.append(y["id"])
        else:
            outcome = "wide" if v is not None or bounds else "unknown"
        totals[outcome] += 1
        groups[y["storage"]+"/"+outcome] += 1
    return dict(totals=totals, groups=groups, errors=errors)
