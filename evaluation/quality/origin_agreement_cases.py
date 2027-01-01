"""Inert drawing exercises with hand-labelled agreement of written origins.

Only copies, grouping and parameter substitution disappear. A closed ordered
tree retains its literal spellings and operators, even at equal numeric values.
"""

from textwrap import indent
from typing import NamedTuple

from .input_choice_cases import _DIALECTS, _function


class _Sketch(NamedTuple):
    family: str
    keep: bool
    argument: str
    params: str = ""
    bindings: tuple[tuple[str, str], ...] = ()
    update: str = ""
    calls: tuple[str, ...] = ()
    helper: str = ""
    guard: bool = False


_CALIBRATION = (
    _Sketch("petal", False, "ink", "light", (("ink", "7"),), "(7)"),
    _Sketch("leaf", True, "ink", "light", (("ink", "7"),), "8"),
    _Sketch("rim", False, "width", "width", calls=("3 + 5", "(3 + 5)")),
    _Sketch("border", True, "width", "width", calls=("3 + 5", "5 + 3")),
    _Sketch("dot", False, "shade", bindings=(("color", "12"), ("shade", "color"))),
    _Sketch("stroke", True, "depth + 4", "depth"),
    _Sketch("inkwell", True, "sample()", guard=True),
    _Sketch("brush", True, "size", "size", calls=("4", "measure()"), guard=True),
)


_HELDOUT = (
    _Sketch("frame", False, "edge * 2", "light", (("gap", "6"), ("edge", "gap - 1")), "6 - 1"),
    _Sketch("panel", True, "edge * 2", "light", (("gap", "6"), ("edge", "gap - 1")), "5"),
    _Sketch("stripe", False, "tone + 1", "tone", calls=("tint(4)", "4 * 3"), helper="seed * 3"),
    _Sketch("band", True, "tone + 1", "tone", calls=("tint(4)", "6 + 6"), helper="seed * 3"),
    _Sketch("horizon", False, "x - y", "x y", calls=("9, 2", "(9), (2)", "9, (2)")),
    _Sketch("arc", True, "x + y", "x y", calls=("1 + 2, 3", "1, 2 + 3")),
    _Sketch("pastel", True, "tint(3)", helper="blend(seed)", guard=True),
    _Sketch("swatch", True, "colors[index]", "colors index", guard=True),
)


def _render(lang, stem, sketch):
    suffix = "" if lang in ("python", "go") else ";"
    entry = stem + "Frame"
    functions = [_function(lang, "draw", [("pigment", "scalar")], [f"return pigment{suffix}"])]
    if sketch.helper:
        functions.append(_function(lang, "tint", [("seed", "scalar")], [f"return {sketch.helper}{suffix}"]))
    roles = {"colors": "array", "index": "index"}
    params = [(name, roles.get(name, "scalar")) for name in sketch.params.split()]
    body = []
    for name, expression in sketch.bindings:
        mutable = sketch.update and name == sketch.bindings[-1][0]
        prefix = {"python": "", "go": "", "rust": "let mut " if mutable else "let ",
                  "java": "int ", "c": "int ", "cpp": "int "}.get(lang, "let ")
        assign = ":=" if lang == "go" else "="
        body.append(f"{prefix}{name} {assign} {expression}{suffix}")
    if sketch.update:
        target = sketch.bindings[-1][0]
        update = f"    {target} = {sketch.update}{suffix}"
        if lang == "python":
            body.extend(["if light > 0:", update])
        else:
            condition = "light > 0" if lang in ("go", "rust") else "(light > 0)"
            body.extend([f"if {condition} {{", update, "}"])
    body.append(f"return draw(@{sketch.argument}@){suffix}")
    functions.append(_function(lang, entry, params, body))
    for name, arguments in zip(("dawn", "noon", "dusk"), sketch.calls):
        functions.append(_function(lang, name, [], [f"return {entry}({arguments}){suffix}"]))
    program = "\n\n".join(functions) + "\n"
    if lang == "java":
        program = "class " + stem.title() + " {\n" + indent(program, "    ") + "}\n"
    elif lang == "go":
        program = f"package {stem}\n\n" + program
    program = ("#" if lang == "python" else "//") + " 绘画课\n" + program
    before, argument, after = program.split("@")
    start = len(before.encode())
    end = start + len(argument.encode())
    return dict(source=before + argument + after, argStart=start, argEnd=end,
                start=start - len(b"draw("), end=end + 1)


def cases() -> list[dict]:
    result = []
    for lang, suffix, stem, _ in _DIALECTS:
        for split, sketches in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for sketch in sketches:
                key = f"{lang}_{split}_{sketch.family}"
                result.append(dict(
                    id=key, split=split, family=sketch.family, language=lang, file=f"{key}.{suffix}",
                    group="guard" if sketch.guard else "regular", keep=sketch.keep,
                    **_render(lang, stem, sketch),
                ))
    return result
