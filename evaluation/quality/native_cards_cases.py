"""Hand-labelled, inert drawings using ordinary two-color value types."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


_DISPLAYS = {"notice": "notifyInk", "debug": "debugInk", "error": "showError", "card": "publicCard"}


class _Card(NamedTuple):
    family: str
    expected: str
    mask: int | None
    shown: str
    steps: tuple[str, ...] = ()
    send: str = "pad"
    relay: bool = False
    missing: bool = False


_CALIBRATION = {
    "notice": (
        _Card("red-line", "present", 1, "pad.red"),
        _Card("tinted-line", "present", 5, "pad.blue", ("pad.blue = x + z",)),
        _Card("blue-line", "absent", 2, "pad.blue"),
        _Card("plain-line", "absent", 0, "pad.red", ("pad.red = 3",)),
        _Card("unknown-line", "unknown", None, "pad.red", ("pad.red = tint(z)",)),
        _Card("unsigned-line", "unknown", None, "pad.red + pad.blue", missing=True),
    ),
    "debug": (
        _Card("early-swatch", "present", 1, "sample", ("sample = pad.red", "pad.red = y")),
        _Card("paired-swatch", "present", 3, "pad.red + pad.blue"),
        _Card("late-swatch", "absent", 4, "sample", ("pad.red = z", "sample = pad.red")),
        _Card("plain-swatch", "absent", 2, "pad.blue + 1"),
        _Card("unknown-swatch", "unknown", None, "sample", ("sample = wash(pad.blue)",)),
        _Card("unsigned-swatch", "unknown", None, "pad.blue", missing=True),
    ),
    "error": (
        _Card("first-report", "present", 1, "item.red"),
        _Card("second-report", "present", 1, "item.blue", ("pad.blue = pad.red",)),
        _Card("blue-report", "absent", 2, "item.blue"),
        _Card("revised-report", "absent", 4, "item.red", ("pad.red = z",)),
        _Card("unknown-report", "unknown", None, "item.blue", ("pad.blue = glaze(y)",)),
        _Card("unsigned-report", "unknown", None, "item.red", missing=True),
    ),
    "card": (
        _Card("paired-panel", "present", 3, "item.red + item.blue"),
        _Card("tinted-panel", "present", 5, "item.red", ("pad.red = x + z",)),
        _Card("blank-panel", "absent", 0, "item.red", ("pad.red = 0",)),
        _Card("mixed-panel", "absent", 6, "item.blue", ("pad.blue = y + z",)),
        _Card("unknown-panel", "unknown", None, "item.red", ("pad.red = blend(x)",)),
        _Card("unsigned-panel", "unknown", None, "item.blue + 1", missing=True),
    ),
}

_HELDOUT = {
    "notice": (
        _Card("old-proof", "present", 1, "other.red", ("copy", "pad.red = z")),
        _Card("untouched-proof", "present", 1, "pad.red", ("copy", "other.red = y")),
        _Card("repainted-proof", "absent", 2, "other.red", ("copy", "other.red = y")),
        _Card("late-proof", "absent", 4, "other.red", ("pad.red = z", "copy", "pad.red = x")),
        _Card("unknown-proof", "unknown", None, "other.blue", ("copy", "other.blue = dye(x)")),
        _Card("unsigned-proof", "unknown", None, "other.red", ("copy",), missing=True),
    ),
    "debug": (
        _Card("old-pair", "present", 5, "other.red + pad.red", ("copy", "pad.red = z")),
        _Card("saved-pair", "present", 3, "sample + other.blue",
              ("copy", "sample = other.red", "other.red = 0")),
        _Card("blue-pair", "absent", 6, "pad.blue + other.blue", ("copy", "pad.blue = z")),
        _Card("public-pair", "absent", 2, "other.red", ("pad.red = y", "copy", "pad.red = x")),
        _Card("unknown-pair", "unknown", None, "other.red + pad.blue", ("pad.red = tone(y)", "copy")),
        _Card("unsigned-pair", "unknown", None, "other.red + pad.blue", ("copy",), missing=True),
    ),
    "error": (
        _Card("early-report", "present", 1, "item.red", ("copy", "pad.red = y"), send="other"),
        _Card("forwarded-report", "present", 1, "item.red", ("copy", "other.red = z"), relay=True),
        _Card("clean-report", "absent", 4, "item.red", ("copy", "other.red = z"), send="other"),
        _Card("late-report", "absent", 2, "item.red", ("pad.red = y", "copy", "pad.red = x"),
              send="other", relay=True),
        _Card("unlisted-report", "unknown", None, "item.red", ("pad.red = tone(y)",), relay=True),
        _Card("missing-report", "unknown", None, "item.blue", relay=True, missing=True),
    ),
    "card": (
        _Card("archived-panel", "present", 5, "item.red + item.blue",
              ("pad.blue = z", "copy", "pad.red = y"), send="other"),
        _Card("relayed-panel", "present", 3, "item.blue", ("pad.blue = x + y",), relay=True),
        _Card("repainted-panel", "absent", 6, "item.red + item.blue",
              ("copy", "other.red = z"), send="other", relay=True),
        _Card("untouched-panel", "absent", 2, "item.blue", ("copy", "other.blue = x")),
        _Card("unlisted-panel", "unknown", None, "item.blue",
              ("copy", "other.blue = shade(x)"), send="other"),
        _Card("missing-panel", "unknown", None, "item.red + item.blue", relay=True, missing=True),
    ),
}


def _render(lang, model, card):
    rust = lang == "rust"
    kind = "struct Paint" if lang == "c" else "Paint"
    display = _DISPLAYS[model]
    passed = model in ("error", "card")
    lines = ["// 绘画课 · 双色色卡"]
    if rust:
        lines.extend(["#[derive(Clone, Copy)]", "struct Paint { red: i32, blue: i32 }"])
    else:
        lines.append("struct Paint { int red; int blue; };")
    lines.extend(["", _header(lang, display, "value", False), "}", ""])
    call = f"{display}({card.shown})"

    def receiver(name, param, body):
        header = (f"fn {name}({param}: Paint) {{" if rust
                  else f"void {name}({kind} {param}) {{")
        lines.extend([header, f"    {body};", "}", ""])

    if passed:
        receiver("report", "item", call)
        if card.relay:
            receiver("forward", "sheet", "report(sheet)")
    lines.append(_header(lang, "draft" if card.missing else "sketch", "x y z", False))
    if rust:
        lines.append("    let mut pad = Paint { red: x, blue: y };")
    else:
        lines.append(f"    {kind} pad = {{x, y}};")
    for step in card.steps:
        if step == "copy":
            step = "let mut other = pad" if rust else f"{kind} other = pad"
        elif step.startswith("sample = "):
            step = ("let " if rust else "int ") + step
        lines.append(f"    {step};")
    route = "forward" if card.relay else "report"
    final = f"{route}({card.send})" if passed else call
    lines.extend([f"    {final};", "}"])
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang in ("c", "cpp", "rust"):
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    source, start, end = _render(lang, model, card)
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{card.family}",
                        "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                        "model": model, "storage": "fields", "split": split,
                        "family": card.family, "entry": "sketch", "inputMask": 1,
                        "outputMask": 1, "start": start, "end": end,
                        "group": "protection" if card.expected == "unknown" else "regular",
                        "expected": card.expected,
                        "dependencies": None if card.mask is None else [card.mask],
                    })
    return rows
