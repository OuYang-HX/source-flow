"""Inert drawing cards. Observation and merge labels are handwritten separately."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Card(NamedTuple):
    family: str
    expected: str
    merged: bool
    test: str
    first: str
    second: str | None
    initial: str = "1"


_CALIBRATION = (
    _Card("two-tones", "present", False, "x > 0", "3", "4"),
    _Card("twice-x", "present", True, "x > 0", "x", "x"),
    _Card("one-tone", "absent", True, "x > 0", "3", "3"),
    _Card("twice-y", "absent", True, "x > 0", "y", "y"),
    _Card("borrowed-brush", "unknown", False, "brush(x) > 0", "3", "4"),
    _Card("positive-loop", "unknown", False, "tone > 0", "0", None, "x"),
)

_HELDOUT = (
    _Card("different-wash", "present", False, "x < 0", "y", "7"),
    _Card("retained-x", "present", True, "y < 0", "x", "x"),
    _Card("same-wash", "absent", True, "x < 0", "7", "7"),
    _Card("retained-y", "absent", True, "x < 0", "y", "y"),
    _Card("borrowed-wash", "unknown", False, "wash(x) < 0", "y", "7"),
    _Card("negative-loop", "unknown", False, "tone < 0", "2", None, "x"),
)


def _render(lang, card):
    py, go = lang == "python", lang == "go"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if go:
        lines.append("package art")
    if lang == "java":
        lines.append("class Lesson {")
    prefix = "    " if lang == "java" else ""
    body = prefix + "    "
    suffix = "" if py or go else ";"
    lines.append(prefix + _header(lang, "sketch", "x y", False))
    decl = {
        "python": "tone =", "go": "tone :=", "rust": "let mut tone =",
        "java": "int tone =", "c": "int tone =", "cpp": "int tone =",
    }.get(lang, "let tone =")
    lines.append(f"{body}{decl} {card.initial}{suffix}")
    loop = card.second is None
    keyword = ("for" if go else "while") if loop else "if"
    condition = card.test if py or go or lang == "rust" else f"({card.test})"
    lines.append(body + keyword + " " + condition + (":" if py else " {"))
    lines.append(f"{body}    tone = {card.first}{suffix}")
    call = "draw(tone)"
    if loop:
        lines.append(body + "    " + call + suffix)
    else:
        lines.append(body + ("else:" if py else "} else {"))
        lines.append(f"{body}    tone = {card.second}{suffix}")
    if not py:
        lines.append(body + "}")
    if not loop:
        lines.append(body + call + suffix)
    if not py:
        lines.append(prefix + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, cards in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for card in cards:
                source, start, end = _render(lang, card)
                rows.append({
                    "id": f"twin-{lang}-{split}-{card.family}",
                    "family": card.family, "split": split,
                    "file": f"Lesson.{ext}", "language": lang, "source": source,
                    "start": start, "end": end,
                    "expected": card.expected, "merged": card.merged,
                })
    return rows
