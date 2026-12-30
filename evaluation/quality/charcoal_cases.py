"""Independently annotated C++ sketches. See charcoal_cases.md."""

import hashlib
import json
import re

# Each row records open declaration names (None for unknown), statements
# and the complete mark argument. @ identifies a contributing numeric token.
_SETS = {
    "calibration": {
        "carbon": [
            ("x", "int a=x; x=4;", "a + @2"),
            ("xy", "int a=y; y=x; x=a;", "x - y"),
            ("", "int a=x; a=@5; x=a;", "x"),
            ("", "int a=@8; int b=a; a=y;", "b * @3"),
            (None, "int a=x; adjust(a); x=1;", "a"),
            (None, "adjust(y); int a=y; y=6;", "a + y"),
        ],
        "grip": [
            ("y", "int &r=x; r=y;", "x"),
            ("x", "int &r=x; int &s=x; s=r + @7;", "r - x"),
            ("", "int &r=y; y=@9;", "r"),
            ("", "int &r=x; int &s=y; r=@3; s=x + @3;", "r * s"),
            (None, "int &r=y; adjust(r); x=2;", "y"),
            (None, "int &r=x; int &s=x; adjust(x); y=s;", "r + y"),
        ],
        "reset": [
            ("x", "adjust(y); y=x + @4;", "y"),
            ("y", "int a=y; int &r=x; adjust(x); r=a;", "x + a"),
            ("", "int &r=x; adjust(r); x=@6;", "r + @1"),
            ("", "adjust(x); adjust(y); y=@2; x=y * @5;", "x - y"),
            (None, "int &r=x; adjust(r); r=2; adjust(y);", "x"),
            (None, "adjust(x); int a=x; x=7; y=a;", "y * 0"),
        ],
    },
    "heldout": {
        "relay": [
            ("xy", "int &r=x; int &s=r; s=y + r; y=3;", "r"),
            ("x", "int &r=y; int &s=r; int &t=s; t=x; x=0;", "s - r"),
            ("", "int &r=x; int &s=r; r=@4; x=s * @2;", "s"),
            ("", "int a=y; int &r=a; int &s=r; s=@7; y=r;", "y + a"),
            (None, "int &r=x; int &s=r; adjust(s); y=5;", "r - x"),
            (None, "int &r=y; int &s=r; adjust(r); s=1; adjust(x);", "s"),
        ],
        "shadow": [
            ("x", "int &r=x; int a=r; adjust(r); int b=a + @3;", "b - a"),
            ("y", "int a=y * @0; int &r=a; y=7; int b=r; r=x;", "b"),
            ("", "int &r=y; r=@5; int a=r; adjust(y);", "a + @5"),
            ("", "int a=x; int &r=a; r=@8; int b=a; adjust(r); a=y;", "b"),
            (None, "int a=y; int &r=a; adjust(a); int b=r; r=9;", "b + r"),
            (None, "int &r=x; int a=r; adjust(a); r=2; int b=a + x;", "b"),
        ],
        "revisit": [
            ("y", "adjust(x); x=y; int a=x; adjust(x);", "a"),
            ("x", "int a=x; adjust(x); x=2; adjust(y); int &r=x; r=a + @6;", "x"),
            ("", "int a=y; adjust(a); a=@3; int b=a; adjust(x);", "b * @4"),
            ("", "int &r=y; adjust(y); r=x; adjust(r); y=@0;", "r"),
            (None, "int a=x; int &r=a; adjust(r); a=5; adjust(y); y=1;", "r"),
            (None, "adjust(y); y=6; int a=y; adjust(a); a=4; x=y;", "x + a"),
        ],
    },
}


def _case(split, family, number, row):
    params, body, argument = row
    key = f"charcoal-{split}-{family}-{number:02d}"
    header = "int plot(int x, int y) {\n"
    prefix = header + "    " + body.replace("; ", ";\n    ") + "\n    return mark("
    annotated = prefix + argument + ");\n}\n"
    source = annotated.replace("@", "")
    start = len(prefix.replace("@", "").encode())
    end = start + len(argument.replace("@", "").encode())
    if params is None:
        expected = "unknown"
        leaves = None
    else:
        expected = "parameter-component" if params else "literal-only"
        leaves = []
        for name in params:
            pos = len(header[:header.index(name)].encode())
            leaves.append([pos, pos + 1])
        for match in re.finditer(r"@([0-9]+)", annotated):
            pos = len(annotated[:match.start()].replace("@", "").encode())
            leaves.append([pos, pos + len(match[1])])
    return dict(id=key, language="cpp", file=key + ".cpp", source=source,
                start=start, end=end, split=split, family=family,
                group="protection" if params is None else "regular",
                expected=expected, leaves=leaves)


def cases():
    rows = [_case(split, family, i, row)
            for split, families in _SETS.items()
            for family, sketches in families.items()
            for i, row in enumerate(sketches, 1)]
    return sorted(rows, key=lambda item: item["id"])


def _digest(rows):
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def registration():
    rows = cases()
    labels = [{k: row[k] for k in ("id", "expected", "leaves")} for row in rows]
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "leaves")}
              for row in rows]
    return dict(count=len(rows), inputs_sha256=_digest(inputs), labels_sha256=_digest(labels))
