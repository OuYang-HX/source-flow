"""Deterministic single-row SQL drawing exercises. No database dependency."""

import hashlib
import json


# The marker stays inside a result column, before its optional alias.
_LAYOUTS = {
    "calibration": (
        ("solo", "SELECT @;"),
        ("prefix", "SELECT @ AS ink, 12 AS paper;"),
        ("suffix", "SELECT 8, NULL, @;"),
        ("middle", "-- 练习\nSELECT 3 AS x, @ AS y, 4 AS z;"),
    ),
    "heldout": (
        ("leading_note", "-- 区域, 甲\nSELECT @, 2 + 5, 6, NULL AS tint;"),
        ("trailing_note", "SELECT NULL AS sky, @ AS sea;\n-- 完成\n"),
        ("framed", "-- 色带\nSELECT 1, 2, 3, @ AS hue, 5;\n-- 边界\n"),
        ("wide", "SELECT 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, @ AS tip;"),
    ),
}


def _evaluate(left, op, right):
    if left is None or right is None:
        return None
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op not in ("/", "%"):
        raise ValueError(op)
    if right == 0:
        return None
    quotient = abs(left) // abs(right)
    if (left < 0) != (right < 0):
        quotient = -quotient
    return quotient if op == "/" else left - quotient * right


def _pairs(n):
    # Consecutive dividends in the same quotient interval, and across its edge.
    a = 3 * n
    yield (a + 2, "/", 3), (a + 3, "/", 3)
    yield (None, "+", n), (0, "+", n)
    yield (-a - 1, "%", 3), (-a - 2, "%", 3)
    yield (-a, "/", 3), (-a - 2, "/", 3)
    yield (n, "/", 0), (n, "%", 0)
    yield (n, "*", 2), (a, "-", n)
    yield (a, "-", 1), (a, "-", 2)
    yield (a, "%", 3), (a + 3, "%", 3)


def _side(layout, expression, protected):
    prefix, marker, suffix = layout.partition("@")
    assert marker and marker not in suffix
    sql_prefix = prefix.split("SELECT ", 1)[1]
    start = len(prefix.encode("utf-8"))
    text = " ".join("NULL" if part is None else str(part) for part in expression)
    return {
        "source": prefix + text + suffix,
        "start": start,
        "end": start + len(text.encode("utf-8")),
        "ordinal": sql_prefix.count(",") + 1,
        "value": None if protected else _evaluate(*expression),
    }


def _protect(layout, index):
    if index == 6:
        return layout.replace(";", " FROM palette;")
    if ", " in layout.split("SELECT ", 1)[1]:
        head, body = layout.split("SELECT ", 1)
        fields, terminator, tail = body.partition(";")
        columns = fields.split(", ")
        columns[1 if "@" in columns[0] else 0] = "?"
        return head + "SELECT " + ", ".join(columns) + terminator + tail
    return layout.replace(";", ", shade;")


def cases():
    rows = []
    seed = 2
    for split, layouts in _LAYOUTS.items():
        for family, layout in layouts:
            for index, (first, second) in enumerate(_pairs(seed)):
                protected = index >= 6
                template = _protect(layout, index) if protected else layout
                before = _side(template, first, protected)
                after = _side(template, second, protected)
                expected = "unknown"
                if not protected:
                    expected = "equal" if before["value"] == after["value"] else "changed"
                rows.append({
                    "id": f"paint_columns-{split}-{family}-{index + 1}",
                    "file": "Sheet.sql",
                    "language": "sql",
                    "split": split,
                    "group": "protection" if protected else "regular",
                    "family": family,
                    "expected": expected,
                    "before": before,
                    "after": after,
                })
            seed += 1
    return sorted(rows, key=lambda row: row["id"])


def _digest(records):
    data = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def registration():
    inputs, labels = [], []
    for row in cases():
        item = {key: row[key] for key in ("id", "file", "language", "split", "family")}
        label = {key: row[key] for key in ("id", "group", "expected")}
        for side in ("before", "after"):
            item[side] = {k: v for k, v in row[side].items() if k != "value"}
            label[side] = row[side]["value"]
        inputs.append(item)
        labels.append(label)
    return {
        "count": len(inputs),
        "inputs_sha256": _digest(inputs),
        "labels_sha256": _digest(labels),
    }
