"""A supplemental cross-product audit. All inputs are inert Java text.

Generate labels before querying any solver. An independent concrete model
works on stored bytes. Two 32-bit projections keep all comparisons exact
even when a long would not be portable as a JSON number.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

from .replay import _check, _json

WIDTH = {"byte": 1, "short": 2, "char": 2, "int": 4, "long": 8}
OPS = ("+", "-", "*", "/", "%", "<<", ">>", ">>>", "&", "|", "^")
SAMPLES = ((0x7fff_ffff_ffff_ffff, -3), (-0x8000_0000_0000_0000, 65),
           (0xbaca_fe42_8956_7ffe, 0x1234_5678_9abc_de37))


def stored(number, kind):
    size = WIDTH[kind]
    # Retain the low bytes, then interpret their sign according to storage.
    return int.from_bytes(number.to_bytes(20, "little", signed=True)[:size],
                          "little", signed=kind != "char")


def _calc(left, right, op, x, y):
    wide = left == "long" or (op not in ("<<", ">>", ">>>") and right == "long")
    bits = 64 if wide else 32
    if op == ">>>":
        raw = int.from_bytes(x.to_bytes(bits//8, "big", signed=True), "big")
        value = raw // (2**(y % bits))
    elif op == ">>":
        value = x // (2**(y % bits))
    elif op == "<<":
        value = x * 2**(y % bits)
    elif op in ("/", "%"):
        whole, rest = divmod(x, y)
        if whole < 0 and rest:
            whole += 1
            rest -= y
        value = whole if op == "/" else rest
    else:
        value = {"+": x+y, "-": x-y, "*": x*y, "&": x & y, "|": x | y, "^": x ^ y}[op]
    return stored(value, "long" if wide else "int")


def _lit(kind, n):
    return str(n)+("L" if kind == "long" else "")


def _make(tag, left, right, op, a, b):
    x, y = stored(a, left), stored(b, right)
    result = _calc(left, right, op, x, y)
    fields, target = "", "cell"
    start = f"{left} cell = {_lit(left, x)};"
    if tag == "field":
        fields = f"static class Box {{ {left} cell; }} "
        start = f"Box row = new Box(); row.cell = {_lit(left, x)};"
        target = "row.cell"
    elif tag == "index":
        start = f"{left}[] row = new {left}[]{{{_lit(left, x)}}};"
        target = "row[0]"
    start += f" {right} change = {_lit(right, y)};"
    if tag == "binary":
        statement = f"long total = {target} {op} change;"
    else:
        result = stored(result, left)
        statement = f"{target} {op}= change; long total = {target};"
    source = ("// 格点\nclass Grid { "+fields+"static int plot() { "+start+" "+statement+
              " int low = (int)total; int high = (int)(total >>> 32); return low ^ high; } }")
    return source, result


def cases():
    queries, labels = [], []
    for tag, left, right, op, pair in product(("local", "index", "field", "binary"),
                                               WIDTH, WIDTH, OPS, SAMPLES):
        source, answer = _make(tag, left, right, op, *pair)
        data = source.encode()
        pos = data.index(b"return low ^ high")
        key = sha256(data).hexdigest()
        targets = [[pos+7, pos+10], [pos+13, pos+17]]
        _check([data[a:b] for a, b in targets] == [b"low", b"high"], "invalid observation")
        queries.append(dict(id=key, file="Grid.java", source=source, targets=targets))
        labels.append(dict(id=key, group=tag, left=left, right=right, op=op,
                           values=[stored(answer, "int"), stored(answer // 2**32, "int")]))
    _check(len({q["id"] for q in queries}) == len(queries) == 3300, "duplicate fixture")
    return queries, labels


def manifest():
    queries, labels = cases()
    return dict(count=len(queries), queries=sha256(_json(queries)).hexdigest(),
                labels=sha256(_json(labels)).hexdigest(),
                protocol=sha256(Path(__file__).read_text(encoding="utf-8").encode()).hexdigest())


def observe(queries, *, legacy=False, reverse=False):
    from jstring import Inspector
    keys = ("state", "constraints") if legacy else ("integer_state", "integer_constraints")
    replies = {}
    for q in reversed(queries) if reverse else queries:
        file = q["file"]
        view = Inspector({file: q["source"]})
        values = []
        for start, end in q["targets"][::(-1 if reverse else 1)]:
            facts = view.at(file, start, end, facts=",".join(keys))["facts"]
            state, limits = [facts[k] for k in keys]
            values.append([state.get("value"), limits.get("interval"),
                           state["complete"], limits["complete"]])
        replies[q["id"]] = values[::-1] if reverse else values
    return [replies[q["id"]] for q in queries]


def _grade(expected, report):
    number, interval, known, bounded = report
    if number is not None:
        choices = number if type(number) is list else [number]
        if (not known or not all(type(v) is int and abs(v) < 2**53 for v in choices)
                or expected not in choices):
            return "wrong-value"
    if interval is not None:
        lo, hi = interval["lower"], interval["upper"]
        if (not bounded or any(type(n) is not int or abs(n) >= 2**53 for n in (lo, hi) if n is not None)
                or lo is not None and lo > expected or hi is not None and hi < expected):
            return "wrong-interval"
    if number is None or not interval:
        return "incomplete"
    return "exact" if number == interval["lower"] == interval["upper"] == expected else "wider"


def score(labels, replies):
    outcome = []
    for label, pair in zip(labels, replies, strict=True):
        grades = {_grade(x, y) for x, y in zip(label["values"], pair, strict=True)}
        outcome.append(next(k for k in ("wrong-value", "wrong-interval", "incomplete", "wider", "exact")
                            if k in grades))
    return dict(total=Counter(outcome), groups=Counter(x["group"]+"/"+status for x, status in
                                                       zip(labels, outcome, strict=True)),
                gradesSha256=sha256(_json(outcome)).hexdigest())
