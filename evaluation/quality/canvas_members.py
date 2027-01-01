"""Hand-labelled C++ classroom declarations and inline member paths."""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    expected: str
    header: str
    field: str
    access: str | None = None
    final: bool | None = None
    members: tuple[str, ...] = ()
    hops: int | None = None


_CLASS = "class Scene {"
_STRUCT = "struct Scene {"
_PRIVATE = "struct Scene {\nprivate:"
_PUBLIC = "class Scene {\npublic:"
_BASE = "struct Paper {};\nstruct Scene : Paper {"
_MACRO = "#define PANEL Scene\nclass PANEL {\npublic:"
_INK = "int ink = 2;"


_CALIBRATION = {
    "open": (
        _Card("default-tile", "present", _STRUCT, "int tile;", "public", False),
        _Card("visible-brush", "present", _PUBLIC, "const int brush = 4;", "public", True),
        _Card("default-jar", "absent", _CLASS, "int jar;", "private", False),
        _Card("hidden-paint", "absent", _PRIVATE, "int paint = 3;", "private", False),
        _Card("base-tile", "unknown", _BASE, "int tile;"),
        _Card("macro-brush", "unknown", _MACRO, "int brush;"),
    ),
    "variable": (
        _Card("fresh-line", "present", _STRUCT, "int line = 2;", "public", False),
        _Card("fresh-dot", "present", _PUBLIC, "int dot;", "public", False),
        _Card("fixed-line", "absent", _STRUCT, "const int line = 2;", "public", True),
        _Card("hidden-dot", "absent", _CLASS, "int dot;", "private", False),
        _Card("mutable-line", "unknown", _STRUCT, "mutable int line = 1;"),
        _Card("volatile-dot", "unknown", _PUBLIC, "volatile int dot;"),
    ),
    "publicUse": (
        _Card("read-ink", "present", _CLASS, _INK, "private", False,
              ("public:", "int sample() { return ink; }"), 1),
        _Card("write-ink", "present", _PRIVATE, _INK, "private", False,
              ("public:", "void draw(int ink) { this->ink = ink; }"), 1),
        _Card("hidden-ink", "absent", _CLASS, _INK, "private", False,
              ("int sample() { return ink; }",), 0),
        _Card("shadow-ink", "absent", _PRIVATE, _INK, "private", False,
              ("public:", "int sample(int ink) { return ink; }"), 0),
        _Card("external-ink", "unknown", "int borrow();\nclass Scene {", _INK,
              members=("public:", "int sample() { return borrow(); }")),
        _Card("overloaded-ink", "unknown", _CLASS, _INK,
              members=("int pick() { return ink; }", "int pick(int x) { return x; }",
                       "public:", "int sample() { return pick(); }")),
    ),
}

_HELDOUT = {
    "open": (
        _Card("reopened-frame", "present", _CLASS + "\nprivate:\npublic:",
              "int frame = 3;", "public", False),
        _Card("reopened-paper", "present", _STRUCT + "\nprotected:\npublic:",
              "const int paper = 2;", "public", True),
        _Card("closed-border", "absent", _PUBLIC + "\nprivate:",
              "int border;", "private", False),
        _Card("protected-mat", "absent", _STRUCT + "\nprotected:",
              "const int mat = 1;", "protected", True),
        _Card("base-frame", "unknown", _BASE + "\nprivate:", "int frame = 6;"),
        _Card("macro-mat", "unknown", _MACRO, "const int mat = 3;"),
    ),
    "variable": (
        _Card("reopened-curve", "present", _PRIVATE + "\npublic:",
              "int curve;", "public", False),
        _Card("reopened-arc", "present", _CLASS + "\nprotected:\npublic:",
              "int arc = 5;", "public", False),
        _Card("fixed-arc", "absent", _PRIVATE + "\npublic:",
              "const int arc = 5;", "public", True),
        _Card("protected-ring", "absent", _PUBLIC + "\nprotected:",
              "int ring;", "protected", False),
        _Card("volatile-curve", "unknown", _STRUCT, "volatile int curve = 6;"),
        _Card("mutable-ring", "unknown", _PUBLIC, "mutable int ring;"),
    ),
    "publicUse": (
        _Card("relayed-read", "present", _PRIVATE, _INK, "private", False,
              ("int pick() { return this->ink; }", "public:", "int show() { return pick(); }"), 2),
        _Card("layered-write", "present", _CLASS, _INK, "private", False,
              ("void stamp(int value) { ink = value; }", "void layer(int tone) { stamp(tone); }",
               "public:", "void draw(int color) { layer(color); }"), 3),
        _Card("detached-read", "absent", _CLASS, _INK, "private", False,
              ("int pick() { return ink; }", "int edge(int tone) { return tone; }",
               "public:", "int show(int value) { return edge(value); }"), 0),
        _Card("layered-shadow", "absent", _PRIVATE, _INK, "private", False,
              ("void stamp(int ink) { ink = 4; }", "void layer(int tone) { stamp(tone); }",
               "public:", "void draw(int value) { layer(value); }"), 0),
        _Card("recursive-layer", "unknown", _CLASS, _INK,
              members=("void coat(int tone) { coat(tone); }", "public:",
                       "void draw(int value) { coat(value); }")),
        _Card("external-layer", "unknown", "int blend(int tone);\n" + _PRIVATE, _INK,
              members=("int mix(int x) { return blend(x); }", "public:",
                       "int show(int value) { return mix(value); }")),
    ),
}


def cases() -> list[dict]:
    rows = []
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, cards in models.items():
            for card in cards:
                prefix = "// 绘画课 · 画布记号\n" + card.header + "\n    "
                source = prefix + card.field + "\n"
                for member in card.members:
                    source += ("" if member.endswith(":") else "    ") + member + "\n"
                source += "};\n"
                start = len(prefix.encode())
                row = {
                    "id": f"cpproute-{model}-{split}-{card.family}",
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "family": card.family, "split": split, "model": model,
                    "file": "Scene.cpp", "language": "cpp", "source": source,
                    "start": start, "end": start + len(card.field.encode()),
                    "expected": card.expected, "access": card.access, "final": card.final,
                    "nested": None if card.expected == "unknown" else "top",
                }
                if model == "publicUse":
                    row["hops"] = card.hops
                rows.append(row)
    return rows
