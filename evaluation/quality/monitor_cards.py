"""Inert Java studio assignments with hand-labelled monitor scopes."""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    expected: str
    depth: int | None
    method: str
    peer: str = ""
    locks: str = ""
    volatile: bool = False
    base: str = ""


_RACK = "private static final Object RACK = new Object();"
_TRAY = "private static final Object TRAY = new Object();"
_MOVABLE = "private static Object rack = new Object();"

# Brackets here are selection markers, removed before emitting the Java snippets.
_CALIBRATION = {
    "shared": (
        _Card("plain-wash", "present", 0, "static void wash(int x) { [ink = x]; }"),
        _Card("own-wash", "present", 1, "synchronized void wash(int x) { [Scene.ink = x]; }"),
        _Card("class-wash", "absent", 1, "static synchronized void wash(int x) { [ink = x]; }"),
        _Card("framed-wash", "absent", 1,
              "void wash(int x) { synchronized (Scene.class) { [ink = x]; } }"),
        _Card("volatile-wash", "unknown", None, "void wash(int x) { [ink = x]; }", volatile=True),
        _Card("moving-wash", "unknown", None,
              "void wash(int x) { synchronized (rack) { [ink = x]; } }", locks=_MOVABLE),
    ),
    "monitor": (
        _Card("own-mark", "present", 1,
              "void mark(int x) { synchronized (this) { [ink = x]; } }"),
        _Card("class-mark", "present", 1, "static synchronized void mark(int x) { [Scene.ink = x]; }"),
        _Card("plain-mark", "absent", 0, "void mark(int x) { [ink = x]; }"),
        _Card("fixed-mark", "absent", 0, "static void mark() { [Scene.ink = 4]; }"),
        _Card("branch-mark", "unknown", None, "void mark(int x) { if (x > 0) { [ink = x]; } }"),
        _Card("temporary-mark", "unknown", None,
              "void mark(int x) { synchronized (new Object()) { [ink = x]; } }"),
    ),
    "common": (
        _Card("separate-brushes", "present", 1,
              "synchronized void dab(int x) { [ink = x]; }",
              "synchronized void blend(int x) { [Scene.ink = x]; }"),
        _Card("bare-brush", "present", 0,
              "void dab(int x) { [ink = x]; }",
              "static synchronized void blend(int x) { [ink = x]; }"),
        _Card("class-brushes", "absent", 1,
              "static synchronized void dab(int x) { [ink = x]; }",
              "void blend(int x) { synchronized (Scene.class) { [Scene.ink = x]; } }"),
        _Card("rack-brushes", "absent", 1,
              "void dab(int x) { synchronized (RACK) { [ink = x]; } }",
              "void blend(int x) { synchronized (RACK) { [ink = x]; } }", _RACK),
        _Card("moving-brushes", "unknown", None,
              "void dab(int x) { synchronized (rack) { [ink = x]; } }",
              "void blend(int x) { synchronized (rack) { [ink = x]; } }", _MOVABLE),
        _Card("extra-brush", "unknown", None,
              "void dab(int x) { [ink = x]; }",
              "void blend(int x) { [ink = 2]; ink = x; }"),
    ),
}

_HELDOUT = {
    "shared": (
        _Card("own-border", "present", 1,
              "void border() { synchronized (this) { [Scene.ink = 6]; } }"),
        _Card("rack-border", "present", 2,
              "synchronized void border(int x) { synchronized (RACK) { [ink = x]; } }", locks=_RACK),
        _Card("double-border", "absent", 2,
              "synchronized void border(int x) { synchronized (Scene.class) { [Scene.ink = x]; } }"),
        _Card("outer-border", "absent", 2,
              "static synchronized void border() { synchronized (TRAY) { [ink = 3]; } }", locks=_TRAY),
        _Card("derived-border", "unknown", None,
              "static synchronized void border(int x) { [ink = x]; }", base=" extends Object"),
        _Card("branch-border", "unknown", None,
              "static void border(int x) { if (x > 0) { [Scene.ink = x]; } }"),
    ),
    "monitor": (
        _Card("layered-stamp", "present", 3,
              "synchronized void stamp(int x) { synchronized (TRAY) { "
              "synchronized (Scene.class) { [ink = x]; } } }", locks=_TRAY),
        _Card("hand-stamp", "present", 1, "synchronized void stamp() { [ink = 8]; }"),
        _Card("after-stamp", "absent", 0,
              "void stamp(int x) { synchronized (this) {} [Scene.ink = x]; }"),
        _Card("before-stamp", "absent", 0,
              "static void stamp(int x) { [ink = x]; synchronized (Scene.class) {} }"),
        _Card("volatile-stamp", "unknown", None,
              "synchronized void stamp(int x) { [ink = x]; }", volatile=True),
        _Card("moving-stamp", "unknown", None,
              "static void stamp() { synchronized (rack) { [ink = 9]; } }", locks=_MOVABLE),
    ),
    "common": (
        _Card("separate-trays", "present", 1,
              "static void fill(int x) { synchronized (RACK) { [Scene.ink = x]; } }",
              "static void shade(int x) { synchronized (TRAY) { [ink = x]; } }", _RACK + "\n    " + _TRAY),
        _Card("class-and-hand", "present", 2,
              "void fill() { synchronized (this) { synchronized (TRAY) { [ink = 5]; } } }",
              "static synchronized void shade(int x) { [ink = x]; }", _TRAY),
        _Card("inner-tray", "absent", 2,
              "synchronized void fill(int x) { synchronized (TRAY) { [ink = x]; } }",
              "static synchronized void shade() { synchronized (TRAY) { [Scene.ink = 7]; } }", _TRAY),
        _Card("outer-class", "absent", 2,
              "static synchronized void fill(int x) { synchronized (RACK) { [Scene.ink = x]; } }",
              "void shade() { synchronized (Scene.class) { [ink = 4]; } }", _RACK),
        _Card("extra-shade", "unknown", None,
              "static synchronized void fill(int x) { ink = 1; [ink = x]; }",
              "static synchronized void shade() { [Scene.ink = 7]; }"),
        _Card("temporary-tray", "unknown", None,
              "void fill(int x) { synchronized (new Object()) { [ink = x]; } }",
              "void shade(int x) { synchronized (this) { [ink = x]; } }"),
    ),
}


def _render(card):
    source = "// 绘画课 · 墨色标记\nclass Scene" + card.base + " {\n"
    if card.locks:
        source += "    " + card.locks + "\n"
    source += "    static " + ("volatile " if card.volatile else "") + "int ink;\n"
    spans = []
    for method in (card.method, card.peer):
        if method:
            before, rest = method.split("[")
            expression, after = rest.split("]")
            source += "    " + before
            start = len(source.encode())
            source += expression
            spans.append((start, len(source.encode())))
            source += after + "\n"
    return source + "}\n", spans


def cases() -> list[dict]:
    rows = []
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, cards in models.items():
            for card in cards:
                source, spans = _render(card)
                row = {
                    "id": f"monitor-{model}-{split}-{card.family}",
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "family": card.family, "model": model, "split": split,
                    "file": "Scene.java", "language": "java", "source": source,
                    "start": spans[0][0], "end": spans[0][1],
                    "expected": card.expected, "depth": card.depth,
                }
                if model == "common":
                    row["peerStart"], row["peerEnd"] = spans[1] if card.depth is not None else (None, None)
                rows.append(row)
    return rows
