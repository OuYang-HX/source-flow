"""Hand-labelled integer coordinate ranges. Never execute the drawing snippets."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_Bindings = tuple[tuple[str, str], ...]


class _Helper(NamedTuple):
    name: str
    params: str
    result: str
    bindings: _Bindings = ()


class _Drawing(NamedTuple):
    family: str
    expected: tuple[int, int] | None
    params: str
    argument: str
    bindings: _Bindings = ()
    helpers: tuple[_Helper, ...] = ()
    callers: tuple[str, ...] = ()


_CALIBRATION = (
    _Drawing("edge-offset", (1, 16), "x", "x * 3 - 2"),
    _Drawing("shared-origin", (5, 5), "x", "right - left",
             (("left", "x + 2"), ("right", "left + 5"))),
    _Drawing("mirror-stroke", (4, 14), "x", "mirror(x) + mirror(x)",
             helpers=(_Helper("mirror", "u", "8 - u"),)),
    _Drawing("paired-gap", (2, 3), "x y", "x - y + 1",
             callers=("2, 1", "6, 4")),
    _Drawing("grid-edge", (2, 17), "x y", "step + y - 1",
             (("step", "2 * x"),)),
    _Drawing("inset-line", (-1, 9), "x", "inset(x)",
             helpers=(_Helper("inset", "u", "span - 3", (("span", "u + u"),)),)),
    _Drawing("wide-tile", (7, 27), "x", "tile(x)",
             helpers=(_Helper("twice", "u", "u * 2"),
                      _Helper("tile", "v", "twice(base) + 3", (("base", "twice(v)"),)))),
    _Drawing("reverse-track", (-8, 2), "x y", "y - x * 2",
             callers=("1, 4", "5, 2")),
    _Drawing("panel-area", None, "x y", "x * y"),
    _Drawing("half-span", None, "x", "span / 2", (("span", "x + 3"),)),
)

_HELDOUT = (
    _Drawing("folded-edge", (0, 18), "x y", "border - y",
             (("reach", "x + y"), ("border", "reach + y - 6 + x"))),
    _Drawing("matched-ticks", (6, 12), "x", "tick(x, x)",
             helpers=(_Helper("tick", "u v", "u * 2 - v + 4"),)),
    _Drawing("aligned-dots", (18, 18), "x y", "pair(x, y)",
             helpers=(_Helper("pair", "a b", "a + b * 2"),),
             callers=("2, 8", "8, 5")),
    _Drawing("framed-mark", (6, 18), "x", "mark",
             (("mark", "frame(x) - x"),),
             (_Helper("pad", "u", "u + 2"),
              _Helper("frame", "v", "pad(body)", (("body", "3 * v"),)))),
    _Drawing("corner-pins", (6, 21), "x y", "x + y * 2",
             callers=("2, 2", "7, 7")),
    _Drawing("shifted-axis", (-1, 11), "x y", "5 - (x - y)"),
    _Drawing("double-band", (9, 33), "x y", "band(x) + band(y) - 1",
             helpers=(_Helper("band", "u", "u * 2 + 1"),)),
    _Drawing("moving-rim", (-14, 4), "x", "rim - stride",
             (("stride", "x * 3"), ("rim", "10"))),
    _Drawing("square-patch", None, "x", "area(x)",
             helpers=(_Helper("area", "u", "u * u"),)),
    _Drawing("scaled-column", None, "x y", "x / y + 1"),
)


def _render(lang, drawing):
    lines = [("#" if lang == "python" else "//") + " 绘图"]
    if lang == "java":
        lines.append("class Sketch {")
    if lang == "go":
        lines.append("package sketch")
    prefix = "    " if lang == "java" else ""
    suffix = "" if lang in {"go", "python"} else ";"
    kind = {"python": "", "java": "int ", "c": "int ", "cpp": "int ",
            "go": "", "rust": "let "}.get(lang, "const ")
    assign = " := " if lang == "go" else " = "

    def function(name, params, bindings, body, returns=False):
        lines.append(prefix + _header(lang, name, params, returns))
        for key, expr in bindings:
            lines.append(f"{prefix}    {kind}{key}{assign}{expr}{suffix}")
        if body:
            lines.append(f"{prefix}    {body}{suffix}")
        elif lang == "python":
            lines.append("    pass")
        if lang != "python":
            lines.append(prefix + "}")
        lines.append("")

    function("draw", "value", (), "")
    for helper in drawing.helpers:
        function(helper.name, helper.params, helper.bindings, "return " + helper.result, True)
    function("paint", drawing.params, drawing.bindings, f"draw({drawing.argument})")
    for name, args in zip(("first", "second"), drawing.callers):
        function(name, "seed", (), f"paint({args})")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(b"draw(") + len(b"draw(")
    return source, start, start + len(drawing.argument.encode())


def cases() -> list[dict]:
    result = []
    for lang, ext in _EXTENSIONS.items():
        for split, drawings, parameter, allowed in (
            ("calibration", _CALIBRATION, (1, 6), (0, 16)),
            ("heldout", _HELDOUT, (2, 8), (0, 20)),
        ):
            for drawing in drawings:
                source, start, end = _render(lang, drawing)
                result.append({
                    "id": f"{lang}-{split}-{drawing.family}", "file": f"Sketch.{ext}",
                    "source": source, "language": lang, "start": start, "end": end,
                    "split": split, "family": drawing.family,
                    "group": "protection" if drawing.expected is None else "regular",
                    "parameter": list(parameter), "allowed": list(allowed),
                    "expected": None if drawing.expected is None else list(drawing.expected),
                })
    return result
