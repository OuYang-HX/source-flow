"""Inert drawing cards with successive conditional writes and hand-filled tables."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Card(NamedTuple):
    family: str
    expected: str
    observations: str | None
    initial: str
    # Each tuple gives a tested input, the true write, and optionally the false write.
    branches: tuple[tuple[str, ...], ...]
    guard: str = ""


_CALIBRATION = {
    "signal": (
        _Card("raised-flag", "changes", "00221122", "0", (("x", "1"), ("y", "2"))),
        _Card("side-mark", "changes", "23032313", "0", (("y", "x", "2"), ("z", "3"))),
        _Card("restored-wash", "stable", "01010101", "z", (("x", "1"), ("x", "z"))),
        _Card("open-wash", "stable", "02120212", "0", (("y", "1"), ("z", "2"))),
        _Card("moving-flag", "unknown", None, "0", (("x", "2"), ("z", "3")), "y"),
        _Card("borrowed-flag", "unknown", None, "1", (("x", "0"), ("y", "3")), "lend"),
    ),
    "edition": (
        _Card("brush-lift", "changes", "12123232", "1", (("x", "3"), ("z", "2"))),
        _Card("brush-tap", "changes", "01330233", "0", (("z", "x + 1", "y"), ("y", "3"))),
        _Card("matched-tap", "stable", "01120112", "0",
              (("y", "1 + z", "z"), ("x", "z + y"))),
        _Card("shared-tap", "stable", "12001200", "1", (("z", "2"), ("y", "0"))),
        _Card("moving-brush", "unknown", None, "2", (("y", "3"), ("x", "1")), "z"),
        _Card("borrowed-brush", "unknown", None, "0", (("z", "x"), ("x", "2")), "lend"),
    ),
}

_HELDOUT = {
    "signal": (
        _Card("three-banners", "changes", "14342434", "1",
              (("x", "2"), ("y", "3"), ("z", "4"))),
        _Card("swapped-banner", "changes", "01220022", "0",
              (("x", "y", "z"), ("y", "2"))),
        _Card("reset-banner", "stable", "00330033", "0",
              (("x", "2"), ("y", "3"), ("x", "y * 3"))),
        _Card("public-banner", "stable", "03110311", "z",
              (("y", "2"), ("z", "3"), ("y", "1"))),
        _Card("moving-banner", "unknown", None, "1",
              (("z", "2"), ("x", "3"), ("y", "4")), "x"),
        _Card("borrowed-banner", "unknown", None, "0",
              (("x", "y", "z"), ("z", "1")), "lend"),
    ),
    "edition": (
        _Card("middle-stroke", "changes", "03132323", "0",
              (("y", "1"), ("x", "2"), ("z", "3"))),
        _Card("short-stroke", "changes", "20002100", "1",
              (("z", "x", "2"), ("y", "0"))),
        _Card("matched-stroke", "stable", "02020202", "0",
              (("x", "1"), ("z", "2"), ("x", "2 * z"))),
        _Card("common-stroke", "stable", "01330133", "0",
              (("y", "2"), ("z", "1"), ("y", "3"))),
        _Card("moving-stroke", "unknown", None, "0",
              (("y", "x"), ("z", "1"), ("x", "3")), "y"),
        _Card("borrowed-stroke", "unknown", None, "2",
              (("z", "1", "x"), ("y", "2")), "lend"),
    ),
}


def _render(lang, card):
    py, go, rust = lang == "python", lang == "go", lang == "rust"
    prefix = "    " if lang == "java" else ""
    indent = prefix + "    "
    suffix = "" if py or go else ";"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    if go:
        lines.append("package sketch")
    lines.extend([prefix + _header(lang, "showMotion", "action", False),
                  "    pass" if py else prefix + "}", "",
                  prefix + _header(lang, "sketch", "x y z", False)])
    values = card.initial + ", 0"
    if lang == "java":
        initial = "int[] a = new int[]{" + values + "}"
    elif lang in ("c", "cpp"):
        initial = "int a[2] = {" + values + "}"
    elif rust:
        initial = f"let mut a: [i32; 2] = [{values}]"
    elif go:
        initial = "a := []int{" + values + "}"
    else:
        initial = ("" if py else "const ") + f"a = [{values}]"
    lines.append(indent + initial + suffix)
    for i, (test, yes, *no) in enumerate(card.branches):
        condition = f"{test} > 0"
        if py:
            header = f"if {condition}:"
        elif go or rust:
            header = f"if {condition} {{"
        else:
            header = f"if ({condition}) {{"
        lines.append(indent + header)
        index = "0"
        if i == len(card.branches) - 1 and card.guard in ("x", "y", "z"):
            index = card.guard + (" as usize" if rust else "")
        lines.append(indent + f"    a[{index}] = {yes}" + suffix)
        if no:
            lines.append(indent + ("else:" if py else "} else {"))
            lines.append(indent + f"    a[0] = {no[0]}" + suffix)
        if not py:
            lines.append(indent + "}")
    if card.guard == "lend":
        lines.append(indent + "a[0] = lend(a[0])" + suffix)
    call = "showMotion(a[0])"
    lines.append(indent + call + suffix)
    if not py:
        lines.append(prefix + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    source, start, end = _render(lang, card)
                    table = None if card.observations is None else [[int(n)] for n in card.observations]
                    rows.append({
                        "id": f"indexed-{lang}-{split}-{model}-{card.family}",
                        "language": lang, "file": f"Sketch.{ext}", "source": source,
                        "model": model, "storage": "indexed", "split": split,
                        "family": card.family, "entry": "sketch", "inputMask": 1,
                        "outputMask": 1, "start": start, "end": end,
                        "group": "protection" if card.expected == "unknown" else "regular",
                        "expected": card.expected, "table": table,
                    })
    return rows
