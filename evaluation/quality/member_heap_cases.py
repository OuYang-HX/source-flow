"""Inert Java drawings. Relations and equal input rows are handwritten."""

from typing import NamedTuple


class _Drawing(NamedTuple):
    expected: str
    rows: tuple[int, ...] | None
    body: str
    members: str


_BRUSH = (
    "class Brush { Ink tip; Brush(Ink paint) { this.tip = paint; } "
    "Ink pick() { return this.tip; } void dip(Ink paint) { this.tip = paint; } }"
)
_OUTER = (
    "Ink ink; class Brush { Ink pick() { return Scene.this.ink; } "
    "void dip(Ink paint) { Scene.this.ink = paint; } }"
)
_BARE = (
    "Ink ink; class Brush { Ink pick() { return ink; } "
    "void dip(Ink paint) { ink = paint; } }"
)
_PAIR = (
    "Scene a = new Scene(); Scene b = new Scene(); a.ink = red; b.ink = blue; "
    "Brush first = a.new Brush(); Brush second = b.new Brush(); "
)
_STATIC = "static Ink ink;"
_TWO = "static Ink ink; static Ink edge;"


_CALIBRATION = {
    "member": (
        _Drawing("must", (0, 1),
                 "Brush pen = new Brush(red); Ink left = pen.pick(); Ink right = red;", _BRUSH),
        _Drawing("may", (1,),
                 "Brush pen = new Brush(red); if (turn) { pen.dip(blue); } "
                 "Ink left = pen.pick(); Ink right = blue;", _BRUSH),
        _Drawing("distinct", (),
                 "Brush pen = new Brush(blue); Ink left = pen.pick(); pen.dip(red); "
                 "Ink right = pen.pick();", _BRUSH),
        _Drawing("unknown", None,
                 "Brush<Ink> pen = new Brush<Ink>(red); Ink left = pen.pick(); Ink right = red;",
                 "class Brush<T> { T tip; Brush(T c) { tip = c; } T pick() { return tip; } }"),
        _Drawing("unknown", None,
                 "Brush pen = new Brush(blue); Ink left = pen.pick(); Ink right = blue;",
                 _BRUSH.replace("return this.tip;", "return pick();")),
    ),
    "outer": (
        _Drawing("must", (0, 1), _PAIR +
                 "first.dip(blue); Ink left = first.pick(); Ink right = second.pick();", _OUTER),
        _Drawing("may", (0,), _PAIR +
                 "Ink left = second.pick(); if (turn) { second.dip(red); } Ink right = b.ink;", _BARE),
        _Drawing("distinct", (), _PAIR +
                 "Ink left = first.pick(); Ink right = second.pick();", _OUTER),
        _Drawing("unknown", None,
                 "Scene a = borrowScene(red); Brush pen = a.new Brush(); "
                 "Ink left = pen.pick(); Ink right = red;", _OUTER),
        _Drawing("unknown", None, _PAIR +
                 "Ink left = second.pick(); Ink right = blue;",
                 _BARE.replace("class Brush", "class Tool {} class Brush extends Tool")),
    ),
    "static": (
        _Drawing("must", (0, 1),
                 "ink = red; Ink left = Scene.ink; Ink right = red;", _STATIC),
        _Drawing("may", (1,),
                 "Scene.ink = red; if (turn) { ink = blue; } Ink left = ink; Ink right = blue;", _STATIC),
        _Drawing("distinct", (),
                 "ink = blue; Ink left = ink; Scene.ink = red; Ink right = Scene.ink;", _STATIC),
        _Drawing("unknown", None,
                 "Ink prior = Scene.ink; ink = red; Ink left = ink; Ink right = red;", _STATIC),
        _Drawing("unknown", None,
                 "Scene.ink = blue; Ink left = ink; Ink right = blue;", "static volatile Ink ink;"),
    ),
}

