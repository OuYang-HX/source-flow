"""Inert drawing snippets and byte-level source annotations. Never run the snippets."""

import re
from typing import NamedTuple


_EXTENSIONS = {
    "java": "java", "javascript": "js", "typescript": "ts", "tsx": "tsx",
    "arkts": "ets", "python": "py", "go": "go", "c": "c", "cpp": "cpp", "rust": "rs",
}
_LITERAL = "literal-only"
_OPEN = "parameter-component"
_UNKNOWN = "unknown"


class _Function(NamedTuple):
    name: str
    params: str
    bindings: tuple[tuple[str, str], ...]
    result: str
    guard: str = ""


class _Drawing(NamedTuple):
    family: str
    expected: str
    inputs: str
    argument: str
    shape: _Function
    prior: _Function | None = None
    save: bool = False


_CALIBRATION = (
    _Drawing("fixed-margin", _LITERAL, "", "margin()",
             _Function("margin", "", (("pad", "6"),), "pad + 2")),
    _Drawing("tile-width", _LITERAL, "", "tile(12, 3)",
             _Function("tile", "span gap", (("inner", "span - gap"), ("edge", "inner * 2")),
                       "edge + gap"), save=True),
    _Drawing("grid-pitch", _LITERAL, "", "pitch(7)",
             _Function("pitch", "side", (("unit", "scale(side, 4)"),), "unit + 1"),
             _Function("scale", "size ratio", (), "size * ratio")),
    _Drawing("translated-origin", _OPEN, "offset", "shift(offset)",
             _Function("shift", "delta", (("left", "delta + 13"),), "left + left"), save=True),
    _Drawing("frame-depth", _OPEN, "height border", "frame(height, 5, border)",
             _Function("frame", "outer top bottom",
                       (("first", "outer - top"), ("second", "first - bottom"),
                        ("depth", "second + 9")), "depth")),
    _Drawing("stroke-limit", _OPEN, "weight", "stroke(weight, 11)",
             _Function("stroke", "pen cap", (("tip", "pen * 3"),), "extend(tip, cap)"),
             _Function("extend", "head tail", (("reach", "head + tail"),), "reach + 2")),
    _Drawing("clip-left", _UNKNOWN, "origin", "clip(origin)",
             _Function("clip", "pos", (("adjusted", "pos - 4"),), "adjusted", "adjusted")),
    _Drawing("external-brush", _UNKNOWN, "", "brush(8)",
             _Function("brush", "radius", (("ink", "lookup(radius)"),), "ink + 6"), save=True),
)

_HELDOUT = (
    _Drawing("canvas-half", _LITERAL, "", "canvas(21 - 3)",
             _Function("canvas", "width",
                       (("rim", "2"), ("body", "width - rim"), ("extent", "body + body")),
                       "extent - rim"), save=True),
    _Drawing("dot-spacing", _LITERAL, "", "spacing()",
             _Function("spacing", "", (("gap", "dots()"), ("pitch", "gap * gap")), "pitch"),
             _Function("dots", "", (("count", "4 + 3"),), "count + 1")),
    _Drawing("diagonal-mark", _LITERAL, "", "mark(5, 5, 2)",
             _Function("mark", "row col step", (("index", "row * step + col"),),
                       "place(index, step, 8)"),
             _Function("place", "cell stride inset", (("point", "cell + inset"),),
                       "point - stride")),
    _Drawing("paired-ticks", _OPEN, "distance", "ticks(distance, distance)",
             _Function("ticks", "nearby faraway", (("pair", "nearby + faraway"),),
                       "pair * 2 - nearby")),
    _Drawing("panel-corner", _OPEN, "column baseline", "corner(baseline + 2, column)",
             _Function("corner", "level axis",
                       (("start", "axis * 7"), ("end", "rise(level, start)")), "end - 1"),
             _Function("rise", "floor line", (("lift", "floor + 3"), ("peak", "line + lift")),
                       "peak"), save=True),
    _Drawing("arc-radius", _OPEN, "zoom", "arc(9, zoom)",
             _Function("arc", "radius factor", (("diameter", "radius + radius"),),
                       "magnify(diameter * factor)"),
             _Function("magnify", "length", (("extra", "length - 1"),), "extra + length")),
    _Drawing("conditional-inset", _UNKNOWN, "padding", "inset(padding, 6)",
             _Function("inset", "pad limit", (("diff", "limit - pad"),),
                       "diff + pad", "pad"), save=True),
    _Drawing("missing-palette", _UNKNOWN, "tone", "shade(tone)",
             _Function("shade", "hue", (("key", "hue + 17"),), "palette(key)")),
)


