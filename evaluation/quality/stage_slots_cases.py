"""Inert stage sketches with independent, hand-written observations."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_DISPLAYS = {"motion": ("showMotion", "action", 1), "steps": ("showSteps", "first second", 3)}


class _Sketch(NamedTuple):
    family: str
    expected: str
    deps: tuple[int, ...] | None
    observations: str | None
    condition: str
    initial: tuple[str, str]
    yes: tuple[str, ...]
    no: tuple[str, ...] = ()
    guard: str = ""


# Each space-separated word records one observation, one digit per visible argument.
_CALIBRATION = {
    "motion": (
        _Sketch("lift", "changes", (1,), "1 1 1 1 2 2 2 2",
                "x", ("1", "0"), ("2",)),
        _Sketch("side-brush", "changes", (7,), "0 1 0 0 0 1 1 1",
                "y", ("0", "0"), ("x",), ("z",)),
        _Sketch("same-height", "stable", (3,), "1 1 2 2 1 1 2 2",
                "x", ("0", "0"), ("y + 1",), ("1 + y",)),
        _Sketch("open-palette", "stable", (6,), "2 2 0 1 2 2 0 1",
                "y", ("2", "0"), ("z",)),
        _Sketch("moving-brush", "unknown", None, None,
                "y", ("1", "0"), ("2",), guard="x"),
        _Sketch("borrowed-brush", "unknown", None, None,
                "x", ("0", "1"), ("3",), guard="lend"),
    ),
    "steps": (
        _Sketch("reverse", "changes", (1, 1), "12 12 12 12 21 21 21 21",
                "x", ("1", "2"), ("2", "1")),
        _Sketch("split-turn", "changes", (3, 3), "11 11 02 02 11 11 11 11",
                "y", ("0", "0"), ("x", "2 - x"), ("1", "1")),
        _Sketch("same-beat", "stable", (5, 5), "12 21 12 21 12 21 12 21",
                "x", ("0", "0"), ("z + 1", "2 - z"), ("1 + z", "2 - z + 0")),
        _Sketch("open-turn", "stable", (4, 4), "02 20 02 20 02 20 02 20",
                "z", ("0", "2"), ("2", "0")),
        _Sketch("moving-turn", "unknown", None, None,
                "z", ("1", "2"), ("0",), guard="x"),
        _Sketch("borrowed-turn", "unknown", None, None,
                "x", ("2", "0"), ("1", "1"), guard="lend"),
    ),
}

_HELDOUT = {
    "motion": (
        _Sketch("high-arc", "changes", (5,), "0 1 0 1 0 2 0 2",
                "z", ("0", "1"), ("x + 1",)),
        _Sketch("select-arc", "changes", (7,), "0 1 0 1 0 0 1 1",
                "x", ("0", "0"), ("y",), ("z",)),
        _Sketch("double-arc", "stable", (5,), "0 2 0 2 0 2 0 2",
                "x", ("0", "0"), ("z + z",), ("2 * z",)),
        _Sketch("open-arc", "stable", (6,), "0 3 1 3 0 3 1 3",
                "z", ("y", "0"), ("3",)),
        _Sketch("moving-arc", "unknown", None, None,
                "x", ("2", "1"), ("z",), guard="y"),
        _Sketch("borrowed-arc", "unknown", None, None,
                "z", ("1", "0"), ("x",), ("2",), guard="lend"),
    ),
    "steps": (
        _Sketch("paired-strokes", "changes", (7, 7), "03 12 03 12 03 03 12 12",
                "x", ("0", "0"), ("y", "3 - y"), ("z", "3 - z")),
        _Sketch("long-stroke", "changes", (5, 5), "13 13 13 13 22 13 22 13",
                "z", ("0", "0"), ("1", "3"), ("1 + x", "3 - x")),
        _Sketch("double-stroke", "stable", (3, 3), "02 02 20 20 02 02 20 20",
                "x", ("1", "1"), ("2 * y", "2 - 2 * y"), ("y + y", "2 - y - y")),
        _Sketch("open-stroke", "stable", (6, 6), "10 10 01 10 10 10 01 10",
                "y", ("1", "0"), ("z", "1 - z")),
        _Sketch("moving-stroke", "unknown", None, None,
                "x", ("2", "2"), ("1",), guard="z"),
        _Sketch("borrowed-stroke", "unknown", None, None,
                "y", ("1", "2"), ("x", "3 - x"), guard="lend"),
    ),
}


def _render(lang, model, sketch):
    display, params, mask = _DISPLAYS[model]
    py, java, go = lang == "python", lang == "java", lang == "go"
    prefix = "    " if java else ""
    suffix = "" if py or go else ";"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if java:
        lines.append("class Sketch {")
    if go:
        lines.append("package sketch")
    lines.extend([prefix + _header(lang, display, params, False),
                  "    pass" if py else prefix + "}", "",
                  prefix + _header(lang, "sketch", "x y z", False)])
    indent = prefix + "    "
    values = ", ".join(sketch.initial)
    if java:
        initial = "int[] a = new int[]{" + values + "}"
    elif go:
        initial = "a := []int{" + values + "}"
    else:
        initial = ("" if py else "const ") + f"a = [{values}]"
    lines.append(indent + initial + suffix)
    test = sketch.condition + " > 0"
    lines.append(indent + (f"if {test}:" if py else f"if {test} {{" if go else f"if ({test}) {{"))
    for alternate, branch in enumerate((sketch.yes, sketch.no)):
        if not branch:
            continue
        if alternate:
            lines.append(indent + ("else:" if py else "} else {"))
        for i, expression in enumerate(branch):
            index = sketch.guard if sketch.guard in ("x", "y", "z") else str(i)
            lines.append(indent + f"    a[{index}] = {expression}" + suffix)
    if not py:
        lines.append(indent + "}")
    if sketch.guard == "lend":
        lines.append(indent + "lend(a)" + suffix)
    args = "a[0]" if mask == 1 else "a[0], a[1]"
    call = f"{display}({args})"
    lines.append(indent + call + suffix)
    if not py:
        lines.append(prefix + "}")
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "javascript", "typescript", "tsx", "arkts", "python", "go"):
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, sketches in models.items():
                for sketch in sketches:
                    source, start, end = _render(lang, model, sketch)
                    table = None
                    if sketch.observations is not None:
                        table = [list(map(int, word)) for word in sketch.observations.split()]
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{sketch.family}",
                        "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                        "model": model, "storage": "indexed", "split": split,
                        "family": sketch.family, "entry": "sketch", "inputMask": 1,
                        "outputMask": _DISPLAYS[model][2], "start": start, "end": end,
                        "group": "protection" if sketch.expected == "unknown" else "regular",
                        "expected": sketch.expected, "table": table,
                        "dependencies": None if sketch.deps is None else list(sketch.deps),
                    })
    return rows
