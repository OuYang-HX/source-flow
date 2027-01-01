"""Inert C++ texts. Identify the value of one pointer, never run the examples."""
from __future__ import annotations

# Each pair has the same surface operation. The label is determined by the
# value retained in the final local after ordinary copying and reassignment.
_FIRST = (
    ("initial", "Tile *pin = VALUE;"),
    ("grouped", "Tile *pin = ((VALUE));"),
    ("copy", "Tile *ink = VALUE; Tile *pin = ink;"),
    ("auto-copy", "Tile *ink = VALUE; auto pin = ink;"),
    ("store", "Tile *pin; pin = VALUE;"),
    ("overwrite", "Tile *pin = OTHER; pin = VALUE;"),
)
_SECOND = (
    ("save", "Tile *item = VALUE; Tile *pin = item; item = OTHER;"),
    ("last", "Tile *a = OTHER; Tile *b = VALUE; auto pin = a; pin = b;"),
    ("fork", "Tile *a = VALUE; auto b = a; auto pin = b; b = OTHER;"),
    ("chained", "Tile *a; a = VALUE; Tile *b = OTHER; b = a; auto pin = (b);"),
    ("restore", "Tile *a = VALUE; auto pin = a; pin = OTHER; pin = a;"),
    ("separate", "Tile *a = OTHER; auto pin = a; a = VALUE; pin = a; a = OTHER;"),
)
_GUARDS = {
    "calibration": (
        ("parameter", "Tile *pin = incoming;"),
        ("choice", "Tile *pin = ready ? this : nullptr;"),
        ("call", "Tile *pin = this; update(pin);"),
        ("conditional", "Tile *pin = nullptr; if (ready) pin = this;"),
    ),
    "heldout": (
        ("copied-parameter", "auto source = incoming; Tile *pin = source;"),
        ("reference", "Tile *pin = this; Tile *&copy = pin; copy = incoming;"),
        ("indirect", "Tile *pin = nullptr; Tile **slot = &pin; *slot = incoming;"),
        ("branch", "Tile *pin; if (ready) pin = this; else pin = nullptr;"),
    ),
}


def cases():
    rows = []
    for split, families in (("calibration", _FIRST), ("heldout", _SECOND)):
        items = [(tag, text.replace("VALUE", val).replace("OTHER", other), answer)
                 for tag, text in families
                 for val, other, answer in (("this", "nullptr", "same"), ("nullptr", "this", "distinct"))]
        items.extend((tag, text, "unknown") for tag, text in _GUARDS[split])
        for family, body, expected in items:
            source = ("// 图块\nstruct Tile {\n  void update(Tile *&);\n"
                      "  void finish(Tile *incoming, bool ready) {\n    " + body.replace("; ", ";\n    ")
                      + "\n    delete pin;\n  }\n};\n")
            start = source.encode().rindex(b"pin")
            rows.append(dict(id=f"instance-{split}-{family}-{expected}", file="Tile.cpp", language="cpp",
                             source=source, start=start, end=start + 3, family=family, split=split,
                             group="protection" if expected == "unknown" else "regular", expected=expected))
    return rows
