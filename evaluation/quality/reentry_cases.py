"""Inert drawing exercises. Each starred edge selects one ordinary call."""

from .helper_local_cases import _EXTENSIONS, _header


_LANGUAGES = "java javascript typescript tsx arkts python go rust".split()

# A row describes a function followed by its calls in source order.
_CALIBRATION = (
    ("stroke-return", "present", ("tick stroke", "stroke *tick")),
    ("tile-border", "present", ("tick tile", "tile border", "border *tile")),
    ("dot-chain", "absent", ("tick line", "line *dot", "dot")),
    ("detached-rings", "absent", ("tick", "ring arc", "arc *ring")),
    ("canvas-start", "unknown", ("canvas *fill", "fill")),
    ("ink-end", "unknown", ("tick *ink",)),
)

_HELDOUT = (
    ("frame-corner", "present", ("corner *frame", "edge corner", "frame edge", "tick frame")),
    ("shared-outline", "present", ("tick trace panel", "panel trace", "trace *panel")),
    ("parallel-dabs", "absent", ("tick dab spray", "spray *dab", "dab")),
    ("loop-exit", "absent", ("tick brush", "brush shade *mark", "shade brush", "mark")),
    ("wheel-start", "unknown", ("wheel spoke", "spoke *wheel")),
    ("grid-end", "unknown", ("tick grid", "grid row", "row *pixel")),
)


def _render(lang, recipe):
    py = lang == "python"
    java = lang == "java"
    bare = lang in ("go", "rust")
    prefix = "    " if java else ""
    suffix = "" if py or lang == "go" else ";"
    lines = [("#" if py else "//") + f" 绘图 · {lang}"]
    if java:
        lines.append("class Sketch {")
    if lang == "go":
        lines.append("package sketch")

    selection = None
    for definition in recipe:
        name, *calls = definition.split()
        lines.append(prefix + _header(lang, name, "v", False))
        if calls:
            guard = "if v > 0:" if py else "if v > 0 {" if bare else "if (v > 0) {"
            lines.append(prefix + "    " + guard)
            indent = prefix + "        "
            for target in calls:
                expr = target.removeprefix("*") + "(v - 1)"
                if target.startswith("*"):
                    if selection is not None:
                        raise ValueError("multiple selected calls")
                    start = len(("\n".join(lines) + "\n" + indent).encode())
                    selection = start, start + len(expr.encode())
                lines.append(indent + expr + suffix)
            if not py:
                lines.append(prefix + "    }")
        elif py:
            lines.append("    pass")
        if not py:
            lines.append(prefix + "}")
        lines.append("")
    if java:
        lines.append("}")
    if selection is None:
        raise ValueError("missing selected call")
    return "\n".join(lines) + "\n", *selection


def cases() -> list[dict]:
    result = []
    for lang in _LANGUAGES:
        for split, recipes in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for family, expected, recipe in recipes:
                source, start, end = _render(lang, recipe)
                result.append({
                    "id": f"reentry-{lang}-{split}-{family}", "file": f"Sketch.{_EXTENSIONS[lang]}",
                    "language": lang, "source": source, "model": "reentry", "split": split,
                    "family": family, "start": start, "end": end,
                    "group": "protection" if expected == "unknown" else "regular",
                    "expected": expected,
                })
    return result
