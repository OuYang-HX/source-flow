"""Inert drawing lessons. Each card is paired with its handwritten final state."""

from copy import deepcopy

from .handle_cases import _Card, _Helper, _render
from .helper_local_cases import _EXTENSIONS


_COMMON = dict(model="typestate", acquire="issue", otherAcquire="mix",
               release="retire", use="color")
_OPTIONS = {
    "kind": dict(_COMMON, allowed=1, transitions={"flip": [1, 0]}),
    "convert": dict(_COMMON, allowed=4, transitions={
        "grayInk": [2, 3, 3, 3], "hueInk": [3, 2, 3, 3],
    }),
    "variant": dict(_COMMON, allowed=12, transitions={
        "readWarm": [2, 4, 2, 4, 4], "readCool": [4, 3, 4, 3, 4],
    }),
}

_MIX = _Helper("mix", "v", "return v")
_PICK = _Helper("pick", "left right", "saved = right; return saved")
_SWAP = _Helper("swapPick", "top base", "saved = pick(base, top); return saved")
_WASH = _Helper("wash", "ink", "tint(ink)")
_TURN = _Helper("turn", "ink", "copy = ink; flip(copy)")
_LAYER = _Helper("layer", "back front", "turn(front)")
_GRAY = _Helper("grayLayer", "back front", "grayInk(back)")
_FRAME = _Helper("frame", "top base", "grayLayer(base, top)")
_COOL = _Helper("coolLayer", "left right", "readCool(right)")
_BORDER = _Helper("border", "top base", "coolLayer(base, top)")


_SETS = {
    ("kind", "calibration"): (
        (_Card("chalk", "present", "a = mix(1); color(a)"), 1),
        (_Card("water", "absent", "a = issue(1); color(a)"), 0),
        (_Card("turned-water", "present", "a = issue(2); b = a; flip(b); color(a)"), 1),
        (_Card("turned-chalk", "absent", "a = mix(2); b = a; flip(a); color(b)"), 0),
        (_Card("borrowed-brush", "unknown", "a = issue(3); tint(a); color(a)"), None),
        (_Card("guest-brush", "unknown", "a = v; flip(a); color(a)"), None),
    ),
    ("kind", "heldout"): (
        (_Card("front-brush", "present",
               "x = issue(4); y = issue(4); layer(y, x); color(x)", (_TURN, _LAYER)), 1),
        (_Card("back-brush", "absent",
               "x = issue(4); y = issue(4); layer(x, y); color(x)", (_TURN, _LAYER)), 0),
        (_Card("double-turn", "present",
               "x = mix(5); y = issue(5); z = pick(y, x); turn(z); flip(x); color(z)",
               (_PICK, _TURN)), 1),
        (_Card("new-brush", "absent",
               "x = mix(5); y = x; turn(y); x = mix(5); color(y)", (_TURN,)), 0),
        (_Card("washed-brush", "unknown", "x = mix(6); wash(x); color(x)", (_WASH,)), None),
        (_Card("guest-layer", "unknown",
               "x = issue(6); y = pick(x, v); color(y)", (_PICK,)), None),
    ),
    ("convert", "calibration"): (
        (_Card("raw-gray", "present", "a = issue(1); b = a; color(b)"), 0),
        (_Card("ready-gray", "absent", "a = issue(1); b = a; grayInk(b); color(a)"), 2),
        (_Card("wrong-hue", "present", "a = mix(2); grayInk(a); color(a)"), 3),
        (_Card("ready-hue", "absent", "a = mix(2); hueInk(a); color(a)"), 2),
        (_Card("borrowed-hue", "unknown", "a = mix(3); tint(a); color(a)"), None),
        (_Card("guest-gray", "unknown", "a = v; grayInk(a); color(a)"), None),
    ),
    ("convert", "heldout"): (
        (_Card("double-gray", "present",
               "x = issue(4); y = issue(4); frame(y, x); grayInk(x); color(x)",
               (_GRAY, _FRAME)), 3),
        (_Card("single-gray", "absent",
               "x = issue(4); y = issue(4); frame(x, y); grayInk(x); color(x)",
               (_GRAY, _FRAME)), 2),
        (_Card("raw-hue", "present",
               "x = mix(5); y = issue(5); z = swapPick(x, y); grayInk(y); color(z)",
               (_PICK, _SWAP)), 1),
        (_Card("saved-hue", "absent",
               "x = mix(5); y = issue(5); z = swapPick(x, y); hueInk(x); color(z)",
               (_PICK, _SWAP)), 2),
        (_Card("washed-gray", "unknown", "x = issue(6); wash(x); color(x)", (_WASH,)), None),
        (_Card("guest-hue", "unknown", "x = v; y = x; hueInk(y); color(x)"), None),
    ),
    ("variant", "calibration"): (
        (_Card("plain-warm", "present", "a = issue(7); color(a)"), 0),
        (_Card("marked-warm", "absent", "a = issue(7); readWarm(a); color(a)"), 2),
        (_Card("wrong-cool", "present", "a = mix(7); b = a; readWarm(b); color(a)"), 4),
        (_Card("marked-cool", "absent", "a = mix(7); b = a; readCool(a); color(b)"), 3),
        (_Card("borrowed-tag", "unknown", "a = issue(8); tint(a); color(a)"), None),
        (_Card("guest-tag", "unknown", "a = v; readWarm(a); color(a)"), None),
    ),
    ("variant", "heldout"): (
        (_Card("plain-cool", "present",
               "x = mix(9); y = mix(9); border(y, x); color(x)", (_COOL, _BORDER)), 1),
        (_Card("twice-cool", "absent",
               "x = mix(9); y = mix(9); border(x, y); readCool(x); color(x)",
               (_COOL, _BORDER)), 3),
        (_Card("crossed-tag", "present",
               "x = issue(8); y = mix(8); z = pick(y, x); readWarm(x); readCool(z); color(x)",
               (_PICK,)), 4),
        (_Card("twice-warm", "absent",
               "x = issue(8); y = mix(8); z = pick(y, x); readWarm(x); readWarm(z); color(x)",
               (_PICK,)), 2),
        (_Card("washed-tag", "unknown", "x = mix(8); wash(x); color(x)", (_WASH,)), None),
        (_Card("guest-cool", "unknown", "x = v; y = x; readCool(y); color(x)"), None),
    ),
}


def cases() -> list[dict]:
    rows = []
    for lang, extension in _EXTENSIONS.items():
        for (model, split), cards in _SETS.items():
            options = _OPTIONS[model]
            markers = tuple(_Helper(event, "v", "") for event in options["transitions"])
            for card, state in cards:
                drawing = card._replace(helpers=(_MIX, *markers, *card.helpers))
                source, start, end = _render(lang, drawing)
                rows.append({
                    "id": f"{lang}-{model}-{split}-{card.family}",
                    "file": f"Sketch.{extension}", "language": lang, "source": source,
                    "model": model, "split": split, "family": card.family,
                    "start": start, "end": end, "expected": card.expected,
                    "group": "protection" if state is None else "regular",
                    "options": deepcopy(options), "state": state,
                })
    return rows
