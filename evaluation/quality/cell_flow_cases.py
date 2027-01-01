"""Hand-labelled drawing scratchpads. The classroom snippets are inert text."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Drawing(NamedTuple):
    family: str
    expected: str
    mask: int | None
    steps: tuple[str, ...]
    shown: str = "board[0]"


_CALIBRATION = (
    _Drawing("next-cell", "present", 1, ("board[1] = 0",)),
    _Drawing("old-copy", "present", 1, ("sample = board[0]", "board[0] = 0"), "sample"),
    _Drawing("blank", "absent", 0, ("board[0] = 0",)),
    _Drawing("shared-pad", "absent", 2, ("other = board", "other[0] = y")),
    _Drawing("moving-mark", "unknown", None, ("board[y] = z",)),
    _Drawing("borrowed-pad", "unknown", None, ("other = board", "lend(other)")),
)

_HELDOUT = (
    _Drawing("second-pad", "present", 1, ("other = [x, y, z]", "other[0] = y")),
    _Drawing("restored-tint", "present", 5,
             ("other = board", "board[0] = 0", "other[0] = x + z")),
    _Drawing("new-copy", "absent", 4, ("board[0] = z", "sample = board[0]"), "sample"),
    _Drawing("mixed-wash", "absent", 6, ("other = board", "other[0] = y + z")),
    _Drawing("moving-sample", "unknown", None, ("board[0] = board[z]",)),
    _Drawing("borrowed-color", "unknown", None, ("board[0] = tint(y)",)),
)


def _statement(lang, step):
    if lang == "python":
        return step
    name = step.partition(" = ")[0]
    if lang == "java":
        if name in ("board", "other"):
            step = "int[] " + step.replace("[x, y, z]", "new int[]{x, y, z}")
        elif name == "sample":
            step = "int " + step
    elif name in ("board", "other", "sample"):
        step = "const " + step
    return step + ";"


def _render(lang, drawing):
    py = lang == "python"
    indent = "    " if lang == "java" else ""
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    lines.append(indent + _header(lang, "exhibit", "color", False))
    lines.append("    pass" if py else indent + "}")
    lines.append("")
    lines.append(indent + _header(lang, "sketch", "x y z", False))
    for step in ("board = [x, y, z]", *drawing.steps):
        lines.append(indent + "    " + _statement(lang, step))
    call = f"exhibit({drawing.shown})"
    lines.append(indent + "    " + call + ("" if py else ";"))
    if not py:
        lines.append(indent + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "javascript", "typescript", "tsx", "arkts"):
        for split, drawings in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for drawing in drawings:
                source, start, end = _render(lang, drawing)
                rows.append({
                    "id": f"{lang}-{split}-redact-{drawing.family}",
                    "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                    "model": "redact", "split": split, "family": drawing.family,
                    "entry": "sketch", "inputMask": 1, "outputMask": 1,
                    "start": start, "end": end,
                    "group": "protection" if drawing.expected == "unknown" else "regular",
                    "expected": drawing.expected,
                    "dependencies": None if drawing.mask is None else [drawing.mask],
                })
    return rows
