"""Inert Go studio captions. Labels describe the selected string's origin."""

from typing import NamedTuple


class _Caption(NamedTuple):
    name: str
    labels: tuple[str | None, str | None]
    body: tuple[str, ...]
    target: str
    param: str = ""
    callers: tuple[str, ...] = ()
    library: str = '"strings"'


_SAME = ("literal-only", "uniform")
_DIFFERENT = ("literal-only", "divergent")
_OPEN = ("parameter-component", "input")
_MIXED = ("mixed", "input")
_GUARD = (None, None)


_CALIBRATION = (
    _Caption("border", _SAME, (
        "var b strings.Builder", 'b.WriteString("fine")', 'b.WriteString("-rim")',
    ), "b.String()"),
    _Caption("early", _SAME, (
        "var b strings.Builder", 'b.WriteString("tile")', "saved := b.String()",
        "b.WriteString(hue)",
    ), "saved", "hue"),
    _Caption("repeat", _SAME, (
        "var line ink.Builder", 'line.WriteString("dot")', "mark := line.String()",
        "line.WriteString(mark)",
    ), "line.String()", library='ink "strings"'),
    _Caption("twins", _SAME, (
        "var b strings.Builder", "b.WriteString(tone)",
    ), "b.String()", "tone", ('"rose"', '"rose"')),
    _Caption("contrast", _DIFFERENT, (
        "var b strings.Builder", 'b.WriteString("wash-" + shade)', "chip := b.String()",
    ), "chip", "shade", ('"gold"', '"grey"')),
    _Caption("signature", _OPEN, (
        "var b strings.Builder", 'prefix := "by-"', "b.WriteString(prefix + artist)",
    ), "b.String()", "artist"),
    _Caption("open-copy", _OPEN, (
        "var b strings.Builder", "b.WriteString(name)", "label := b.String()",
        'b.WriteString("-end")', "copyText := label",
    ), "copyText", "name"),
    _Caption("tray", _MIXED, (
        "var b strings.Builder", "b.WriteString(hue)", 'b.WriteString("-paint")',
    ), "b.String()", "hue", ('"teal"', "tone")),
    _Caption("lookalike", _GUARD, (
        "var b strings.Builder", 'b.WriteString("chalk")',
    ), "b.String()", library='strings "studio/paper"'),
    _Caption("unknown", _GUARD, (
        "var b strings.Builder", "b.WriteString(mixPigment())",
    ), "b.String()"),
    _Caption("copied", _GUARD, (
        "var b strings.Builder", "spare := b", 'spare.WriteString("stripe")',
    ), "spare.String()"),
    _Caption("conditional", _GUARD, (
        "var b strings.Builder", 'if style == "light" { b.WriteString("ray") }',
    ), "b.String()", "style"),
)


_HOLDOUT = (
    _Caption("exchange", _SAME, (
        "var pen strings.Builder", "var rim strings.Builder", 'pen.WriteString("leaf")',
        "leaf := pen.String()", 'rim.WriteString("frame-")', "rim.WriteString(leaf)",
        "edge := rim.String()", "pen.WriteString(edge)",
    ), "pen.String()"),
    _Caption("paired", _SAME, (
        "var pad txt.Builder", 'pad.WriteString("sea")', "first := pad.String()",
        'pad.WriteString("-foam")', "last := pad.String()",
    ), "first + last", library='txt "strings"'),
    _Caption("separate", _SAME, (
        "var page strings.Builder", 'page.WriteString("mist")', "var brush strings.Builder",
        "brush.WriteString(hue)", "caption := page.String()",
    ), "caption", "hue"),
    _Caption("grouped", _SAME, (
        "var pad strings.Builder", "base := motif", "pad.WriteString(base)",
        "old := pad.String()", 'pad.WriteString("-rim")', "pad.WriteString(old)",
    ), "pad.String()", "motif", ('"sun" + "set"', '("sun" + "set")')),
    # Equal displayed characters do not make the two literal trees identical.
    _Caption("spelling", _DIFFERENT, (
        "var pad txt.Builder", "pad.WriteString(motif)", "saved := pad.String()",
        "var stamp txt.Builder", "stamp.WriteString(saved)",
    ), "stamp.String()", "motif", ('"starfish"', '"star" + "fish"'), 'txt "strings"'),
    _Caption("new-layer", _OPEN, (
        "var wash strings.Builder", 'wash.WriteString("base")', "base := wash.String()",
        "wash.WriteString(hue)", "wash.WriteString(base)", "complete := wash.String()",
    ), "complete", "hue"),
    _Caption("mount", _OPEN, (
        "var panel ink.Builder", "panel.WriteString(title)", "text := panel.String()",
        "var border ink.Builder", 'border.WriteString("rim-" + text)',
    ), "border.String()", "title", library='ink "strings"'),
    _Caption("gallery", _MIXED, (
        "var sheet strings.Builder", "sheet.WriteString(paint)", "sample := sheet.String()",
        'sheet.WriteString("-dry")', 'label := "wet-" + sample',
    ), "label", "paint", ("tone", '"blue"')),
    _Caption("foreign", _GUARD, (
        "var pen ink.Builder", 'pen.WriteString("ochre")', "shade := pen.String()",
    ), "shade", library='ink "studio/strings"'),
    _Caption("unresolved", _GUARD, (
        "var pad strings.Builder", 'pad.WriteString("ink")', "saved := pad.String()",
        "next := glaze(saved)", "pad.WriteString(next)",
    ), "pad.String()"),
    _Caption("rune", _GUARD, (
        "var edge strings.Builder", 'edge.WriteString("dot")', "edge.WriteRune('-')",
        "stroke := edge.String()",
    ), "stroke"),
    _Caption("reset", _GUARD, (
        "var pad strings.Builder", 'pad.WriteString("snow")', "saved := pad.String()",
        "pad.Reset()", "pad.WriteString(saved)",
    ), "pad.String()"),
)


def _source(card):
    param = card.param + " string" if card.param else ""
    lines = ["package studio", "", "import " + card.library, "",
             "func draw(caption string) {}", "", f"func paint({param}) {{"]
    lines.extend("\t" + line for line in card.body)
    lines.extend((f"\tdraw({card.target})", "}"))
    for name, arg in zip(("morning", "evening"), card.callers):
        formal = "tone string" if arg == "tone" else ""
        lines.extend(("", f"func {name}({formal}) {{", f"\tpaint({arg})", "}"))
    return "\n".join(lines) + "\n"


def cases() -> list[dict]:
    rows = []
    for split, cards in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT)):
        for card in cards:
            comparison, agreement = card.labels
            rows.append(dict(id=f"go-caption-{split}-{card.name}", split=split,
                             file="Studio.go", source=_source(card), target=card.target,
                             comparison=comparison, agreement=agreement))
    return rows
