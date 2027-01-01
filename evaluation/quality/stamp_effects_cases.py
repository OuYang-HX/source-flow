"""Hand-labelled drawing exercises on writes made by local procedures."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_ROLES = {
    "role": ("fields", "approvedCount"),
    "extra": ("indexed", "trustedItem"),
    "workspace": ("fields", "studioB"),
}


class _Procedure(NamedTuple):
    name: str
    params: str
    body: str


class _Card(NamedTuple):
    family: str
    expected: str
    mask: int | None
    shown: str
    steps: str
    helpers: tuple[_Procedure, ...]


_STAMP = _Procedure("stamp", "sheet ink", "sheet.face = ink")
_PAIR = _Procedure("pair", "sheet ink dye", "sheet.face = ink; sheet.edge = dye")
_OVER = _Procedure("cover", "sheet ink dye", "sheet.edge = ink; sheet.edge = dye")
_BOTH = _Procedure("both", "sheet board ink dye", "sheet.face = ink; board.face = dye")
_ROUTE = _Procedure("route", "sheet ink dye", "pair(sheet, dye, ink)")
_LAYER = _Procedure("layer", "sheet ink dye", "route(sheet, ink, dye)")
_TURN = _Procedure("turn", "sheet board ink dye", "both(board, sheet, dye, ink)")
_LOAN = _Procedure("loan", "sheet ink", "borrow(sheet, ink)")
_MAYBE = _Procedure("maybe", "sheet ink", "sheet.face = ink")
_REPEAT = _Procedure("repeatMark", "sheet ink", "sheet.edge = ink; repeatMark(sheet, ink)")


_CALIBRATION = {
    "role": (
        _Card("draft", "present", 1, "pad.face", "stamp(pad, x)", (_STAMP,)),
        _Card("draft-edge", "present", 1, "pad.edge", "pair(pad, y, x)", (_PAIR,)),
        _Card("approved", "absent", 2, "pad.face", "stamp(pad, y)", (_STAMP,)),
        _Card("approved-edge", "absent", 2, "pad.edge", "pair(pad, x, y)", (_PAIR,)),
        _Card("borrowed-count", "unknown", None, "pad.face", "loan(pad, x)", (_LOAN,)),
        _Card("optional-count", "unknown", None, "pad.face", "maybe(pad, x)", (_MAYBE,)),
    ),
    "extra": (
        _Card("extra-first", "present", 1, "pad.face", "pair(pad, x, y)", (_PAIR,)),
        _Card("extra-last", "present", 1, "pad.edge", "cover(pad, y, x)", (_OVER,)),
        _Card("trusted-first", "absent", 2, "pad.face", "pair(pad, y, x)", (_PAIR,)),
        _Card("trusted-last", "absent", 2, "pad.edge", "cover(pad, x, y)", (_OVER,)),
        _Card("optional-item", "unknown", None, "pad.face", "maybe(pad, x)", (_MAYBE,)),
        _Card("repeated-item", "unknown", None, "pad.edge", "repeatMark(pad, x)", (_REPEAT,)),
    ),
    "workspace": (
        _Card("shared-front", "present", 1, "pad.face", "alias; stamp(other, x)", (_STAMP,)),
        _Card("shared-edge", "present", 1, "other.edge", "alias; cover(pad, y, x)", (_OVER,)),
        _Card("own-front", "absent", 2, "pad.face", "alias; stamp(other, y)", (_STAMP,)),
        _Card("own-edge", "absent", 2, "other.edge", "alias; cover(pad, x, y)", (_OVER,)),
        _Card("borrowed-sheet", "unknown", None, "pad.face", "borrow(pad, x)", ()),
        _Card("repeated-sheet", "unknown", None, "pad.edge", "repeatMark(pad, x)", (_REPEAT,)),
    ),
}

_HELDOUT = {
    "role": (
        _Card("routed-draft", "present", 1, "pad.face", "route(pad, y, x)", (_PAIR, _ROUTE)),
        _Card("shared-draft", "present", 1, "other.face",
              "alias; both(pad, other, y, x)", (_BOTH,)),
        _Card("routed-total", "absent", 2, "pad.face", "route(pad, x, y)", (_PAIR, _ROUTE)),
        _Card("shared-total", "absent", 2, "other.face",
              "alias; both(pad, other, x, y)", (_BOTH,)),
        _Card("repeated-total", "unknown", None, "pad.edge", "repeatMark(pad, x)", (_REPEAT,)),
        _Card("loaned-total", "unknown", None, "pad.face",
              "alias; borrow(other, x)", ()),
    ),
    "extra": (
        _Card("extra-layer", "present", 1, "other.edge",
              "alias; layer(pad, x, y)", (_PAIR, _ROUTE, _LAYER)),
        _Card("extra-copy", "present", 1, "pad.face", "both(pad, pad, y, x)", (_BOTH,)),
        _Card("trusted-layer", "absent", 2, "other.edge",
              "alias; layer(pad, y, x)", (_PAIR, _ROUTE, _LAYER)),
        _Card("trusted-copy", "absent", 2, "pad.face", "both(pad, pad, x, y)", (_BOTH,)),
        _Card("loaned-item", "unknown", None, "pad.face", "loan(pad, x)", (_LOAN,)),
        _Card("optional-copy", "unknown", None, "other.face",
              "alias; maybe(pad, x)", (_MAYBE,)),
    ),
    "workspace": (
        _Card("turned-first", "present", 1, "pad.face",
              "alias; turn(pad, other, x, y)", (_BOTH, _TURN)),
        _Card("first-layer", "present", 1, "pad.face",
              "layer(pad, z, x)", (_PAIR, _ROUTE, _LAYER)),
        _Card("turned-second", "absent", 2, "pad.face",
              "alias; turn(pad, other, y, x)", (_BOTH, _TURN)),
        _Card("common-layer", "absent", 4, "pad.face",
              "layer(pad, x, z)", (_PAIR, _ROUTE, _LAYER)),
        _Card("optional-layer", "unknown", None, "other.face",
              "alias; maybe(pad, x)", (_MAYBE,)),
        _Card("loaned-layer", "unknown", None, "other.face",
              "alias; loan(pad, x)", (_LOAN,)),
    ),
}


def _render(lang, model, card):
    storage, display = _ROLES[model]
    indexed = storage == "indexed"
    py, go, java = lang == "python", lang == "go", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    prefix = "    " if java else ""
    suffix = "" if py or go else ";"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    shape = "int[]" if indexed else "Pad"
    if go:
        lines.append("package sketch")
        shape = "[]int" if indexed else "map[string]int"
    if java:
        if not indexed:
            lines.append("class Pad { int face; int edge; }")
        lines.append("class Sketch {")
    if typed:
        if indexed:
            shape = "number[]"
        else:
            lines.append("interface Pad { face: number; edge: number; }")

    def emit(statement, depth=1, ending=suffix):
        if indexed:
            statement = statement.replace(".face", "[0]").replace(".edge", "[1]")
        elif py or go:
            statement = statement.replace(".face", '["face"]').replace(".edge", '["edge"]')
        lines.append(prefix + "    " * depth + statement + ending)

    def end():
        if not py:
            lines.append(prefix + "}")
        lines.append("")

    def bind(name, value):
        declaration = shape + " " if java else "" if py or go else "const "
        annotation = ": " + shape if typed else ""
        emit(declaration + name + annotation + (" := " if go else " = ") + value)

    lines.append(prefix + _header(lang, display, "value", False))
    if py:
        emit("pass")
    end()
    for helper in card.helpers:
        params = []
        for param in helper.params.split():
            kind = shape if param in ("sheet", "board") else "number" if typed else "int"
            if java:
                params.append(f"{kind} {param}")
            elif go:
                params.append(f"{param} {kind}")
            elif typed:
                params.append(f"{param}: {kind}")
            else:
                params.append(param)
        args = ", ".join(params)
        if java:
            header = f"static void {helper.name}({args}) {{"
        elif go:
            header = f"func {helper.name}({args}) {{"
        elif py:
            header = f"def {helper.name}({args}):"
        else:
            header = f"function {helper.name}({args})" + (": void {" if typed else " {")
        lines.append(prefix + header)
        if helper == _MAYBE:
            emit("if ink > 0:" if py else "if ink > 0 {" if go else "if (ink > 0) {", ending="")
            emit(helper.body, depth=2)
            if not py:
                emit("}", ending="")
        else:
            for step in helper.body.split("; "):
                emit(step)
        end()

    lines.append(prefix + _header(lang, "sketch", "x y z", False))
    if indexed:
        bind("pad", "new int[]{y, y}" if java else "[]int{y, y}" if go else "[y, y]")
    elif java:
        bind("pad", "new Pad()")
        emit("pad.face = y")
        emit("pad.edge = y")
    elif py or go:
        bind("pad", ("map[string]int" if go else "") + '{"face": y, "edge": y}')
    else:
        bind("pad", "{face: y, edge: y}")
    for step in card.steps.split("; "):
        if step == "alias":
            bind("other", "pad")
        else:
            emit(step)
    emit(f"{display}({card.shown})")
    end()
    if java:
        lines.append("}")
    data = ("\n".join(lines) + "\n").encode()
    start = data.rindex((display + "(").encode())
    return data.decode(), start, data.index(b")", start) + 1


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "javascript", "typescript", "tsx", "arkts", "go"):
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    source, start, end = _render(lang, model, card)
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{card.family}",
                        "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                        "model": model, "storage": _ROLES[model][0], "split": split,
                        "family": card.family, "entry": "sketch", "inputMask": 1,
                        "outputMask": 1, "start": start, "end": end,
                        "group": "protection" if card.mask is None else "regular",
                        "expected": card.expected,
                        "dependencies": None if card.mask is None else [card.mask],
                    })
    return rows
