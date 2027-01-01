"""Independent drawing examples. Brackets in the fixtures label source tokens."""

import re


# family, preceding declarations/definitions, body before mark(ink).
# FEED is varied independently of the path. [token] is a manual leaf annotation.
_CALIBRATION = (
    ("snapshot", "",
     "int pool = FEED; int ink = pool; pool = 12;"),
    ("replace", "",
     "int ink = height; int& tip = ink; tip = FEED;"),
    ("offset", "",
     "int ink = FEED; int& tip = ink; ink = tip + [2];"),
    ("temporary", "void inspect(int);",
     "int ink = FEED; inspect(ink + 1);"),
    ("stamp", "void stamp(int& dst, int shade) { dst = shade; }",
     "int ink = height; stamp(ink, FEED);"),
    ("double_bind", "void stroke(int& a, int& b, int c) { a = c; b = a + [3]; }",
     "int ink = height; stroke(ink, ink, FEED);"),
    ("local_copy", "void dab(int color, int& dst) { color = color + [4]; dst = color; }",
     "int ink = height; dab(FEED, ink);"),
    ("forward", "void set(int& a, int b) { a = b; }\n"
     "void tint(int v, int& t) { set(t, v); }",
     "int ink = height; tint(FEED, ink);"),
)

_HELDOUT = (
    ("cross_copy", "",
     "int pad = FEED; int ink = height; int& edge = pad; int& line = ink; "
     "line = edge; edge = height;"),
    ("two_offsets", "",
     "int pad = FEED + [5]; int ink = pad + [6];"),
    ("shared_input", "",
     "int pad = FEED; int& a = pad; int& b = pad; a = b + [8]; int ink = a + b;"),
    ("probe_inside", "void probe(int);\n"
     "void pen(int& dst, int& src) { probe(src + 2); dst = src; }",
     "int ink = height; int pad = FEED; pen(ink, pad);"),
    ("frozen_value", "void mix(int& dst, int old) { dst = 11; dst = old + [9]; }",
     "int ink = FEED; mix(ink, ink);"),
    ("reverse_bind", "void draw(int& a, int& b, int& c) { b = c; a = b + [10]; }",
     "int pad = FEED; int ink = height; int& nib = ink; draw(nib, ink, pad);"),
    ("successive", "void copy(int& x, int& y) { x = y; }",
     "int ink = height; int pad = FEED; int buf = height; copy(buf, pad); "
     "pad = height; copy(ink, buf);"),
    ("three_calls", "void put(int x, int& y) { y = x + [13]; }\n"
     "void fill(int& t, int v) { int& r = t; put(v, r); }\n"
     "void brush(int v, int& out) { fill(out, v); }",
     "int ink = height; brush(FEED, ink);"),
)

_CALIBRATION_GUARDS = (
    ("opaque", "void blur(int&);", "int ink = width; blur(ink);"),
    ("opaque_alias", "void fade(int&);",
     "int ink = 7; int& edge = ink; fade(edge);"),
    ("retained", "void save(int&); void tick();",
     "int ink = height; save(ink); ink = 7; tick();"),
    ("branch", "", "int ink = width; if (height) { ink = 7; }"),
    ("pointer", "", "int ink = width; int* p = &ink; *p = 7;"),
    ("opaque_copy", "void wash(int&);",
     "int pad = width; wash(pad); int ink = pad;"),
)

_HELDOUT_GUARDS = (
    ("opaque_forward", "void fog(int&);\nvoid coat(int& x) { fog(x); }",
     "int ink = 7; coat(ink);"),
    ("retained_alias", "void keep(int&); void replay(int);",
     "int ink = 7; int& nib = ink; keep(nib); ink = width; replay(height + 2);"),
    ("retained_inside", "void pin(int&); void flush();\n"
     "void paint(int& x) { pin(x); x = 7; }",
     "int ink = width; paint(ink); flush();"),
    ("conditional_helper", "void stripe(int& x, int h) { if (h) { x = 7; } }",
     "int ink = width; stripe(ink, height);"),
    ("pointer_helper", "void trace(int* p, int c) { *p = c; }",
     "int ink = 7; trace(&ink, width);"),
    ("opaque_pair", "void swapTone(int&, int&);",
     "int pad = width; int ink = 7; swapTone(pad, ink); int sample = ink; ink = sample;"),
)


def _case(split, family, helpers, body, expected):
    regular = expected != "unknown"
    width = "[width]" if expected == "parameter-component" else "width"
    feed = "width" if expected == "parameter-component" else "[7]"
    template = (
        "// 绘图练习\nvoid mark(int);\n"
        + (helpers + "\n" if helpers else "")
        + f"void render(int {width}, int height) {{\n  "
        + body.replace("FEED", feed).replace("; ", ";\n  ")
        + "\n  mark(ink);\n}\n"
    )
    parts = re.split(r"\[(width|[0-9]+)\]", template)
    leaves = []
    offset = 0
    for index, part in enumerate(parts):
        end = offset + len(part.encode("utf-8"))
        if index % 2:
            leaves.append([offset, end])
        offset = end
    source = "".join(parts)
    start = source.encode("utf-8").index(b"mark(ink)") + len(b"mark(")
    return {
        "id": f"{split}-{family}-{expected}",
        "file": "Drawing.cpp",
        "language": "cpp",
        "source": source,
        "start": start,
        "end": start + len(b"ink"),
        "split": split,
        "group": "regular" if regular else "protection",
        "family": family,
        "expected": expected,
        "leaves": leaves,
    }


def cases() -> list[dict]:
    result = []
    for split, regular, guards in (
        ("calibration", _CALIBRATION, _CALIBRATION_GUARDS),
        ("heldout", _HELDOUT, _HELDOUT_GUARDS),
    ):
        for row in regular:
            for expected in ("parameter-component", "literal-only"):
                result.append(_case(split, *row, expected))
        for row in guards:
            result.append(_case(split, *row, "unknown"))
    return result
