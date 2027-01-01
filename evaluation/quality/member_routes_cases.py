"""Inert Java classroom drawings. Labels and shortest method counts are hand-written."""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    expected: str
    field: str
    access: str | None
    final: bool | None
    clause: str = ""
    members: tuple[str, ...] = ()
    hops: int | None = None


_COPY = " implements java.lang.Cloneable"
_PERSIST = " implements java.io.Serializable"
_SHADE = "private int shade;"


_CALIBRATION = {
    "copy": (
        _Card("brush", "present", "private int brush;", "private", False, _COPY),
        _Card("chalk", "present", "public int chalk;", "public", False, _COPY),
        _Card("plain-brush", "absent", "private int brush;", "private", False),
        _Card("shared-chalk", "absent", "public static int chalk;", "public", False, _COPY),
        _Card("base-brush", "unknown", "private int brush;", None, None,
              " extends Canvas" + _COPY),
        _Card("other-chalk", "unknown", "public int chalk;", None, None, " implements Palette"),
    ),
    "persist": (
        _Card("ink", "present", "private int ink;", "private", False, _PERSIST),
        _Card("wash", "present", "protected int wash;", "protected", False, _PERSIST),
        _Card("plain-ink", "absent", "private int ink;", "private", False),
        _Card("temporary-wash", "absent", "protected transient int wash;", "protected", False,
              _PERSIST),
        _Card("base-ink", "unknown", "private int ink;", None, None, " extends Paper" + _PERSIST),
        _Card("other-wash", "unknown", "protected int wash;", None, None, " implements Swatch"),
    ),
    "publicUse": (
        _Card("direct-read", "present", _SHADE, "private", False,
              members=("public int show() { return shade; }",), hops=1),
        _Card("direct-write", "present", _SHADE, "private", False,
              members=("public void fill(int shade) { this.shade = shade; }",), hops=1),
        _Card("private-read", "absent", _SHADE, "private", False,
              members=("private int show() { return shade; }",), hops=0),
        _Card("shadow-read", "absent", _SHADE, "private", False,
              members=("public int show(int shade) { return shade; }",), hops=0),
        _Card("outside-read", "unknown", _SHADE, None, None,
              members=("public int show() { return borrow(); }",)),
        _Card("recursive-read", "unknown", _SHADE, None, None,
              members=("public int show() { return show(); }",)),
    ),
}

_HELDOUT = {
    "copy": (
        _Card("fixed-rim", "present", "protected final int rim = 4;", "protected", True, _COPY),
        _Card("tile", "present", "int tile;", "package", False, _COPY),
        _Card("shared-rim", "absent", "protected static final int rim = 4;", "protected", True,
              _COPY),
        _Card("plain-tile", "absent", "int tile;", "package", False),
        _Card("generic-rim", "unknown", "protected int rim;", None, None, "<T>" + _COPY),
        _Card("custom-tile", "unknown", "int tile;", None, None, _COPY,
              ("public int show() { return tile; }",)),
    ),
    "persist": (
        _Card("fixed-dot", "present", "public final int dot = 5;", "public", True, _PERSIST),
        _Card("stripe", "present", "int stripe;", "package", False, _PERSIST),
        _Card("shared-dot", "absent", "public static final int dot = 5;", "public", True, _PERSIST),
        _Card("temporary-stripe", "absent", "transient int stripe;", "package", False, _PERSIST),
        _Card("generic-dot", "unknown", "public int dot;", None, None, "<T>" + _PERSIST),
        _Card("custom-stripe", "unknown", "int stripe;", None, None, _PERSIST,
              ("private int sample() { return stripe; }",)),
    ),
    "publicUse": (
        _Card("indirect-read", "present", _SHADE, "private", False,
              members=("private int sample() { return this.shade; }",
                       "public int show() { return sample(); }"), hops=2),
        _Card("layered-write", "present", _SHADE, "private", False,
              members=("private void stamp(int ink, int rim) { shade = ink; }",
                       "private void layer(int a, int b) { stamp(b, a); }",
                       "public void draw(int x, int y) { layer(y, x); }"), hops=3),
        _Card("separate-edge", "absent", _SHADE, "private", False,
              members=("private int edge;",
                       "private int sample() { return this.shade; }",
                       "private int border() { return edge; }",
                       "public int show() { return border(); }"), hops=0),
        _Card("layered-shadow", "absent", _SHADE, "private", False,
              members=("private void stamp(int shade, int rim) { shade = rim; }",
                       "private void layer(int a, int b) { stamp(b, a); }",
                       "public void draw(int x, int y) { layer(y, x); }"), hops=0),
        _Card("outside-layer", "unknown", _SHADE, None, None,
              members=("private void layer(int ink) { borrow(ink); }",
                       "public void draw(int x) { layer(x); }")),
        _Card("recursive-layer", "unknown", _SHADE, None, None,
              members=("private void layer(int ink) { layer(ink); }",
                       "public void draw(int x) { layer(x); }")),
    ),
}


def cases() -> list[dict]:
    rows = []
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, cards in models.items():
            for card in cards:
                prefix = "// 绘画课\npublic class Scene" + card.clause + " {\n    "
                source = prefix + card.field + "\n"
                source += "".join("    " + member + "\n" for member in card.members)
                source += "}\n"
                start = len(prefix.encode())
                row = {
                    "id": f"route-{model}-{split}-{card.family}",
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "family": card.family, "split": split, "model": model,
                    "file": "Scene.java", "language": "java", "source": source,
                    "start": start, "end": start + len(card.field.encode()),
                    "expected": card.expected, "access": card.access, "final": card.final,
                    "nested": None if card.expected == "unknown" else "top",
                }
                if model == "publicUse":
                    row["hops"] = card.hops
                rows.append(row)
    return rows
