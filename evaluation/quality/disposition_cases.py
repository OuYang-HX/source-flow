"""Hand-labelled drawing cards. The snippets are data and are never executed."""

from .handle_cases import _Card, _Helper, _render
from .helper_local_cases import _EXTENSIONS

_SECOND = _Helper("second", "back front", "copy = front; return copy")
_CLOSE = _Helper("finish", "ink", "copy = ink; retire(copy)")
_BACK = _Helper("fold", "back front", "finish(back); return front")
_ROUTE = _Helper("route", "top base rim", "chosen = second(rim, base); return chosen")
_CLEAN = _Helper("clean", "ink", "copy = ink; wipe(copy)")
_STROKE = _Helper("stroke", "left right", "clean(left); color(right)")
_OPAQUE = _Helper("shade", "ink", "glaze(ink)")

_MARKERS = {
    "wrong-family": (_Helper("mix", "v", "return v"), _Helper("drain", "v", "")),
    "uncleared-release": (_Helper("wipe", "v", ""),),
}
_EXTRA = {
    "wrong-family": {"otherAcquire": "mix", "otherRelease": "drain"},
    "uncleared-release": {"clear": "wipe"},
    "peak-cost": {"maximum": 10},
}

_SETS = {
    ("double-release", "calibration"): (
        _Card("same-copy", "present", "a = issue(1); b = a; retire(a); retire(b)"),
        _Card("same-number", "absent", "a = issue(1); b = issue(1); retire(a); retire(b)"),
        _Card("saved-old", "present", "a = issue(2); b = a; finish(a); a = issue(3); retire(b)", (_CLOSE,)),
        _Card("fresh-ink", "absent", "a = issue(2); b = a; finish(b); a = issue(3); retire(a)", (_CLOSE,)),
        _Card("opaque-close", "unknown", "a = issue(4); glaze(a); retire(a)"),
        _Card("offset-close", "unknown", "a = issue(5); retire(a + 1); retire(a)"),
    ),
    ("double-release", "heldout"): (
        _Card("fold-back", "present", "x = issue(6); y = issue(7); z = fold(x, y); color(z); retire(x)", (_CLOSE, _BACK)),
        _Card("fold-front", "absent", "x = issue(6); y = issue(7); z = fold(x, y); retire(z)", (_CLOSE, _BACK)),
        _Card("closed-base", "present",
              "x = issue(8); y = issue(8); z = route(y, x, y); x = y; retire(z); retire(z)", (_SECOND, _ROUTE)),
        _Card("open-base", "absent",
              "x = issue(8); y = issue(8); z = route(y, x, y); x = y; retire(x); retire(z)", (_SECOND, _ROUTE)),
        _Card("opaque-fold", "unknown", "x = issue(9); shade(x); retire(x)", (_OPAQUE,)),
        _Card("offset-fold", "unknown", "x = issue(6); finish(x + 2); retire(x)", (_CLOSE,)),
    ),
    ("wrong-family", "calibration"): (
        _Card("mix-retired", "present", "a = mix(1); b = a; retire(b)"),
        _Card("mix-drained", "absent", "a = mix(1); b = a; drain(b)"),
        _Card("issue-drained", "present", "a = issue(2); b = mix(2); c = second(b, a); drain(c)", (_SECOND,)),
        _Card("issue-retired", "absent", "a = issue(2); b = mix(2); c = second(b, a); retire(c)", (_SECOND,)),
        _Card("opaque-mix", "unknown", "a = mix(3); b = glaze(a); retire(b)"),
        _Card("offset-mix", "unknown", "a = mix(4); b = second(a, a + 1); drain(b)", (_SECOND,)),
    ),
    ("wrong-family", "heldout"): (
        _Card("old-pigment", "present", "x = mix(5); y = x; x = issue(5); retire(x); retire(y)"),
        _Card("new-pigment", "absent", "x = mix(5); y = x; x = issue(5); drain(y); retire(x)"),
        _Card("base-issued", "present", "x = issue(6); y = mix(7); z = route(y, x, y); y = z; drain(y)", (_SECOND, _ROUTE)),
        _Card("base-mixed", "absent", "x = issue(6); y = mix(7); z = route(x, y, x); x = z; drain(x)", (_SECOND, _ROUTE)),
        _Card("opaque-base", "unknown", "x = mix(8); shade(x); drain(x)", (_OPAQUE,)),
        _Card("offset-base", "unknown", "x = issue(9); y = mix(9); z = route(y, x + 2, y); retire(z)", (_SECOND, _ROUTE)),
    ),
    ("uncleared-release", "calibration"): (
        _Card("wet-copy", "present", "a = issue(1); b = a; color(b); retire(a)"),
        _Card("dry-copy", "absent", "a = issue(1); b = a; color(b); wipe(a); retire(b)"),
        _Card("other-cleaned", "present", "a = issue(2); b = issue(2); color(a); clean(b); retire(a)", (_CLEAN,)),
        _Card("never-painted", "absent", "a = issue(2); b = issue(2); color(a); clean(a); retire(b)", (_CLEAN,)),
        _Card("opaque-wash", "unknown", "a = issue(3); color(a); glaze(a); retire(a)"),
        _Card("offset-wash", "unknown", "a = issue(4); color(a); wipe(a + 1); retire(a)"),
    ),
    ("uncleared-release", "heldout"): (
        _Card("repainted", "present", "x = issue(5); y = x; color(y); stroke(y, x); retire(y)", (_CLEAN, _STROKE)),
        _Card("other-painted", "absent", "x = issue(5); y = issue(5); color(y); stroke(y, x); retire(y)", (_CLEAN, _STROKE)),
        _Card("saved-write", "present", "x = issue(6); y = issue(7); z = second(y, x); color(x); x = y; wipe(x); retire(z)", (_SECOND,)),
        _Card("saved-clear", "absent", "x = issue(6); y = issue(7); z = second(y, x); color(x); x = y; wipe(z); retire(z)", (_SECOND,)),
        _Card("opaque-stroke", "unknown", "x = issue(8); color(x); shade(x); retire(x)", (_OPAQUE,)),
        _Card("offset-stroke", "unknown", "x = issue(9); stroke(x, x + 1); retire(x)", (_CLEAN, _STROKE)),
    ),
    ("outstanding-end", "calibration"): (
        _Card("second-open", "present", "a = issue(3); b = issue(3); retire(a); color(b)"),
        _Card("both-closed", "absent", "a = issue(3); b = issue(3); retire(a); retire(b); color(a)"),
        _Card("orphaned", "present", "a = issue(4); a = issue(5); finish(a); color(a)", (_CLOSE,)),
        _Card("saved-closed", "absent", "a = issue(4); b = a; a = issue(5); finish(b); finish(a); color(a)", (_CLOSE,)),
        _Card("opaque-end", "unknown", "a = issue(6); glaze(a); color(a)"),
        _Card("offset-end", "unknown", "a = issue(7); retire(a + 2); color(a)"),
    ),
    ("outstanding-end", "heldout"): (
        _Card("returned-open", "present", "x = issue(1); y = issue(2); z = fold(y, x); color(z)", (_CLOSE, _BACK)),
        _Card("returned-closed", "absent", "x = issue(1); y = issue(2); z = fold(y, x); retire(z); color(y)", (_CLOSE, _BACK)),
        _Card("hidden-sheet", "present", "x = issue(8); y = issue(9); z = route(x, y, x); x = z; retire(y); color(z)", (_SECOND, _ROUTE)),
        _Card("visible-sheet", "absent", "x = issue(8); y = issue(9); z = route(y, x, y); x = y; retire(y); retire(z); color(z)", (_SECOND, _ROUTE)),
        _Card("opaque-sheet", "unknown", "x = issue(5); y = x; shade(y); color(x)", (_OPAQUE,)),
        _Card("offset-sheet", "unknown", "x = issue(3); y = issue(2); z = fold(x + 1, y); retire(z); color(x)", (_CLOSE, _BACK)),
    ),
    ("peak-cost", "calibration"): (
        _Card("eleven", "present", "a = issue(6); b = issue(5); retire(a); color(b)"),
        _Card("ten", "absent", "a = issue(6); b = issue(4); retire(a); color(b)"),
        _Card("lost-cost", "present", "a = issue(7); a = issue(7); finish(a); color(a)", (_CLOSE,)),
        _Card("reused-cost", "absent", "a = issue(7); b = a; finish(b); a = issue(7); color(a)", (_CLOSE,)),
        _Card("opaque-cost", "unknown", "a = issue(8); glaze(a); b = issue(4); color(b)"),
        _Card("offset-cost", "unknown", "a = issue(9); retire(a + 1); b = issue(3); color(b)"),
    ),
    ("peak-cost", "heldout"): (
        _Card("heavy-front", "present", "x = issue(8); y = issue(2); z = fold(y, x); y = issue(4); retire(z); color(y)", (_CLOSE, _BACK)),
        _Card("light-front", "absent", "x = issue(8); y = issue(2); z = fold(x, y); x = issue(4); retire(z); color(x)", (_CLOSE, _BACK)),
        _Card("late-peak", "present", "x = issue(0); y = issue(9); z = route(y, x, y); retire(z); x = issue(2); color(x)", (_SECOND, _ROUTE)),
        _Card("zero-layer", "absent", "x = issue(0); y = issue(9); z = route(x, y, x); retire(z); x = issue(2); color(x)", (_SECOND, _ROUTE)),
        _Card("opaque-charge", "unknown", "x = issue(7); shade(x); y = issue(6); color(y)", (_OPAQUE,)),
        _Card("offset-charge", "unknown", "x = issue(8); finish(x + 2); y = issue(4); color(y)", (_CLOSE,)),
    ),
}


def cases() -> list[dict]:
    rows = []
    for lang, extension in _EXTENSIONS.items():
        for (model, split), cards in _SETS.items():
            for card in cards:
                helpers = _MARKERS.get(model, ()) + card.helpers
                source, _, _ = _render(lang, card._replace(helpers=helpers))
                call = card.paint.rsplit("; ", 1)[-1].encode()
                start = source.encode().rindex(call)
                end = start + len(call)
                rows.append({
                    "id": f"{lang}-{model}-{split}-{card.family}",
                    "file": f"Sketch.{extension}", "language": lang, "source": source,
                    "model": model, "split": split, "family": card.family,
                    "start": start, "end": end, "argStart": start + call.index(b"(") + 1,
                    "argEnd": end - 1, "expected": card.expected,
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "options": {"model": model, "acquire": "issue", "release": "retire",
                                "use": "color", **_EXTRA.get(model, {})},
                })
    return rows