def _header(lang, name, params, returns):
    names = params.split()
    if lang == "python":
        return f"def {name}({', '.join(names)}):"
    if lang == "go":
        args = ", ".join(f"{p} int" for p in names)
        signature = f"func {name}({args})" + (" int" if returns else "")
    elif lang == "rust":
        args = ", ".join(f"{p}: i32" for p in names)
        signature = f"fn {name}({args})" + (" -> i32" if returns else "")
    elif lang in {"java", "c", "cpp"}:
        args = ", ".join(f"int {p}" for p in names)
        if not args and lang == "c":
            args = "void"
        prefix = "static " if lang == "java" else ""
        signature = prefix + ("int " if returns else "void ") + f"{name}({args})"
    else:
        typed = lang != "javascript"
        args = ", ".join(p + (": number" if typed else "") for p in names)
        signature = f"function {name}({args})"
        if typed:
            signature += ": number" if returns else ": void"
    return signature + " {"


def _render(lang, drawing):
    py = lang == "python"
    lines = [("#" if py else "//") + " 绘图"]
    if lang == "go":
        lines.append("package sketch")
    if lang == "java":
        lines.append("class Sketch {")
    prefix = "    " if lang == "java" else ""
    suffix = "" if py or lang == "go" else ";"

    def statement(expr):
        lines.append(prefix + "    " + expr + suffix)

    def bind(name, expr):
        if lang == "go":
            statement(f"{name} := {expr}")
        else:
            kind = {"python": "", "java": "int ", "c": "int ", "cpp": "int ",
                    "rust": "let "}.get(lang, "const ")
            statement(f"{kind}{name} = {expr}")

    def close():
        if not py:
            lines.append(prefix + "}")
        lines.append("")

    lines.append(prefix + _header(lang, "draw", "value", False))
    if py:
        statement("pass")
    close()
    for fn in (drawing.prior, drawing.shape):
        if fn is None:
            continue
        lines.append(prefix + _header(lang, fn.name, fn.params, True))
        for name, expr in fn.bindings:
            bind(name, expr)
        if fn.guard:
            if py:
                lines.extend([f"    if {fn.guard} < 0:", "        return 0"])
            else:
                cond = f"{fn.guard} < 0"
                if lang not in {"go", "rust"}:
                    cond = "(" + cond + ")"
                lines.extend([prefix + "    if " + cond + " {",
                              prefix + "        return 0" + suffix, prefix + "    }"])
        if lang == "rust" and not drawing.save:
            lines.append("    " + fn.result)
        else:
            statement("return " + fn.result)
        close()

    entry = _header(lang, "paint", drawing.inputs, False)
    lines.append(prefix + entry)
    arg = drawing.argument
    if drawing.save:
        bind("pixel", arg)
        arg = "pixel"
    statement(f"draw({arg})")
    close()
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    data = source.encode()
    start = data.rindex(b"draw(") + len(b"draw(")
    leaves = []
    if drawing.expected != _UNKNOWN:
        # Every numeric token in a regular recipe participates in the drawing.
        leaves = [list(m.span()) for m in re.finditer(rb"\b[0-9]+\b", data)]
        base = data.index(entry.encode())
        for name in drawing.inputs.split():
            pos = base + entry.index(name, entry.index("("))
            leaves.append([pos, pos + len(name)])
    return source, start, start + len(arg.encode()), sorted(leaves)


def cases() -> list[dict]:
    result = []
    for lang, ext in _EXTENSIONS.items():
        for split, drawings in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for drawing in drawings:
                source, start, end, leaves = _render(lang, drawing)
                result.append({
                    "id": f"{lang}-{split}-{drawing.family}", "source": source,
                    "file": f"Sketch.{ext}", "language": lang, "start": start, "end": end,
                    "family": drawing.family, "split": split,
                    "group": "protection" if drawing.expected == _UNKNOWN else "regular",
                    "expected": drawing.expected, "leaves": leaves,
                })
    return result
