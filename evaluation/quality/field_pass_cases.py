"""Inert classroom exercises. All dependency labels are hand-written."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_ROLES = {"error": ("indexed", "showError"), "card": ("fields", "publicCard")}


class _Exercise(NamedTuple):
    family: str
    expected: str
    mask: int | None
    shown: str
    steps: tuple[str, ...] = ()
    argument: str = "pad"
    relay: bool = False
    sample: str = ""
    guard: str = ""


_CALIBRATION = {
    "error": (
        _Exercise("first-number", "present", 1, "item[0]"),
        _Exercise("copied-number", "present", 1, "item[2]", ("pad[2] = pad[0]",)),
        _Exercise("second-number", "absent", 2, "item[1]"),
        _Exercise("cleared-number", "absent", 0, "item[0]", ("pad[0] = 0",)),
        _Exercise("uncertain-clear", "unknown", None, "item[0]", guard="reader"),
        _Exercise("loan-before-report", "unknown", None, "item[0]", guard="loan"),
    ),
    "card": (
        _Exercise("badge-sample", "present", 1, "sample", sample="item.badge"),
        _Exercise("paint-total", "present", 3, "item.badge + item.paint"),
        _Exercise("public-total", "absent", 6, "item.paint + item.rank"),
        _Exercise("rank-sample", "absent", 4, "sample", sample="item.rank"),
        _Exercise("uncertain-badge", "unknown", None, "item.badge + item.rank", guard="reader"),
        _Exercise("loan-before-copy", "unknown", None, "sample", sample="item.badge", guard="loan"),
    ),
}

_HELDOUT = {
    "error": (
        _Exercise("wrong-slot", "present", 1, "item[0]", ("alias", "other[1] = 0"), relay=True),
        _Exercise("shifted-number", "present", 1, "sample", ("alias", "pad[1] = x"),
                  argument="other", sample="item[1]"),
        _Exercise("fixed-slot", "absent", 4, "item[0]", ("alias", "other[0] = z"), relay=True),
        _Exercise("last-number", "absent", 2, "sample", ("pad[2] = y",), sample="item[2]"),
        _Exercise("uncertain-shift", "unknown", None, "item[1]", relay=True, guard="reader"),
        _Exercise("loan-before-relay", "unknown", None, "item[1]", relay=True, guard="loan"),
    ),
    "card": (
        _Exercise("badge-in-paint", "present", 5, "item.paint + item.rank",
                  ("alias", "other.paint = x")),
        _Exercise("forwarded-badge", "present", 3, "sample + item.paint",
                  ("pad.rank = x",), relay=True, sample="item.rank"),
        _Exercise("replaced-badge", "absent", 6, "item.badge + item.paint",
                  ("alias", "pad.badge = z"), argument="other"),
        _Exercise("forwarded-rank", "absent", 4, "sample", ("pad.paint = z",),
                  relay=True, sample="item.paint"),
        _Exercise("uncertain-paint", "unknown", None, "item.paint + item.rank",
                  relay=True, guard="reader"),
        _Exercise("loan-before-total", "unknown", None, "sample + item.rank",
                  relay=True, sample="item.paint", guard="loan"),
    ),
}


def _render(lang, model, split, exercise):
    indexed = model == "error"
    display = _ROLES[model][1]
    py, go, java = lang == "python", lang == "go", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    prefix = "    " if java else ""
    suffix = "" if py or go else ";"
    kind = "int[]" if indexed else "Pad"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if go:
        lines.append("package sketch")
    if java:
        if not indexed:
            lines.append("class Pad { int badge; int paint; int rank; }")
        lines.append("class Sketch {")
    if typed and not indexed:
        lines.append("interface Pad { badge: number; paint: number; rank: number; }")

    def begin(name, param):
        if java:
            header = f"static void {name}({kind} {param}) {{"
        elif go:
            shape = "[]int" if indexed else "map[string]int"
            header = f"func {name}({param} {shape}) {{"
        elif typed:
            shape = "number[]" if indexed else "Pad"
            header = f"function {name}({param}: {shape}): void {{"
        else:
            header = _header(lang, name, param, False)
        lines.append(prefix + header)

    def end():
        if not py:
            lines.append(prefix + "}")
        lines.append("")

    def emit(statement, depth=1, ending=suffix):
        if not indexed and (py or go):
            for key in ("badge", "paint", "rank"):
                statement = statement.replace("." + key, f'["{key}"]')
        lines.append(prefix + "    " * depth + statement + ending)

    def bind(name, value):
        if java:
            declaration = ("int" if name == "sample" else kind) + " "
        else:
            declaration = "" if py or go else "const "
        emit(declaration + name + (" := " if go else " = ") + value)

    def change(param):
        first, second, last = (("[0]", "[1]", "[2]") if indexed
                               else (".badge", ".paint", ".rank"))
        dest, src = (first, second) if split == "calibration" else (second, first)
        test = param + last + " > 0"
        emit(f"if {test}:" if py else f"if {test} {{" if go else f"if ({test}) {{", ending="")
        emit(f"{param}{dest} = {param}{src}", depth=2)
        if not py:
            emit("}", ending="")

    lines.append(prefix + _header(lang, display, "value", False))
    if py:
        emit("pass")
    end()
    if exercise.guard == "loan":
        begin("lend", "sheet")
        change("sheet")
        end()
    begin("report", "item")
    if exercise.guard == "reader":
        change("item")
    if exercise.sample:
        bind("sample", exercise.sample)
    emit(f"{display}({exercise.shown})")
    end()
    if exercise.relay:
        begin("forward", "sheet")
        emit("report(sheet)")
        end()
    lines.append(prefix + _header(lang, "sketch", "x y z", False))
    if indexed:
        bind("pad", "new int[]{x, y, z}" if java else "[]int{x, y, z}" if go else "[x, y, z]")
    elif java:
        bind("pad", "new Pad()")
        for key, value in zip(("badge", "paint", "rank"), "xyz"):
            emit(f"pad.{key} = {value}")
    elif py or go:
        bind("pad", ("map[string]int" if go else "") + '{"badge": x, "paint": y, "rank": z}')
    else:
        bind("pad", "{badge: x, paint: y, rank: z}")
    for step in exercise.steps:
        if step == "alias":
            bind("other", "pad")
        else:
            emit(step)
    if exercise.guard == "loan":
        emit("lend(pad)")
    route = "forward" if exercise.relay else "report"
    emit(f"{route}({exercise.argument})")
    end()
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    data = source.encode()
    start = data.rindex((display + "(").encode())
    return source, start, data.index(b")", start) + 1


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "javascript", "typescript", "tsx", "arkts", "go"):
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, exercises in models.items():
                for exercise in exercises:
                    source, start, end = _render(lang, model, split, exercise)
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{exercise.family}",
                        "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                        "model": model, "storage": _ROLES[model][0], "split": split,
                        "family": exercise.family, "entry": "sketch", "inputMask": 1,
                        "outputMask": 1, "start": start, "end": end,
                        "group": "protection" if exercise.expected == "unknown" else "regular",
                        "expected": exercise.expected,
                        "dependencies": None if exercise.mask is None else [exercise.mask],
                    })
    return rows
