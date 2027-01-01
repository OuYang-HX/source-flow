"""Hand-labelled pairs of inert classroom drawings.

Compare the selected argument only when both revisions have one constant
across all incoming argument tuples. Never mix pieces from distinct calls.
"""

from textwrap import indent
from typing import NamedTuple


_EXT = {"java": "java", "javascript": "js", "typescript": "ts", "tsx": "tsx",
        "arkts": "ets", "python": "py", "go": "go"}


class _Version(NamedTuple):
    bindings: tuple[tuple[str, str], ...] = ()
    calls: tuple[str, ...] = ()
    helper: tuple[tuple[str, str], ...] = ()
    result: str = ""


class _Pair(NamedTuple):
    name: str
    expected: str | None
    params: str
    target: str
    before: _Version
    after: _Version


_CALIBRATION = (
    _Pair("sea", "equal", "a b", "a + b",
          _Version(calls=('"wa", "ve"', '"w", "ave"')),
          _Version(calls=('"wav", "e"', '"wa", "ve"'))),
    _Pair("sky", "equal", "", "shade",
          _Version((("shade", '"blue"'),)),
          _Version((("shade", '("bl" + "ue")'),))),
    _Pair("garden", "changed", "", "petal",
          _Version((("petal", '"rose"'),)),
          _Version((("petal", '"iris"'),))),
    _Pair("shore", "changed", "a b", "a + b",
          _Version(calls=('"sa", "nd"', '"san", "d"')),
          _Version(calls=('"f", "oam"', '"fo", "am"'))),
    _Pair("leaf", None, "tone", "tone",
          _Version(calls=('"lime"', '"mint"')),
          _Version(calls=('"mint"',))),
    _Pair("paper", None, "tint", "ink",
          _Version((("ink", '"gold"'),)),
          _Version((("ink", "tint"),))),
)


_HOLDOUT = (
    _Pair("sunrise", "equal", "", "mix()",
          _Version(helper=(("sun", '"sun"'), ("glow", 'sun + "rise"')), result="glow"),
          _Version(helper=(("sky", '"rise"'), ("light", '"sun" + sky')), result="light")),
    _Pair("forest", "equal", "a b", "label",
          _Version((("name", "a + b"), ("label", 'name + " tree"')), ('"pi", "ne"', '"p", "ine"')),
          _Version((("label", 'a + (b + " tree")'),), ('"pin", "e"', '"pi", "ne"'))),
    _Pair("cloud", "changed", "", "wash",
          _Version((("wash", "mix()"),), helper=(("base", '"mi"'), ("tip", 'base + "st"')), result="tip"),
          _Version((("wash", "mix()"),), helper=(("base", '"ra"'), ("tip", 'base + "in"')), result="tip")),
    _Pair("meadow", "changed", "a b", "b + a",
          _Version(calls=('"ass", "gr"', '"ss", "gra"')),
          _Version(calls=('"om", "blo"', '"oom", "bl"'))),
    _Pair("shell", None, "a b", "line",
          _Version((("line", "a + b"),), ('"pe", "arl"', '"pea", "rl"')),
          _Version((("line", "a + b"),), ('"pe", "arl"', '"pea", "ch"'))),
    _Pair("palette", None, "", "mix()",
          _Version(helper=(("tone", "sample()"),), result='tone + " ink"'),
          _Version(helper=(("tone", '"red"'),), result='tone + " ink"')),
)


def _render(lang, pair, version):
    py = lang == "python"
    suffix = "" if lang in {"go", "python"} else ";"

    def function(name, params, bindings, result):
        names = params.split()
        if py:
            header = f"def {name}({', '.join(names)}):"
        elif lang == "go":
            args = ", ".join(f"{arg} string" for arg in names)
            header = f"func {name}({args}) string {{"
        elif lang == "java":
            args = ", ".join(f"String {arg}" for arg in names)
            header = f"static String {name}({args}) {{"
        else:
            annotation = "" if lang == "javascript" else ": string"
            args = ", ".join(arg + annotation for arg in names)
            header = f"function {name}({args}){annotation} {{"
        lines = [header]
        prefix = {"python": "", "go": "", "java": "String "}.get(lang, "const ")
        assign = " := " if lang == "go" else " = "
        for key, expr in bindings:
            lines.append(f"    {prefix}{key}{assign}{expr}{suffix}")
        lines.append(f"    return {result}{suffix}")
        if not py:
            lines.append("}")
        return "\n".join(lines)

    functions = [function("draw", "value", (), "value")]
    if version.result:
        functions.append(function("mix", "", version.helper, version.result))
    functions.append(function("paint", pair.params, version.bindings, f"draw({pair.target})"))
    for index, args in enumerate(version.calls):
        functions.append(function(("first", "second")[index], "", (), f"paint({args})"))
    program = "\n\n".join(functions) + "\n"
    if lang == "java":
        program = "class Sketch {\n" + indent(program, "    ") + "}\n"
    elif lang == "go":
        program = "package sketch\n\n" + program
    return ("#" if py else "//") + f" 绘画课 · {lang}\n" + program


def cases() -> list[dict]:
    return [
        dict(id=f"{lang}-{split}-{pair.name}", split=split, file=f"Sketch.{ext}",
             before=_render(lang, pair, pair.before), after=_render(lang, pair, pair.after),
             target=pair.target, expected=pair.expected)
        for lang, ext in _EXT.items()
        for split, examples in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT))
        for pair in examples
    ]
