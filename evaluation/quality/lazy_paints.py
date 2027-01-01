"""Inert Java drawing lessons. The labels and synchronization depths are handwritten."""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    expected: str
    depth: int | None
    volatile: bool | None
    blocks: tuple[str, ...]
    method: str = "static void paint()"
    target: str = "brush"
    field: str = "static Ink brush;"
    parent: str = ""
    before: str = ""
    unbraced: bool = False


_CHECK = "if (brush == null)"
_REVERSE = "if (null == Scene.brush)"
_GROUPED = "if ((Scene.brush == null))"
_LOCK = "synchronized (Scene.class)"
_THIS = "synchronized (this)"
_SYNC = "static synchronized void paint()"
_VOLATILE = "static volatile Ink brush;"


_CALIBRATION = {
    "singleton": (
        _Card("open", "present", 0, False, (_CHECK,)),
        _Card("late-lock", "present", 1, False, (_CHECK, _LOCK)),
        _Card("whole-method", "absent", 1, False, (_CHECK,), method=_SYNC),
        _Card("whole-block", "absent", 1, False, (_LOCK, _CHECK)),
        _Card("other-monitor", "unknown", None, None, ("synchronized (pad)", _CHECK),
              method="static void paint(Object pad)"),
        _Card("inherited", "unknown", None, None, (_CHECK,), parent=" extends Studio"),
    ),
    "double": (
        _Card("outside", "present", 1, False, (_CHECK, _LOCK, _CHECK)),
        _Card("outside-reversed", "present", 1, False, (_REVERSE, _LOCK, _CHECK)),
        _Card("visible", "absent", 1, True, (_CHECK, _LOCK, _CHECK), field=_VOLATILE),
        _Card("both-locked", "absent", 1, False, (_LOCK, _CHECK, _CHECK)),
        _Card("other-inner-monitor", "unknown", None, None,
              (_CHECK, "synchronized (pad)", _CHECK), method="static void paint(Object pad)"),
        _Card("earlier-write", "unknown", None, None, (_CHECK, _LOCK, _CHECK),
              before="brush = null;"),
    ),
}

_HELDOUT = {
    "singleton": (
        _Card("personal-lock", "present", 1, False, (_THIS, _REVERSE),
              method="void paint()", target="Scene.brush"),
        _Card("visible-late-lock", "present", 1, True, (_GROUPED, "", _LOCK),
              field=_VOLATILE),
        _Card("reversed-method", "absent", 1, False, ("", _REVERSE),
              method=_SYNC, target="Scene.brush"),
        _Card("personal-and-class", "absent", 2, False, (_THIS, _LOCK, _GROUPED),
              method="void paint()"),
        _Card("early-paint", "unknown", None, None, (_REVERSE,),
              field="static Ink brush = new Ink();"),
        _Card("bare-check", "unknown", None, None, (_CHECK,), unbraced=True),
    ),
    "double": (
        _Card("outside-grouped", "present", 1, False, (_GROUPED, _LOCK, "", _REVERSE),
              target="Scene.brush"),
        _Card("outside-block", "present", 1, False, ("", _CHECK, _LOCK, _GROUPED)),
        _Card("visible-reversed", "absent", 1, True, (_REVERSE, _LOCK, _GROUPED),
              target="Scene.brush", field=_VOLATILE),
        _Card("locked-method", "absent", 2, False, (_REVERSE, _LOCK, _CHECK), method=_SYNC),
        _Card("bare-inner", "unknown", None, None, (_REVERSE, _LOCK, _CHECK), unbraced=True),
        _Card("different-test", "unknown", None, None, ("if (ready)", _LOCK, _CHECK),
              method="static void paint(boolean ready)"),
    ),
}


def _render(card):
    lines = ["// 绘画课", "class Ink {}", "class Scene" + card.parent + " {",
             "    " + card.field, "    " + card.method + " {"]
    if card.before:
        lines.append("        " + card.before)
    for index, block in enumerate(card.blocks):
        indent = "    " * (index + 2)
        if card.unbraced and index == len(card.blocks) - 1:
            lines.append(indent + block)
        else:
            lines.append(indent + (block + " " if block else "") + "{")
    assignment = card.target + " = new Ink()"
    lines.append("    " * (2 + len(card.blocks)) + assignment + ";")
    for depth in reversed(range(2, 2 + len(card.blocks) - int(card.unbraced))):
        lines.append("    " * depth + "}")
    lines.extend(("    }", "}"))
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(assignment.encode())
    return source, start, start + len(assignment.encode())


def cases() -> list[dict]:
    rows = []
    for split, lessons in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, cards in lessons.items():
            for card in cards:
                source, start, end = _render(card)
                rows.append({
                    "id": f"lazy-{model}-{split}-{card.family}",
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "family": card.family, "model": model, "split": split,
                    "file": "Scene.java", "language": "java", "source": source,
                    "start": start, "end": end, "expected": card.expected,
                    "depth": card.depth, "volatile": card.volatile,
                })
    return rows
