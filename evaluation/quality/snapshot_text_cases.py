"""Frozen caption exercises. A saved string retains the text at its own read."""

from .accumulator_cases import (
    _Card, _DIFF, _GUARD, _MIX, _OPEN, _SAME, _render,
)
from .helper_local_cases import _EXTENSIONS


# The fourth field is the draw argument. @name denotes a whole local read.
# Only the expressions contributing to that argument count for agreement.
_CALIBRATION = (
    _Card("early", _SAME, ('new pad "sun"', "text saved @pad", "add pad hue"),
          "saved", "hue"),
    _Card("detach", _SAME, ('new pad "ink"', "alias pen pad", "text line @pen",
                            'reset pen "rose"', 'add pen "-tip"', "text kept line"), "kept"),
    _Card("double", _SAME, ('new pad "sky"', "text first @pad", 'add pad "-blue"',
                            "text last @pad"), "first + last"),
    _Card("repeat", _SAME, ("new pad", "add pad tone", "text saved @pad", "add pad saved"),
          "@pad", "tone", ('"sand"', '"sand"')),
    _Card("contrast", _DIFF, ('new pad "leaf-"', "add pad hue", "text mark @pad"),
          "mark", "hue", ('"lime"', '"rust"')),
    _Card("open", _OPEN, ("new pad", "add pad tint", "text layer @pad", 'add pad "-dry"'),
          "layer", "tint"),
    _Card("palette", _MIX, ("new pad", "add pad hue", "text saved @pad", "text chip saved"),
          "chip", "hue", ('"pearl"', "ink")),
    _Card("lend", _GUARD, ('new pad "clay"', "lend pad", "text tile @pad"), "tile"),
    _Card("separator", _GUARD, ('new pad "reed"', 'add pad "brush"', "text stroke !pad"), "stroke"),
    _Card("unknown", _GUARD, ("new pad", "add pad mixDye()", "text spot @pad"), "spot"),
)

_HOLDOUT = (
    _Card("reverse", _SAME, ("new pad", 'add pad "mist"', "alias fog pad", "text old @pad",
                             "add fog hue", "text fresh @fog"), '"soft-" + old', "hue"),
    _Card("remount", _SAME, ('new pad "reed"', "alias stick pad", "text saved @stick",
                             "reset pad", 'add pad "rim-"', "add pad saved"), "@pad"),
    _Card("overlay", _SAME, ('new pad "dots"', "text base @pad", "add pad base",
                             "text top @pad", "text pair top + base"), "pair"),
    _Card("matching", _SAME, ('new pad "cloth-"', "alias seam pad", "add seam tone",
                              "text label @pad", 'add seam "-cut"'), "label", "tone",
          ('"sea" + "foam"', '("sea" + "foam")')),
    # Identical rendered letters, distinct expression trees.
    _Card("spelling", _DIFF, ("new pad", "add pad shade", "text half @pad",
                              "add pad half", "text full @pad"), "full", "shade",
          ('"sunset"', '"sun" + "set"')),
    _Card("border", _OPEN, ('new pad "rim"', "text rim @pad", "add pad motif",
                            "text art @pad"), "rim + art", "motif"),
    _Card("print", _MIX, ("new pad", "alias seal pad", "add seal tone", "text printout @seal",
                          'reset seal "stamp-"', "add seal printout"), "@seal", "tone",
          ("ink", '"red"')),
    _Card("loan", _GUARD, ('new pad "wash"', "alias tray pad", "lend tray",
                           "text swatch @pad"), "swatch"),
    _Card("spaced", _GUARD, ('new pad "thin"', "text grain @pad", "add pad grain",
                             "text border !pad"), "border"),
    _Card("mystery", _GUARD, ('new pad "scale"', "text saved @pad",
                              "text mixed blendInk(saved)", "add pad mixed"), "@pad"),
)


def _read(lang, token):
    if not token.startswith(("@", "!")):
        return token
    name = token[1:]
    unusual = token.startswith("!")
    if lang == "java":
        return name + (".substring(0)" if unusual else ".toString()")
    separator = '"-"' if unusual else '""'
    if lang == "python":
        return f"{separator}.join({name})"
    return f"{name}.join({separator})"


def _caption(lang, card):
    steps = []
    for step in card.steps:
        if step.startswith("text "):
            op, name, value = step.split(" ", 2)
            step = f"{op} {name} {_read(lang, value)}"
        steps.append(step)
    target = _read(lang, card.view)
    source, placeholder = _render(lang, card._replace(steps=tuple(steps), view="captionSlot"))
    return source.replace(f"draw({placeholder})", f"draw({target})"), target


def cases() -> list[dict]:
    rows = []
    for language in ("java", "python", "javascript", "typescript", "tsx", "arkts"):
        for split, cards in (("calibration", _CALIBRATION), ("holdout", _HOLDOUT)):
            for card in cards:
                source, target = _caption(language, card)
                comparison, agreement = card.labels
                rows.append(dict(id=f"snapshot-{language}-{split}-{card.name}", split=split,
                                 file="Studio." + _EXTENSIONS[language], source=source, target=target,
                                 comparison=comparison, agreement=agreement))
    return rows
