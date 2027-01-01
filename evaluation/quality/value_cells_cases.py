"""Hand-labelled, inert classroom sketches for four value and copy conventions."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Drawing(NamedTuple):
    family: str
    expected: str
    mask: int | None
    steps: tuple[str, ...]
    shown: str = "a[0]"
    slice_pad: bool = False


_CALIBRATION = (
    _Drawing("separate-pad", "present", 1, ("copy", "b[0] = y")),
    _Drawing("early-sample", "present", 1, ("save", "a[0] = z"), "sample"),
    _Drawing("replace", "absent", 2, ("a[0] = a[1]",)),
    _Drawing("blank", "absent", 0, ("a[0] = 0",)),
    _Drawing("chosen-cell", "unknown", None, ("a[index] = z",)),
    _Drawing("chosen-color", "unknown", None, ("a[0] = a[index]",)),
)

_HELDOUT = (
    _Drawing("first-proof", "present", 1, ("copy", "a[0] = z"), "b[0]"),
    _Drawing("restore", "present", 1, ("a[2] = a[0]", "a[0] = y", "a[0] = a[2]")),
    _Drawing("late-sample", "absent", 4, ("a[0] = z", "save", "a[0] = x"), "sample"),
    _Drawing("second-proof", "absent", 2, ("copy", "b[0] = y"), "b[0]"),
    _Drawing("moving-proof", "unknown", None, ("copy", "b[index] = z"), "b[0]"),
    _Drawing("moving-copy", "unknown", None, ("copy", "a[0] = b[index]")),
)

# A slice assignment in Go shares the backing array. Keep the expected answers explicit.
_GO_SLICES = {
    "replace": _Drawing("shared-pad", "absent", 2, ("copy", "b[0] = y"), slice_pad=True),
    "restore": _Drawing("shared-restore", "present", 1,
                        ("a[0] = y", "copy", "b[0] = x"), slice_pad=True),
}


def _render(lang, drawing):
    lines = [f"// 绘画课 · {lang}"]
    if lang == "go":
        lines.append("package sketch")
        size = "" if drawing.slice_pad else "3"
        initial = f"a := [{size}]int{{x, y, z}}"
        copy, save, index = "b := a", "sample := a[0]", "y & 1"
    elif lang == "rust":
        initial = "let mut a = [x, y, z]"
        copy, save, index = "let mut b = a", "let sample = a[0]", "y as usize & 1"
    else:
        initial = "int a[3] = {x, y, z}"
        copy = "int b[3] = {a[0], a[1], a[2]}"
        save, index = "int sample = a[0]", "y & 1"
    lines.extend([_header(lang, "exhibit", "color", False), "}", "",
                  _header(lang, "sketch", "x y z", False)])
    call = f"exhibit({drawing.shown})"
    suffix = "" if lang == "go" else ";"
    for step in (initial, *drawing.steps, call):
        statement = {"copy": copy, "save": save}.get(step, step)
        lines.append("    " + statement.replace("[index]", f"[{index}]") + suffix)
    lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang in ("go", "rust", "c", "cpp"):
        for split, drawings in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for template in drawings:
                drawing = _GO_SLICES.get(template.family, template) if lang == "go" else template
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