_HELDOUT = {
    "member": (
        _Drawing("must", (0, 1),
                 "Brush pen = new Brush(blue); Brush twin = pen; if (turn) { twin.dip(red); } "
                 "Ink left = pen.pick(); Ink right = twin.pick();", _BRUSH),
        _Drawing("may", (0,),
                 "Brush pen = new Brush(red); Brush spare = new Brush(blue); "
                 "Ink left = pen.pick(); if (turn) { pen = spare; } Ink right = pen.pick();", _BRUSH),
        _Drawing("distinct", (),
                 "Brush pen = new Brush(blue); Brush spare = new Brush(blue); "
                 "if (turn) { pen.dip(red); } else { spare.dip(red); } "
                 "Ink left = pen.pick(); Ink right = spare.pick();", _BRUSH),
        _Drawing("unknown", None,
                 "Brush pen = new Brush(red); Ink left = pen.pick(blue); Ink right = blue;",
                 _BRUSH[:-1] + "Ink pick(Ink c) { return c; } }"),
        _Drawing("unknown", None,
                 "Brush pen = new Brush(blue); Brush.Point dot = pen.new Point(); "
                 "Ink left = dot.sample(); Ink right = red;",
                 _BRUSH[:-1] + "class Point { Ink sample() { return tip; } } }"),
    ),
    "outer": (
        _Drawing("must", (0, 1), _PAIR +
                 "Brush twin = a.new Brush(); if (turn) { first.dip(blue); } "
                 "Ink left = twin.pick(); Ink right = first.pick();", _BARE),
        _Drawing("may", (1,), _PAIR +
                 "Brush chosen = second; if (turn) { chosen = first; } "
                 "Ink left = chosen.pick(); Ink right = a.ink;", _OUTER),
        _Drawing("distinct", (), _PAIR +
                 "Scene saved = a; a = b; Ink left = first.pick(); Ink right = a.ink;", _BARE),
        _Drawing("unknown", None, _PAIR +
                 "borrowBrush(first); Ink left = first.pick(); Ink right = second.pick();", _OUTER),
        _Drawing("unknown", None, _PAIR +
                 "first.dip(blue); Ink left = a.ink; Ink right = second.pick();",
                 _BARE.replace("ink = paint;", "ink = mix(paint);")),
    ),
    "static": (
        _Drawing("must", (0, 1),
                 "ink = red; edge = blue; if (turn) { Scene.ink = edge; } else { edge = Scene.ink; } "
                 "Ink left = Scene.edge; Ink right = ink;", _TWO),
        _Drawing("may", (0,),
                 "Scene.ink = blue; edge = ink; if (turn) { Scene.edge = red; } "
                 "Ink left = edge; Ink right = Scene.ink;", _TWO),
        _Drawing("distinct", (),
                 "ink = red; Scene.edge = ink; ink = blue; Ink left = edge; Ink right = ink;", _TWO),
        _Drawing("unknown", None,
                 "ink = red; repaint(); Ink left = Scene.ink; Ink right = red;", _STATIC),
        _Drawing("unknown", None,
                 "ink = blue; Ink left = Scene.ink; Ink right = blue;",
                 "static Ink ink; static { ink = new Ink(); }"),
    ),
}


def cases() -> list[dict]:
    result = []
    for split, groups in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for family, drawings in groups.items():
            mode = "" if family == "member" else "static "
            for number, drawing in enumerate(drawings, 1):
                prefix = (
                    "// 绘画课 · 墨色\nclass Scene {\n"
                    f"    {drawing.members}\n"
                    f"    {mode}void paint(boolean turn) {{\n"
                    "        Ink red = new Ink();\n"
                    "        Ink blue = new Ink();\n"
                    f"        {drawing.body}\n"
                    "        "
                )
                selected = "Ink sample = right;"
                start = len(prefix.encode("utf-8"))
                file = "Scene.java"
                result.append({
                    "id": f"member-heap-{family}-{split}-{number:02d}",
                    "family": family, "split": split, "file": file,
                    "files": {"Ink.java": "class Ink {}\n", file: prefix + selected + "\n    }\n}\n"},
                    "start": start, "end": start + len(selected.encode("utf-8")),
                    "expected": drawing.expected,
                    "equalRows": None if drawing.rows is None else list(drawing.rows),
                })
    return result
