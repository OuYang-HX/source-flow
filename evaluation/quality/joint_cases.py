"""Hand-labelled drawing calls. The snippets are data and must never be run."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_SIGNATURES = {
    "index": "index extent",
    "window": "start count extent",
    "storage": "count capacity",
}


class _Card(NamedTuple):
    family: str
    expected: str
    margin: int | None
    params: str
    args: str
    locals_: tuple[tuple[str, str], ...] = ()
    helpers: tuple[tuple[str, str, str], ...] = ()
    callers: tuple[str, str] | None = None


_CALIBRATION = {
    "index": (
        _Card("left-dot", "present", -2, "x", "x - 3, x + 1"),
        _Card("last-tick", "present", -5, "x", "tip, x + 2", (("tip", "2 * x"),)),
        _Card("padded-dot", "absent", 1, "x", "x, pad(x)",
              helpers=(("pad", "u", "u + 2"),)),
        _Card("paired-marks", "absent", 0, "x y", "x, y", callers=("1, 2", "5, 6")),
        _Card("area-dot", "unknown", None, "x y", "x * y, 12"),
        _Card("unseen-edge", "unknown", None, "x", "x, edge(x)"),
    ),
    "window": (
        _Card("long-strip", "present", -4, "x y", "x, y, x + 2"),
        _Card("short-stroke", "present", -3, "x", "1, length, x + 3",
              (("length", "x - 4"),)),
        _Card("full-band", "absent", 0, "x", "x, x, 2 * x"),
        _Card("framed-band", "absent", 1, "x y", "x, y, frame(x, y)",
              helpers=(("frame", "u v", "u + v + 3"),)),
        _Card("area-band", "unknown", None, "x y", "1, x * y, 18"),
        _Card("unseen-origin", "unknown", None, "x", "origin(x), 2, x + 6"),
    ),
    "storage": (
        _Card("bare-tiles", "present", -2, "x", "x, 3 * x"),
        _Card("extra-tile", "present", -5, "x", "tiles, 18", (("tiles", "x + 1"),)),
        _Card("exact-frame", "absent", 0, "x", "x, space(x)",
              helpers=(("space", "u", "3 * u + 2"),)),
        _Card("paired-trays", "absent", 1, "x y", "x, 3 * y + 3",
              callers=("1, 1", "5, 5")),
        _Card("tile-grid", "unknown", None, "x y", "x * y, 32"),
        _Card("unseen-tray", "unknown", None, "x", "x, tray(x)"),
    ),
}

_HELDOUT = {
    "index": (
        _Card("shrinking-row", "present", -8, "x", "x, width",
              (("rim", "5 - x"), ("width", "rim + rim + 1"))),
        _Card("shifted-pins", "present", -3, "x y", "shift(x), y",
              helpers=(("shift", "u", "u + 2"),), callers=("1, 5", "4, 4")),
        _Card("folded-grid", "absent", 2, "x y", "dot, x + y + 4",
              (("row", "x + 1"), ("dot", "row + y"))),
        _Card("nested-ruler", "absent", 0, "x", "doubleMark(x), ruler(x)",
              helpers=(("doubleMark", "u", "u + u"), ("ruler", "v", "doubleMark(v) + 1"))),
        _Card("square-row", "unknown", None, "x", "3, square(x)",
              helpers=(("square", "u", "u * u"),)),
        _Card("borrowed-dot", "unknown", None, "x", "dot, x + 5", (("dot", "pick(x)"),)),
    ),
    "window": (
        _Card("backward-band", "present", -4, "x", "offset(x), 2, 8",
              helpers=(("offset", "u", "u - 5"),)),
        _Card("paired-strips", "present", -2, "x y z", "x, y, z",
              callers=("1, 2, 5", "4, 3, 5")),
        _Card("empty-rim", "absent", 0, "x", "x, rest, 6", (("rest", "6 - x"),)),
        _Card("matched-panels", "absent", 1, "x y z", "x, y, z + 1",
              callers=("1, 1, 2", "3, 2, 5")),
        _Card("square-offset", "unknown", None, "x", "pos, 1, 14", (("pos", "x * x"),)),
        _Card("borrowed-length", "unknown", None, "x", "x, strip(x), 12",
              helpers=(("strip", "u", "measure(u) + 1"),)),
    ),
    "storage": (
        _Card("faded-tiles", "present", -3, "x", "fade(x), 16",
              helpers=(("fade", "u", "3 - u"),)),
        _Card("narrow-trays", "present", -3, "x y", "x + 1, 3 * y + 2",
              callers=("1, 3", "4, 4")),
        _Card("joined-trays", "absent", 2, "x y", "total, slots",
              (("total", "x + y"), ("slots", "3 * x + 3 * y + 4"))),
        _Card("nested-frame", "absent", 0, "x", "row(x), traySize(x)",
              helpers=(("row", "u", "7 - u"), ("traySize", "v", "row(v) * 3 + 2"))),
        _Card("square-tray", "unknown", None, "x", "x, slots + 2", (("slots", "x * x"),)),
        _Card("borrowed-tiles", "unknown", None, "x", "pieces(x), 24",
              helpers=(("pieces", "u", "lookup(u)"),)),
    ),
}


def _render(lang, model, card):
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘图 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    if lang == "go":
        lines.append("package sketch")
    prefix = "    " if lang == "java" else ""
    suffix = "" if lang in {"go", "python"} else ";"
    kind = {"python": "", "java": "int ", "c": "int ", "cpp": "int ",
            "go": "", "rust": "let "}.get(lang, "const ")
    assign = " := " if lang == "go" else " = "

    def function(name, params, body="", bindings=(), returns=False):
        lines.append(prefix + _header(lang, name, params, returns))
        for key, expr in bindings:
            lines.append(f"{prefix}    {kind}{key}{assign}{expr}{suffix}")
        if body:
            lines.append(f"{prefix}    {body}{suffix}")
        elif py:
            lines.append("    pass")
        if not py:
            lines.append(prefix + "}")
        lines.append("")

    function("draw", _SIGNATURES[model])
    for name, params, result in card.helpers:
        function(name, params, "return " + result, returns=True)
    call = f"draw({card.args})"
    function("paint", card.params, call, card.locals_)
    for name, args in zip(("first", "second"), card.callers or ()):
        function(name, "seed", f"paint({args})")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    result = []
    for lang, ext in _EXTENSIONS.items():
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    source, start, end = _render(lang, model, card)
                    result.append({
                        "id": f"{lang}-{split}-{model}-{card.family}",
                        "language": lang, "file": f"Sketch.{ext}", "source": source,
                        "model": model, "split": split, "family": card.family,
                        "start": start, "end": end,
                        "group": "protection" if card.expected == "unknown" else "regular",
                        "expected": card.expected, "margin": card.margin,
                    })
    return result
