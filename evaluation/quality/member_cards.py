"""Hand-labelled Java classroom fields. Each selection includes the semicolon."""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    declaration: str
    expected: str
    access: str | None = None
    final: bool | None = None
    nested: str | None = None
    host: str = "Scene"
    extra: str = ""


_CALIBRATION = {
    "package": (
        _Card("palette", "int palette;", "present", "package", False, "top"),
        _Card("charcoal", "final int charcoal = 2;", "present", "package", True, "top"),
        _Card("canvas", "private int canvas;", "absent", "private", False, "top"),
        _Card("towel", "private final int towel = 4;", "absent", "private", True, "top"),
        _Card("twin-jars", "int jar, lid;", "unknown"),
        _Card("paint-box", "int paintBox = 1;", "unknown", host="Scene<T>"),
    ),
    "open": (
        _Card("poster", "public int poster;", "present", "public", False, "top"),
        _Card("banner", "public final int banner = 1;", "present", "public", True, "top"),
        _Card("print", "private int print = 3;", "absent", "private", False, "top"),
        _Card("proof", "private final int proof = 6;", "absent", "private", True, "top"),
        _Card("paired-prints", "public int print, proof;", "unknown"),
        _Card("poster-box", "private int posterBox;", "unknown", host="Scene<T>"),
    ),
    "variable": (
        _Card("line", "public int line = 2;", "present", "public", False, "top"),
        _Card("stroke", "public int stroke;", "present", "public", False, "top"),
        _Card("dot", "public final int dot = 7;", "absent", "public", True, "top"),
        _Card("dash", "private int dash;", "absent", "private", False, "top"),
        _Card("two-marks", "public int dot = 1, dash = 2;", "unknown"),
        _Card("line-box", "public int lineBox;", "unknown", host="Scene<T>"),
    ),
    "inner": (
        _Card("brush", "private int brush;", "present", "private", False, "inner"),
        _Card("ink", "int ink = 2;", "present", "package", False, "inner"),
        _Card("sponge", "private int sponge;", "absent", "private", False, "top"),
        _Card("chalk", "int chalk = 1;", "absent", "package", False, "static"),
        _Card("two-pencils", "private int pencil, eraser;", "unknown"),
        _Card("brush-box", "int brushBox;", "unknown", host="Scene<T>"),
    ),
}

_HELDOUT = {
    "package": (
        _Card("pastel", "int pastel = 5;", "present", "package", False, "inner",
              extra="private int width;"),
        _Card("marker", "final int marker = 3;", "present", "package", True, "static"),
        _Card("easel", "private int easel = 2;", "absent", "private", False, "static",
              extra="int height;"),
        _Card("stencil", "private final int stencil = 1;", "absent", "private", True, "inner"),
        _Card("old-tile", "int tile;", "unknown", host="Scene extends Base"),
        _Card("retired-sheet", "@Deprecated private int sheet;", "unknown"),
    ),
    "open": (
        _Card("mural", "public int mural = 4;", "present", "public", False, "static",
              extra="private int height;"),
        _Card("border", "public final int border = 2;", "present", "public", True, "inner"),
        _Card("frame", "private int frame;", "absent", "private", False, "inner",
              extra="public int width;"),
        _Card("mat", "private final int mat = 5;", "absent", "private", True, "static"),
        _Card("old-stand", "public int stand;", "unknown", host="Scene extends Base"),
        _Card("retired-print", "@Deprecated public int plate = 8;", "unknown"),
    ),
    "variable": (
        _Card("arc", "public int arc;", "present", "public", False, "inner",
              extra="public final int radius = 2;"),
        _Card("curve", "public int curve = 8;", "present", "public", False, "static"),
        _Card("ring", "public final int ring = 3;", "absent", "public", True, "static",
              extra="public int radius;"),
        _Card("angle", "private int angle = 6;", "absent", "private", False, "inner"),
        _Card("old-loop", "public final int loop = 4;", "unknown", host="Scene extends Base"),
        _Card("retired-arc", "@Deprecated public int bend;", "unknown"),
    ),
    "inner": (
        _Card("swirl", "protected final int swirl = 2;", "present", "protected", True, "inner",
              extra="public int size;"),
        _Card("wash", "public int wash = 1;", "present", "public", False, "inner"),
        _Card("fold", "protected final int fold = 2;", "absent", "protected", True, "static",
              extra="public int size;"),
        _Card("shade", "public int shade = 1;", "absent", "public", False, "top",
              extra="private int tint;"),
        _Card("old-palette", "private int tray;", "unknown", host="Scene extends Base"),
        _Card("retired-ink", "@Deprecated int dye;", "unknown"),
    ),
}


def _render(card):
    lines = ["// 绘画课 · 画室记号"]
    if card.host == "Scene extends Base":
        lines.append("class Base {}")
    lines.append(f"class {card.host} {{")
    indent = "    "
    if card.nested in ("inner", "static"):
        modifier = "static " if card.nested == "static" else ""
        lines.append(indent + modifier + "class Panel {")
        indent += "    "
    if card.extra:
        lines.append(indent + card.extra)
    lines.append(indent + card.declaration)
    if card.nested in ("inner", "static"):
        lines.append("    }")
    lines.append("}")
    source = "\n".join(lines) + "\n"
    field = card.declaration.encode()
    start = source.encode().rindex(field)
    return source, start, start + len(field)


def cases() -> list[dict]:
    rows = []
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, cards in models.items():
            for card in cards:
                source, start, end = _render(card)
                rows.append({
                    "id": f"member-{model}-{split}-{card.family}",
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "family": card.family, "split": split, "model": model,
                    "file": "Scene.java", "language": "java", "source": source,
                    "start": start, "end": end, "expected": card.expected,
                    "access": card.access, "final": card.final, "nested": card.nested,
                })
    return rows
