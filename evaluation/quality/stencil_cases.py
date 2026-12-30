"""Hand-labelled scalar drawing exercises. Square brackets delimit data leaves."""

import hashlib
import json
import re


_LITERAL = "literal-only"
_PARAM = "parameter-component"
_UNKNOWN = "unknown"

# Each row is an independent annotation. No inference from the effect call.
_FAMILIES = (
    ("calibration", "tip", (
        (_LITERAL, "shade(x); mark([17]);"),
        (_LITERAL, "mark([3] + [12]); shade(y);"),
        (_PARAM, "shade(y); mark([x] + [4]);"),
        (_PARAM, "mark([y] - [x]); shade(x);"),
        (_UNKNOWN, "shade(y); mark(y + 2);"),
        (_UNKNOWN, "shade(y, x); mark(8 - x);"),
    )),
    ("calibration", "radius", (
        (_LITERAL, "int r = [10]; shade(y); mark(r);"),
        (_LITERAL, "int r = [4] + [9]; mark(r); shade(r);"),
        (_PARAM, "int r = [x]; shade(x); mark(r);"),
        (_PARAM, "shade(x); int r = [y] - [5]; mark(r);"),
        (_UNKNOWN, "int r = 15; shade(r); mark(r);"),
        (_UNKNOWN, "shade(x); int r = x + 7; mark(r);"),
    )),
    ("calibration", "span", (
        (_LITERAL, "int a = [6]; int b = [18]; shade(x); mark(b - a);"),
        (_LITERAL, "int a = [2]; int b = [13]; mark(a + b); shade(b);"),
        (_PARAM, "int a = [y]; shade(y); int b = [11]; mark(a + b);"),
        (_PARAM, "int a = [x]; int b = [y]; shade(x, y); mark(b - a);"),
        (_UNKNOWN, "int a = 2; int b = 8; shade(a); mark(a + b);"),
        (_UNKNOWN, "int a = x; int b = 9; shade(y, b); mark(b - a);"),
    )),
    ("heldout", "offset", (
        (_LITERAL, "int p = [14]; int q = p - [2]; shade(p); mark(q + [3]);"),
        (_LITERAL, "shade(x); int p = [1]; int q = p + [6]; mark([20] - q);"),
        (_PARAM, "int p = [y]; shade(y); int q = p + [8]; mark(q - [1]);"),
        (_PARAM, "int p = [x]; int q = p - [4]; mark([y] + q); shade(q);"),
        (_UNKNOWN, "int p = 5; shade(p); int q = p + 8; mark(q - 2);"),
        (_UNKNOWN, "int p = y; int q = p - 9; shade(q); mark(4 + q);"),
    )),
    ("heldout", "fork", (
        (_LITERAL, "int c = [5]; int l = c - [2]; int r = c + [2]; shade(c); mark(l + r);"),
        (_LITERAL, "int c = [8]; int l = c - [4]; shade(x); int r = c + [6]; mark(r - l);"),
        (_PARAM, "int c = [x]; int l = c - [1]; shade(x); int r = c + [y]; mark(l + r);"),
        (_PARAM, "int c = [7]; int l = c - [y]; int r = c + [y]; mark(r - l); shade(l);"),
        (_UNKNOWN, "int c = 9; int l = c - 2; shade(c); int r = c + 3; mark(l + r);"),
        (_UNKNOWN, "int c = x; int l = c - 3; int r = c + 2; shade(l, r); mark(r - l);"),
    )),
    ("heldout", "guide", (
        (_LITERAL, "int g = [19]; int& pen = x; shade(pen); mark(g + [2]);"),
        (_LITERAL, "int g = [16]; int& pen = g; mark(g - [3]); shade(pen);"),
        (_PARAM, "int g = [y]; int& pen = y; shade(pen); mark(g + [x]);"),
        (_PARAM, "int g = [x]; int& pen = g; shade(y); mark(g + [5]);"),
        (_UNKNOWN, "int g = 12; int& pen = g; shade(pen); mark(g + 3);"),
        (_UNKNOWN, "int g = 8; int& pen = y; shade(pen); mark(g - y);"),
    )),
)


def _case(split, family, number, expected, body):
    # A tagged parameter use always refers to its declaration in the header.
    header = "void plot(int x, int y) {\n"
    source = header
    spans = set()
    for statement in body.rstrip(";").split("; "):
        source += "    "
        cursor = 0
        for tag in re.finditer(r"\[([xy]|[0-9]+)\]", statement):
            source += statement[cursor:tag.start()]
            token = tag[1]
            offset = header.index(token) if token in ("x", "y") else len(source)
            spans.add((offset, offset + len(token)))
            source += token
            cursor = tag.end()
        source += statement[cursor:] + ";\n"
    source += "}\n"
    # All emitted tokens and whitespace are ASCII.
    start = source.index("mark(") + len("mark(")
    return {
        "id": f"stencil-{family}-{number:02d}",
        "language": "cpp",
        "file": "Plot.cpp",
        "source": source,
        "start": start,
        "end": source.index(");", start),
        "split": split,
        "family": family,
        "group": "protection" if expected == _UNKNOWN else "regular",
        "expected": expected,
        "leaves": None if expected == _UNKNOWN else [list(s) for s in sorted(spans)],
    }


def cases():
    """Return fresh records, including fresh nested lists."""
    return sorted(
        (_case(split, family, i, expected, body)
         for split, family, rows in _FAMILIES
         for i, (expected, body) in enumerate(rows, 1)),
        key=lambda row: row["id"],
    )


def _digest(records):
    data = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def registration():
    rows = cases()
    inputs = ("id", "language", "file", "source", "start", "end", "split", "family")
    labels = ("id", "group", "expected", "leaves")
    return {
        "count": len(rows),
        "inputs_sha256": _digest([{k: row[k] for k in inputs} for row in rows]),
        "labels_sha256": _digest([{k: row[k] for k in labels} for row in rows]),
    }
