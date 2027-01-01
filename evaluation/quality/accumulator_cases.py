"""Hand-labelled, inert drawing captions assembled in local containers."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS


class _Card(NamedTuple):
    name: str
    labels: tuple[str | None, str | None]
    steps: tuple[str, ...]
    view: str = "pad"
    param: str = ""
    calls: tuple[str, ...] = ()


_SAME = ("literal-only", "uniform")
_DIFF = ("literal-only", "divergent")
_OPEN = ("parameter-component", "input")
_MIX = ("mixed", "input")
_GUARD = (None, None)

# A step gives the operation, local name and optional expression. Each call
# supplies the actual argument in a separate upstream drawing routine.
_CALIBRATION = (
    _Card("border", _SAME, ("new pad", 'add pad "fine"', 'add pad "-line"')),
    _Card("paper", _SAME, ('new pad "rice-"', "alias sheet pad", 'add sheet "paper"')),
    _Card("split", _SAME, ('new pad "ochre"', "alias spare pad", "reset spare", 'add spare "sky"')),
    _Card("repeat", _SAME, ("new pad", "add pad hue"), param="hue", calls=('"sand"', '"sand"')),
    _Card("contrast", _DIFF, ('new pad "wash-"', "add pad hue"), param="hue", calls=('"ink"', '"lime"')),
    _Card("signature", _OPEN, ("new pad", 'add pad "by-" + artist'), param="artist"),
    _Card("tray", _MIX, ("new pad", "add pad tone", 'add pad "-mix"'),
          param="tone", calls=('"clay"', "ink")),
    _Card("loan", _GUARD, ('new pad "leaf"', "lend pad")),
    _Card("optional", _GUARD, ("new pad", 'maybe pad "dots"'), param="style"),
    _Card("unseen", _GUARD, ("new pad", "add pad shadeMix()")),
)

_HOLDOUT = (
    _Card("stripe", _SAME, ('text band "blue"', 'new pad "stripe-"', 'add pad (band + "-end")')),
    _Card("layers", _SAME, ("new pad", "alias front pad", "alias back front",
                            'add back "mist"', 'add pad "-grey"'), "front"),
    _Card("kept", _SAME, ("new pad", 'add pad "ink"', "alias first pad", 'reset pad "gold"',
                          'add pad "-foil"', 'add first "-pen"'), "first"),
    _Card("echo", _SAME, ('new pad "frame-"', "alias edge pad", "add edge motif"),
          param="motif", calls=('"sun" + "rise"', '("sun" + "rise")')),
    _Card("panels", _DIFF, ("text base hue", "new pad", 'add pad "panel-"', "add pad base"),
          param="hue", calls=('"rose"', '"ivy"')),
    _Card("open", _OPEN, ('new pad "label-"', "alias card pad", "add pad pigment"),
          "card", "pigment"),
    _Card("blend", _MIX, ("new pad", "alias brush pad", 'text mix "soft-" + hue', "add brush mix"),
          param="hue", calls=("ink", '"rust"')),
    _Card("borrowed", _GUARD, ("new pad", "alias tile pad", "lend tile", 'add pad "white"')),
    _Card("overlay", _GUARD, ('new pad "sun"', "alias mask pad", 'maybe mask "-rays"'), param="style"),
    _Card("unknown", _GUARD, ('text base blendInk("red")', 'new pad "berry-"', "add pad base")),
)


def _render(lang, card):
    py, java = lang == "python", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    lines = [f"// Studio captions ({lang})"] if typed else []
    if java:
        lines.append("class Studio {")
    indent = "    " if java else ""
    method = "push" if not (py or java) else "append"

    def function(name, param, body):
        if py:
            lines.append(f"def {name}({param}):")
            lines.extend("    " + stmt for stmt in body or ["pass"])
        else:
            arg = ("String " if java else "") + param + (": string" if typed else "") if param else ""
            header = "static void " if java else "function "
            result = ": void" if typed else ""
            lines.append(f"{indent}{header}{name}({arg}){result} {{")
            lines.extend(indent + "    " + stmt + ("" if stmt.endswith("}") else ";") for stmt in body)
            lines.append(indent + "}")
        lines.append("")

    function("draw", "caption", [])
    body = []
    for step in card.steps:
        op, name, *rest = step.split(" ", 2)
        expr = rest[0] if rest else ""
        if op in ("new", "reset"):
            expr = f"new StringBuilder({expr})" if java else f"[{expr}]"
        if op in ("new", "reset", "alias", "text"):
            if op != "reset" and not py:
                if java:
                    name = ("String " if op == "text" else "StringBuilder ") + name
                else:
                    name = "let " + name
                    if typed:
                        name += ": string" if op == "text" else ": string[]"
            body.append(f"{name} = {expr}")
        elif op == "lend":
            body.append(f"mixPalette({name})")
        else:
            call = f"{name}.{method}({expr})"
            if op == "maybe":
                call = (f'if style == "bright":\n        {call}' if py else
                        f'if (style == "bright") {{ {call}; }}')
            body.append(call)
    view = card.view
    target = f'"".join({view})' if py else view + (".toString()" if java else '.join("")')
    function("paint", card.param, body + [f"draw({target})"])
    for name, actual in zip(("morning", "evening"), card.calls):
        function(name, "ink" if actual == "ink" else "", [f"paint({actual})"])
    if java:
        lines.append("}")
    return "\n".join(lines).rstrip() + "\n", target


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "javascript", "typescript", "tsx", "arkts"):
        for split, cards in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT)):
            for card in cards:
                source, target = _render(lang, card)
                comparison, agreement = card.labels
                rows.append(dict(id=f"accumulator-{lang}-{split}-{card.name}", split=split,
                                 file="Studio." + _EXTENSIONS[lang], source=source, target=target,
                                 comparison=comparison, agreement=agreement))
    return rows
