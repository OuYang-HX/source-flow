"""Inert classroom color cards with hand-labelled display dependencies."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_DISPLAYS = {"notice": "notifyInk", "debug": "debugInk"}


class _Card(NamedTuple):
    family: str
    expected: str
    mask: int | None
    steps: tuple[str, ...]
    shown: str


_CALIBRATION = {
    "notice": (
        _Card("tint-error", "present", 1, (), "pad.tint"),
        _Card("edge-error", "present", 1, ("pad.edge = pad.tint",), "pad.edge"),
        _Card("plain-edge", "absent", 2, (), "pad.edge"),
        _Card("corrected-tint", "absent", 4, ("pad.tint = z",), "pad.tint"),
        _Card("unlisted-tint", "unknown", None, ("pad.tint = mix(y)",), "pad.tint"),
        _Card("loaned-card", "unknown", None, ("alias", "lend(other)"), "pad.edge"),
    ),
    "debug": (
        _Card("old-tint", "present", 1,
              ("sample = pad.tint", "pad.tint = y"), "sample"),
        _Card("edge-change", "present", 3,
              ("sample = pad.edge", "pad.edge = x"), "sample + pad.edge"),
        _Card("old-edge", "absent", 2,
              ("sample = pad.edge", "pad.edge = x"), "sample"),
        _Card("new-tint", "absent", 6,
              ("pad.tint = z", "sample = pad.tint"), "sample + pad.edge"),
        _Card("mixed-sample", "unknown", None,
              ("sample = mix(pad.tint)", "pad.tint = z"), "sample"),
        _Card("loaned-sample", "unknown", None,
              ("alias", "lend(other)", "sample = pad.tint"), "sample"),
    ),
}

_HELDOUT = {
    "notice": (
        _Card("spare-card", "present", 1, ("fresh", "other.tint = y"), "pad.tint"),
        _Card("shared-edge", "present", 5, ("alias", "other.edge = x + z"), "pad.edge"),
        _Card("shared-tint", "absent", 2, ("alias", "other.tint = y"), "pad.tint"),
        _Card("blank-edge", "absent", 0, ("alias", "pad.edge = 0"), "other.edge"),
        _Card("unlisted-edge", "unknown", None, ("alias", "other.edge = mix(z)"), "pad.edge"),
        _Card("borrowed-edge", "unknown", None, ("alias", "lend(pad)"), "other.edge"),
    ),
    "debug": (
        _Card("archived-tint", "present", 5,
              ("alias", "sample = other.tint", "pad.tint = z"), "sample + other.tint"),
        _Card("restored-edge", "present", 1,
              ("sample = pad.tint", "pad.tint = z", "pad.edge = sample"), "pad.edge"),
        _Card("archived-edge", "absent", 6,
              ("alias", "sample = pad.edge", "other.edge = z"), "sample + pad.edge"),
        _Card("spare-sample", "absent", 4,
              ("fresh", "sample = other.tint", "pad.tint = x"), "sample"),
        _Card("mixed-edge", "unknown", None,
              ("sample = pad.edge", "pad.edge = mix(z)"), "sample + pad.edge"),
        _Card("borrowed-tint", "unknown", None,
              ("alias", "sample = pad.edge", "lend(other)"), "sample + pad.tint"),
    ),
}


def _new_pad(lang, name, tint, edge):
    if lang == "java":
        return [f"Pad {name} = new Pad()", f"{name}.tint = {tint}", f"{name}.edge = {edge}"]
    if lang in ("python", "go"):
        prefix = " := map[string]int" if lang == "go" else " = "
        return [f'{name}{prefix}{{"tint": {tint}, "edge": {edge}}}']
    return [f"const {name} = {{tint: {tint}, edge: {edge}}}"]


def _render(lang, display, card):
    py = lang == "python"
    indent = "    " if lang == "java" else ""
    suffix = "" if lang in ("go", "python") else ";"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.extend(["class Pad { int tint; int edge; }", "class Sketch {"])
    if lang == "go":
        lines.append("package sketch")
    lines.extend([indent + _header(lang, display, "color", False),
                  "    pass" if py else indent + "}", "",
                  indent + _header(lang, "sketch", "x y z", False)])
    statements = _new_pad(lang, "pad", "x", "y")
    for step in card.steps:
        if step == "fresh":
            statements.extend(_new_pad(lang, "other", "z", "y"))
            continue
        if step == "alias":
            step = "other = pad"
        if step.startswith(("other = ", "sample = ")):
            if lang == "go":
                step = step.replace(" = ", " := ")
            elif lang == "java":
                step = ("Pad " if step.startswith("other") else "int ") + step
            elif not py:
                step = "const " + step
        statements.append(step)
    statements.append(f"{display}({card.shown})")
    for statement in statements:
        if lang in ("go", "python"):
            statement = statement.replace(".tint", '["tint"]').replace(".edge", '["edge"]')
        lines.append(indent + "    " + statement + suffix)
    if not py:
        lines.append(indent + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    data = source.encode()
    start = data.rindex((display + "(").encode())
    return source, start, data.rindex(b")") + 1


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "javascript", "typescript", "tsx", "arkts", "go"):
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    source, start, end = _render(lang, _DISPLAYS[model], card)
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{card.family}",
                        "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                        "model": model, "split": split, "family": card.family,
                        "entry": "sketch", "inputMask": 1, "outputMask": 1,
                        "start": start, "end": end,
                        "group": "protection" if card.expected == "unknown" else "regular",
                        "expected": card.expected,
                        "dependencies": None if card.mask is None else [card.mask],
                    })
    return rows
