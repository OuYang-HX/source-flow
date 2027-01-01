"""Inert studio observations with independently selected calls and hand labels."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Card(NamedTuple):
    family: str
    expected: str
    paired: bool
    test: str
    yes: str
    no: str = ""
    select_else: bool = False
    outer: str = ""
    loop: bool = False


_CALIBRATION = (
    _Card("twin-ink", "present", True, "x > 0", "x", "x", select_else=True),
    _Card("two-dots", "present", False, "x > 0", "2", "4", select_else=True),
    _Card("twin-wash", "absent", True, "x > 0", "y", "y"),
    _Card("open-border", "absent", False, "y > 0", "5", "6"),
    _Card("turning-wheel", "unknown", False, "x > 0", "3", loop=True),
    _Card("borrowed-ink", "unknown", False, "mix(x) > 0", "y", "2", select_else=True),
)

_HELDOUT = (
    _Card("outer-frame", "present", True, "y > 0", "3", "3", outer="x > 0"),
    _Card("twin-stroke", "present", True, "x > 0", "x", "x", outer="y > 0"),
    _Card("matched-frame", "absent", True, "x > 0", "7", "7", select_else=True, outer="y > 0"),
    _Card("open-stripe", "absent", False, "y > 1", "y", "8", select_else=True),
    _Card("turning-brush", "unknown", False, "y > 0", "4", outer="x > 0", loop=True),
    _Card("borrowed-paint", "unknown", False, "shade(y) > 0", "3", "y", outer="y > 0"),
)


def _render(lang, card):
    py = lang == "python"
    prefix = "    " if lang == "java" else ""
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Scene {")
    if lang == "go":
        lines.append("package art")
    lines.append(prefix + _header(lang, "sketch", "x y", False))
    indent = prefix + "    "

    def header(test, loop=False):
        keyword = ("for" if lang == "go" else "while") if loop else "if"
        if py:
            return f"{keyword} {test}:"
        if lang in ("go", "rust"):
            return f"{keyword} {test} {{"
        return f"{keyword} ({test}) {{"

    if card.outer:
        lines.append(indent + header(card.outer))
        indent += "    "
    lines.append(indent + header(card.test, card.loop))
    for alternate, value in enumerate((card.yes, card.no)):
        if not value:
            continue
        if alternate:
            lines.append(indent + ("else:" if py else "} else {"))
        if bool(alternate) == card.select_else:
            selected = len(lines)
        lines.append(indent + "    draw(" + value + ")" + ("" if py or lang == "go" else ";"))
    if not py:
        lines.append(indent + "}")
        if card.outer:
            lines.append(prefix + "    }")
        lines.append(prefix + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    before = "\n".join(lines[:selected]) + "\n" + indent + "    "
    start = len(before.encode())
    end = source.encode().index(b")", start) + 1
    return source, start, end


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, cards in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for card in cards:
                source, start, end = _render(lang, card)
                rows.append({
                    "id": f"twin-{lang}-{split}-{card.family}", "family": card.family,
                    "split": split, "file": f"Scene.{ext}", "language": lang,
                    "source": source, "start": start, "end": end,
                    "expected": card.expected, "paired": card.paired,
                })
    return rows
