"""Inert classroom drawings with hand-labelled choices and visible shades."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Choice(NamedTuple):
    family: str
    expected: str
    mask: int | None
    initial: int
    condition: str
    paint: str
    otherwise: int | None = None
    outer: str = ""
    entry: str = "sketch"


_CALIBRATION = (
    _Choice("sun", "present", 1, 1, "x > 0", "2"),
    _Choice("leaf", "present", 3, 3, "x < 0", "4", outer="y > 0"),
    _Choice("sky", "absent", 2, 5, "y < 0", "6"),
    _Choice("grass", "absent", 4, 7, "z > 0", "8", 9),
    _Choice("borrowed-brush", "unknown", None, 1, "brush(x) > 0", "3"),
    _Choice("unsigned-tile", "unknown", None, 2, "y > 0", "4", entry="draft"),
)

_HELDOUT = (
    _Choice("moon", "present", 1, 4, "x < 0", "5", 6),
    _Choice("petal", "present", 5, 7, "z > 0", "8", outer="x < 0"),
    _Choice("cloud", "absent", 6, 2, "y > 0", "3", outer="z < 0"),
    _Choice("pond", "absent", 4, 6, "z < 0", "7"),
    _Choice("borrowed-paint", "unknown", None, 3, "z > 0", "paint(x)"),
    _Choice("borrowed-stencil", "unknown", None, 4, "stencil(y) < 0", "5", outer="z > 0"),
)

# Written separately from the masks. Lexicographic (x, y, z) in {-1, +1}³.
OUTCOMES = {
    "sun":   (1, 1, 1, 1, 2, 2, 2, 2),
    "leaf":  (3, 3, 4, 4, 3, 3, 3, 3),
    "sky":   (6, 6, 5, 5, 6, 6, 5, 5),
    "grass": (9, 8, 9, 8, 9, 8, 9, 8),
    "moon":  (5, 5, 5, 5, 6, 6, 6, 6),
    "petal": (7, 8, 7, 8, 7, 7, 7, 7),
    "cloud": (2, 2, 3, 2, 2, 2, 3, 2),
    "pond":  (7, 6, 7, 6, 7, 6, 7, 6),
}


def _render(lang, choice):
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    if lang == "go":
        lines.append("package sketch")
    prefix = "    " if lang == "java" else ""
    suffix = "" if py or lang == "go" else ";"
    lines.append(prefix + _header(lang, "replyTile", "left center right", False))
    lines.append("    pass" if py else prefix + "}")
    lines.append("")
    lines.append(prefix + _header(lang, choice.entry, "x y z", False))
    body = prefix + "    "
    declaration = {
        "python": "shade =", "go": "shade :=", "rust": "let mut shade =",
        "java": "int shade =", "c": "int shade =", "cpp": "int shade =",
    }.get(lang, "let shade =")
    lines.append(f"{body}{declaration} {choice.initial}{suffix}")

    def branch(condition):
        if py:
            return f"if {condition}:"
        if lang in {"go", "rust"}:
            return f"if {condition} {{"
        return f"if ({condition}) {{"

    indent = body
    if choice.outer:
        lines.append(body + branch(choice.outer))
        indent += "    "
    lines.append(indent + branch(choice.condition))
    lines.append(f"{indent}    shade = {choice.paint}{suffix}")
    if choice.otherwise is not None:
        lines.append(indent + ("else:" if py else "} else {"))
        lines.append(f"{indent}    shade = {choice.otherwise}{suffix}")
    if not py:
        lines.append(indent + "}")
        if choice.outer:
            lines.append(body + "}")

    call = "replyTile(x, shade, z)"
    lines.append(body + call + suffix)
    if not py:
        lines.append(prefix + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, choices in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for choice in choices:
                source, start, end = _render(lang, choice)
                rows.append({
                    "id": f"{lang}-{split}-reply-{choice.family}",
                    "language": lang, "file": f"Sketch.{ext}", "source": source,
                    "model": "reply", "split": split, "family": choice.family,
                    "entry": "sketch", "inputMask": 1, "outputMask": 2,
                    "start": start, "end": end,
                    "group": "protection" if choice.mask is None else "regular",
                    "expected": choice.expected,
                    "dependencies": None if choice.mask is None else [choice.mask],
                })
    return rows
