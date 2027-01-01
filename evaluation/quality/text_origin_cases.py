"""Inert studio drawings. Both source and expression labels are handwritten.

Only data origins count. Literals retain their spelling, and ordered expression
trees survive copies, grouping, formal substitution and return forwarding.
"""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS


class _Routine(NamedTuple):
    name: str
    params: str
    result: str
    steps: tuple[str, ...] = ()


class _Card(NamedTuple):
    family: str
    comparison: str | None
    agreement: str | None
    target: str
    params: str = ""
    steps: tuple[str, ...] = ()
    helpers: tuple[_Routine, ...] = ()
    callers: tuple[_Routine, ...] = ()


_CALIBRATION = (
    _Card("plain-chip", "literal-only", "uniform", '"ochre"'),
    _Card("caption", "literal-only", "uniform", "caption",
          steps=('shade = "umber"', 'caption = "line-" + shade')),
    _Card("chosen-paper", "literal-only", "uniform", 'paper(spare,"linen")', "spare",
          helpers=(_Routine("paper", "unused sheet", "sheet"),)),
    _Card("same-pigment", "literal-only", "uniform", "pigment", "pigment",
          callers=(_Routine("morning", "", "", ('paint("sand")',)),
                   _Routine("evening", "", "", ('tone = "sand"', "paint(tone)")))),
    _Card("two-pigments", "literal-only", "divergent", "pigment", "pigment",
          callers=(_Routine("sun", "", "", ('paint("gold")',)),
                   _Routine("moon", "", "", ('paint("silver")',)))),
    _Card("open-wash", "parameter-component", "input", '"wash-"+base', "base"),
    _Card("shared-tray", "mixed", "input", "swatch", "swatch",
          callers=(_Routine("front", "", "", ('paint("rose")',)),
                   _Routine("back", "ink", "", ("paint(ink)",)))),
    _Card("endless-band", None, None, 'ribbon("red")',
          helpers=(_Routine("ribbon", "ink", "ribbon(ink)"),)),
    _Card("marked-chip", None, None, 'stamp("teal")',
          helpers=(_Routine("stamp", "ink", "ink", ("mark(ink)",)),)),
    _Card("missing-dye", None, None, 'dye("plum")'),
)

_HOLDOUT = (
    _Card("paired-frame", "literal-only", "uniform", 'frame("sky")',
          helpers=(_Routine("edge", "hue", '"rim-" + hue'),
                   _Routine("frame", "tone", "copy", ("band = edge(tone)", "copy = band")))),
    _Card("forwarded-tone", "literal-only", "uniform", "stripe", "stripe",
          callers=(_Routine("mount", "tone", "", ("paint(tone)",)),
                   _Routine("printPanel", "", "", ('mount("pearl")',)))),
    _Card("unused-edge", "literal-only", "uniform", "label", "wash",
          steps=('label = selectInk("jade", wash)',),
          helpers=(_Routine("selectInk", "top rim", "saved", ("saved = top",)),)),
    _Card("matching-panels", "literal-only", "uniform", "pattern", "pattern",
          callers=(_Routine("west", "", "", ('paint("dot-" + "blue")',)),
                   _Routine("east", "", "", ('tone = "blue"', 'band = "dot-" + (tone)', "paint(band)")))),
    _Card("joined-panels", "literal-only", "divergent", "pattern", "pattern",
          callers=(_Routine("wall", "", "", ('paint("sun-" + "set")',)),
                   _Routine("stand", "", "", ('paint("sun-set")',)))),
    _Card("open-glaze", "parameter-component", "input", "glaze(tint)", "tint",
          helpers=(_Routine("glaze", "hue", "layer", ('layer = "gloss-" + hue',)),)),
    _Card("shared-print", "mixed", "input", "drawing", "drawing",
          callers=(_Routine("place", "sheet ink", "", ("paint(ink)",)),
                   _Routine("upper", "spare", "", ('place(spare, "chalk")',)),
                   _Routine("lower", "tone", "", ('place("paper", tone)',)))),
    _Card("circle-frames", None, None, 'ring("pine")',
          helpers=(_Routine("ring", "hue", "halo(hue)"), _Routine("halo", "ink", "ring(ink)"))),
    _Card("marked-copy", None, None, "copy", "base",
          steps=("copy = press(base)",),
          helpers=(_Routine("press", "ink", "tile", ('tile = "tile-" + ink', "mark(tile)")),)),
    _Card("missing-hue", None, None, 'panel("leaf")',
          helpers=(_Routine("panel", "ink", "shade", ("shade = tintMix(ink)",)),)),
)


def _render(lang, card):
    py, java, go = lang == "python", lang == "java", lang == "go"
    prefix = "    " if java else ""
    end = "" if py or go else ";"
    lines = [("#" if py else "//") + f" Painted panels · ({lang})"]
    if java:
        lines.append("class Studio {")
    if go:
        lines.append("package studio")

    def routine(fn):
        names = fn.params.split()
        args = ", ".join(names)
        if py:
            header = f"def {fn.name}({args}):"
        elif java:
            args = ", ".join("String " + name for name in names)
            result = "String" if fn.result else "void"
            header = f"static {result} {fn.name}({args}) {{"
        elif go:
            args = ", ".join(name + " string" for name in names)
            result = " string" if fn.result else ""
            header = f"func {fn.name}({args}){result} {{"
        else:
            result = ""
            if lang != "javascript":
                args = ", ".join(name + ": string" for name in names)
                result = ": string" if fn.result else ": void"
            header = f"function {fn.name}({args}){result} {{"
        lines.append(prefix + header)
        for step in fn.steps:
            name, assign, value = step.partition(" = ")
            if assign and not py:
                if go:
                    step = f"{name} := {value}"
                elif java:
                    step = "String " + step
                elif lang == "javascript":
                    step = "const " + step
                else:
                    step = f"const {name}: string = {value}"
            lines.append(prefix + "    " + step + end)
        if fn.result:
            lines.append(prefix + "    return " + fn.result + end)
        elif py and not fn.steps:
            lines.append("    pass")
        if not py:
            lines.append(prefix + "}")
        lines.append("")

    routine(_Routine("draw", "ink", ""))
    if any("mark(" in step for helper in card.helpers for step in helper.steps):
        routine(_Routine("mark", "ink", ""))
    for helper in card.helpers:
        routine(helper)
    routine(_Routine("paint", card.params, "", (*card.steps, f"draw({card.target})")))
    for caller in card.callers:
        routine(caller)
    if java:
        lines.append("}")
    return "\n".join(lines).rstrip() + "\n"


def cases() -> list[dict]:
    rows = []
    for lang in ("python", "java", "javascript", "typescript", "tsx", "arkts", "go"):
        for split, cards in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT)):
            for card in cards:
                rows.append({
                    "id": f"text-origin-{lang}-{split}-{card.family}", "split": split,
                    "file": "Studio." + _EXTENSIONS[lang], "source": _render(lang, card),
                    "target": card.target, "comparison": card.comparison, "agreement": card.agreement,
                })
    return rows
