"""Deterministic, hand-labelled single-projection localization benchmark."""

import hashlib
import json


# Each family contains three calibration items followed by one held-out item.
_REGULAR = (
    ("literal", (("0", 0), ("NULL", None), ("183", 183), ("nUlL", None))),
    ("sign", (("-42", -42), ("+8", 8), ("-(-7)", 7), ("+(-16)", -16))),
    ("addition", (("12 + 25", 37), ("4+0+9", 13), ("-7 + 2", -5), ("19 + (-23)", -4))),
    ("subtraction", (("7-15", -8), ("23 - 9 - 3", 11), ("0 - (-6)", 6), ("13 - (6 - 4)", 11))),
    ("product", (("4 * 13", 52), ("(-5)*9", -45), ("3*2*7", 42), ("-6 * (-8)", 48))),
    ("division", (("24/3", 8), ("17 / 5", 3), ("-19 / 4", -4), ("26 / (-7)", -3))),
    ("remainder", (("28 % 9", 1), ("-13%5", -3), ("18 % 6", 0), ("31 % (-8)", 7))),
    ("precedence", (("2+3*4", 14), ("25-12/3", 21), ("14%4+3", 5), ("8*4/5-2", 4))),
    ("grouping", (("(2+3)*4", 20), ("((17))", 17), ("(8-3)*(5+2)", 35), ("(6+(8-2))/4", 3))),
    ("signed_group", (("-(3+8)", -11), ("+(9-15)", -6), ("7 * -(4-6)", 14), ("-((3-7)*2)", 8))),
    ("null_arithmetic", (("NULL + 5", None), ("3*NULL", None), ("-NULL", None), ("(NULL-9)/2", None))),
    ("zero_divisor", (("9/0", None), ("12 % 0", None), ("7/(5-5)", None), ("1+(0/0)", None))),
    ("ifnull", (("ifnull(NULL, 12)", 12), ("IFNULL(0,9)", 0), ("ifnull(NULL,NULL)", None), ("IfNull(-3, 8)", -3))),
    ("nullif", (("nullif(6,6)", None), ("NULLIF(2, 4)", 2), ("nullif(3,NULL)", 3), ("NullIf(NULL,1)", None))),
    ("coalesce", (("coalesce(NULL,4,5)", 4), ("COALESCE(NULL,NULL,-8)", -8), ("coalesce(NULL,NULL)", None), ("Coalesce(0, NULL, 7)", 0))),
    ("composition", (("ifnull(5/0, 3+4)", 7), ("nullif(2*3,6)+1", None), ("coalesce(nullif(4,4),9)-2", 7), ("-(ifnull(NULL,2)*5)", -10))),
)

_PROTECTION = (
    ("column", ("subtotal", "units + 1", "-(balance)", "(quantity * 3) - 5")),
    ("column_argument", ("ifnull(cost, 0)", "nullif(7, score)", "coalesce(tax, 3)", "2 * ifnull(rate, 1)")),
    ("unknown_call", ("lesson_fee(4)", "lesson_total(2,3)+1", "-lesson_count(0)", "(lesson_sum(3,7)*2)")),
    ("nested_call", ("ifnull(lesson_rate(2),0)", "nullif(4,lesson_key(5))", "coalesce(lesson_id(8),9)", "lesson_cost(ifnull(NULL,3))")),
)

_FORMATS = (
    ("SELECT ", ""),
    (" select  ", ";"),
    ("SeLeCt ", "  ; "),
    ("  SELECT   ", " "),
)


def frozen():
    """Return new records on every call. All offsets are half-open UTF-8 bytes."""
    rows = []
    for guard, families in ((False, _REGULAR), (True, _PROTECTION)):
        for index, (family, items) in enumerate(families):
            for slot, item in enumerate(items):
                expr, value = (item, None) if guard else item
                prefix, suffix = _FORMATS[(index + slot) % len(_FORMATS)]
                start = len(prefix.encode())
                end = start + len(expr.encode())
                ident = f"azurite_{len(rows)+1:03d}"
                rows.append(dict(
                    id=ident, source=prefix + expr + suffix, file=ident + ".sql",
                    language="sql", start=start, end=end,
                    selectStart=len(prefix) - len(prefix.lstrip()), selectEnd=end,
                    group="protection" if guard else "regular",
                    split="holdout" if slot == 3 else "calibration",
                    expected=value, guard=guard, family=family,
                ))
    return rows


def _digest(rows, keys):
    payload = [{k: row[k] for k in keys} for row in rows]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def registration():
    rows = frozen()
    return {
        "version": 1,
        "count": len(rows),
        "counts": {
            group: {
                split: sum(r["group"] == group and r["split"] == split for r in rows)
                for split in ("calibration", "holdout")
            } for group in ("regular", "protection")
        },
        "input_sha256": _digest(rows, ("id", "source", "file", "language")),
        "label_sha256": _digest(rows, ("id", "start", "end", "selectStart", "selectEnd",
                                       "group", "split", "expected", "guard", "family")),
    }

