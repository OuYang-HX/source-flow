"""Hand-labelled classroom drawing calls. Treat all snippets as inert text."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_LESSONS = {"card": ("showCard", 1, 5), "journal": ("noteColor", 6, 2)}


class _Drawing(NamedTuple):
    family: str
    expected: str
    dependencies: tuple[int, ...] | None
    args: str
    bindings: tuple[tuple[str, str], ...] = ()
    helper: str = ""
    route: str = "direct"


_CALIBRATION = {
    "card": (
        _Drawing("portrait", "present", (1, 4), "x, y, z"),
        _Drawing("tinted-edge", "present", (2, 5), "y, z, edge",
                 (("tint", "x"), ("edge", "tint + z"))),
        _Drawing("hidden-center", "absent", (4, 2), "z, x, y"),
        _Drawing("plain-border", "absent", (0, 6), "8, x, y + z"),
        _Drawing("borrowed-ink", "unknown", None, "ink(x), y, z"),
        _Drawing("unsigned-card", "unknown", None, "z, y, x", route="missing"),
    ),
    "journal": (
        _Drawing("color-line", "present", (2,), "x, y, z"),
        _Drawing("mixed-wash", "present", (5,), "y, wash, x",
                 (("base", "z"), ("wash", "base + x"))),
        _Drawing("margin-dots", "absent", (1,), "y, x, z"),
        _Drawing("fixed-swatch", "absent", (0,), "y + z, 4, x"),
        _Drawing("borrowed-dye", "unknown", None, "x, dye(y), z"),
        _Drawing("unsigned-page", "unknown", None, "y, z, x", route="missing"),
    ),
}

_HELDOUT = {
    "card": (
        _Drawing("paired-shades", "present", (3, 4), "shade(y, x), x, z", helper="a + b"),
        _Drawing("mounted-frame", "present", (6, 1), "u + v, v, w", route="two"),
        _Drawing("unused-tint", "absent", (2, 0), "shade(x, y), x, 7", helper="b"),
        _Drawing("rotated-frame", "absent", (4, 2), "u, v, w", route="one"),
        _Drawing("borrowed-rim", "unknown", None, "y, z, rim", (("rim", "paint(x)"),)),
        _Drawing("neighbor-card", "unknown", None, "u, v, 5", route="other"),
    ),
    "journal": (
        _Drawing("two-pigments", "present", (6,), "x, shade(z, y), y", helper="a + b"),
        _Drawing("turned-page", "present", (4,), "v, u, w", route="one"),
        _Drawing("unused-dye", "absent", (1,), "y, shade(x, z), z", helper="a"),
        _Drawing("mounted-page", "absent", (1,), "u, w + 2, v", route="two"),
        _Drawing("borrowed-tone", "unknown", None, "x, tone, y", (("tone", "mix(z)"),)),
        _Drawing("neighbor-page", "unknown", None, "4, v, w", route="other"),
    ),
}


def _render(lang, destination, drawing):
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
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

    function(destination, "red green blue")
    if drawing.helper:
        function("shade", "a b", "return " + drawing.helper, returns=True)
    call = f"{destination}({drawing.args})"
    if drawing.route in {"direct", "missing"}:
        name = "sketch" if drawing.route == "direct" else "draft"
        function(name, "x y z", call, drawing.bindings)
    else:
        function("mount", "u v w", call, drawing.bindings)
        if drawing.route == "one":
            function("sketch", "x y z", "mount(z, x, y)")
        elif drawing.route == "two":
            function("layer", "p q r", "mount(r, p, q)")
            function("sketch", "x y z", "layer(z, x, y)")
        elif drawing.route == "other":
            function("sketch", "x y z")
        else:
            raise ValueError(drawing.route)
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, drawings in models.items():
                destination, inputs, outputs = _LESSONS[model]
                for drawing in drawings:
                    source, start, end = _render(lang, destination, drawing)
                    deps = drawing.dependencies
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{drawing.family}",
                        "language": lang, "file": f"Sketch.{ext}", "source": source,
                        "model": model, "split": split, "family": drawing.family,
                        "entry": "sketch", "inputMask": inputs, "outputMask": outputs,
                        "start": start, "end": end,
                        "group": "protection" if drawing.expected == "unknown" else "regular",
                        "expected": drawing.expected,
                        "dependencies": None if deps is None else list(deps),
                    })
    return rows
