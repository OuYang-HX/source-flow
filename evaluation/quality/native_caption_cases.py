"""Hand-labelled studio captions forwarded by ordinary native functions."""

from typing import NamedTuple


class _Card(NamedTuple):
    name: str
    labels: tuple[str | None, str | None]
    target: str
    locals: tuple[str, ...] = ()
    param: str = ""
    callers: tuple[str, ...] = ()
    guard: str = ""


_SAME = ("literal-only", "uniform")
_DIFF = ("literal-only", "divergent")
_OPEN = ("parameter-component", "input")
_MIX = ("mixed", "input")
_UNKNOWN = (None, None)

_CALIBRATION = (
    _Card("plain", _SAME, '"chalk"'),
    _Card("copy", _SAME, "label", ('line = "reed"', "label = line")),
    _Card("echo", _SAME, 'echo("sky")'),
    _Card("twins", _SAME, "hue", param="hue", callers=('"sand"', '("sand")')),
    _Card("contrast", _DIFF, "label", ("label = tone",), "tone", ('"teal"', '"amber"')),
    _Card("raw", _OPEN, "shade", param="shade"),
    _Card("forward", _OPEN, "echo(tint)", param="tint"),
    _Card("tray", _MIX, "tile", param="tile", callers=('"leaf"', "ink")),
    _Card("revision", _UNKNOWN, "line", guard="rewrite"),
    _Card("choice", _UNKNOWN, "line", guard="branch"),
    _Card("pointer", _UNKNOWN, 'pass("lime")', guard="indirect"),
    _Card("other", _UNKNOWN, "chips[0]", guard="array"),
)

_HOLDOUT = (
    _Card("nested", _SAME, 'mount(echo("foam"))'),
    _Card("fixed", _SAME, "(panel)", ('strip = mount("mist")', "panel = (strip)"), "spare"),
    _Card("framed", _SAME, "echo(label)", ("label = mount(tone)",), "tone",
          ('echo("pearl")', '"pearl"')),
    _Card("copies", _SAME, "swatch", ("chip = (shade)", "swatch = chip"), "shade",
          ('"snow"', 'mount(("snow"))')),
    _Card("alternate", _DIFF, "mount((base))", ("base = echo(hue)",), "hue",
          ('"violet"', 'echo("lilac")')),
    _Card("mounted", _OPEN, "mark", ("rim = echo(dye)", "mark = mount(rim)"), "dye"),
    _Card("wash", _OPEN, "mount(echo((tone)))", param="tone"),
    _Card("print", _MIX, "label", ("label = mount(pattern)",), "pattern",
          ("echo(ink)", '("dots")')),
    _Card("overwritten", _UNKNOWN, "echo(line)", guard="rewrite"),
    _Card("optional", _UNKNOWN, "mount(line)", guard="branch"),
    _Card("relay", _UNKNOWN, "panel", ("panel = pass(tone)",), "tone", guard="indirect"),
    _Card("array-copy", _UNKNOWN, "mount(chips[1])", guard="array"),
)


def _render(lang, card):
    rust = lang == "rust"
    lines = [f"// Studio captions ({lang})"]

    def function(name, arg, body, returns=False):
        if rust:
            param = f"{arg}: &str" if arg else ""
            header = f"fn {name}({param})" + (" -> &str" if returns else "")
        else:
            param = f"const char *{arg}" if arg else "void"
            header = ("const char *" if returns else "void ") + f"{name}({param})"
        lines.append(header + " {")
        lines.extend("    " + line for line in body)
        lines.extend(("}", ""))

    def local(binding):
        if rust:
            return "let " + binding.replace(" = ", ": &str = ", 1) + ";"
        return "const char *" + binding + ";"

    function("draw", "s", [])
    expressions = (card.target, *card.locals, *card.callers)
    if card.guard == "indirect" or any("echo(" in expr for expr in expressions):
        function("echo", "a", ["a" if rust else "return a;"], True)
    if any("mount(" in expr for expr in expressions):
        function("mount", "a", [local("saved = a"), "saved" if rust else "return saved;"], True)

    body = []
    if card.guard in ("rewrite", "branch"):
        body.append(('let mut line: &str' if rust else 'const char *line') + ' = "sun";')
        change = 'line = "rain";'
        if card.guard == "branch":
            change = ("if true" if rust else "if (1)") + " { " + change + " }"
        body.append(change)
    elif card.guard == "indirect":
        body.append("let pass = echo;" if rust else "const char *(*pass)(const char *) = echo;")
    elif card.guard == "array":
        body.append('let chips = ["sky", "leaf"];' if rust else
                    'const char *chips[2] = {"sky", "leaf"};')
    body.extend(local(binding) for binding in card.locals)
    body.append(f"draw({card.target});")
    function("paint", card.param, body)
    for name, actual in zip(("morning", "evening"), card.callers):
        function(name, "ink" if "ink" in actual else "", [f"paint({actual});"])
    return "\n".join(lines)


def cases() -> list[dict]:
    rows = []
    for language, ext in (("c", "c"), ("cpp", "cpp"), ("rust", "rs")):
        for split, cards in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT)):
            for card in cards:
                comparison, agreement = card.labels
                rows.append(dict(id=f"native-caption-{language}-{split}-{card.name}", split=split,
                                 file="Studio." + ext, source=_render(language, card),
                                 target=card.target, comparison=comparison, agreement=agreement))
    return rows
