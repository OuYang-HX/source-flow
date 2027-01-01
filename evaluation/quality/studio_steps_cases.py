"""Hand-labelled drawing tokens. The classroom snippets are inert text."""

from copy import deepcopy

from .handle_cases import _Card, _EXTENSIONS, _Helper, _render


_RULES = {
    "gate": (2, {"approve": [1, 1], "amend": [0, 0]}),
    "stages": (4, {"draft": [1, 1, 1], "tint": [0, 2, 2]}),
    "spec": (4, {"prime": [1, 1, 1, 1], "glaze": [3, 2, 3, 3]}),
}

_SIGN = _Helper("sign", "paper", "copy = paper; approve(copy)")
_CHECK = _Helper("check", "front back", "sign(back)")
_SKETCH = _Helper("outline", "paper", "draft(paper)")
_COMPLETE = _Helper("complete", "paper", "outline(paper); tint(paper)")
_COAT = _Helper("coat", "paper", "prime(paper); glaze(paper)")
_FRAME = _Helper("frame", "front back", "coat(front)")
_KEEP = _Helper("keep", "front back", "copy = back; return copy")
_LOAN = _Helper("loan", "paper", "borrowInk(paper)")

# Each pair records the final state and an independently assigned display label.
_SETS = {
    ("gate", "calibration"): (
        (0, _Card("waiting", "present", "a = issue(1); color(a)")),
        (0, _Card("changed-plan", "present",
                  "a = issue(2); b = a; approve(a); amend(b); color(a)")),
        (1, _Card("signed-plan", "absent", "a = issue(3); approve(a); color(a)")),
        (1, _Card("shared-signature", "absent",
                  "a = issue(4); b = a; approve(b); color(a)")),
        (None, _Card("missing-stamp", "unknown", "a = issue(5); stamp(a); color(a)")),
        (None, _Card("missing-plan", "unknown", "a = spare; approve(a); color(a)")),
    ),
    ("gate", "heldout"): (
        (0, _Card("other-signature", "present",
                  "a = issue(6); b = issue(6); check(a, b); color(a)", (_SIGN, _CHECK))),
        (0, _Card("replacement", "present",
                  "a = issue(7); b = a; sign(b); a = issue(7); color(a)", (_SIGN,))),
        (1, _Card("selected-signature", "absent",
                  "a = issue(6); b = issue(6); check(b, a); color(a)", (_SIGN, _CHECK))),
        (1, _Card("saved-signature", "absent",
                  "a = issue(7); b = a; sign(b); a = issue(7); color(b)", (_SIGN,))),
        (None, _Card("loaned-plan", "unknown",
                     "a = issue(8); approve(a); loan(a); color(a)", (_LOAN,))),
        (None, _Card("unlisted-plan", "unknown", "a = issue(9); b = findPlan(a); color(b)")),
    ),
    ("stages", "calibration"): (
        (0, _Card("no-outline", "present", "a = issue(1); tint(a); color(a)")),
        (1, _Card("new-outline", "present",
                  "a = issue(2); draft(a); tint(a); draft(a); color(a)")),
        (2, _Card("finished-sheet", "absent", "a = issue(3); draft(a); tint(a); color(a)")),
        (2, _Card("shared-sheet", "absent",
                  "a = issue(4); b = a; draft(b); tint(a); tint(b); color(b)")),
        (None, _Card("missing-ink", "unknown", "a = issue(5); draft(a); wash(a); color(a)")),
        (None, _Card("missing-sheet", "unknown", "a = spare; tint(a); color(a)")),
    ),
    ("stages", "heldout"): (
        (1, _Card("split-work", "present",
                  "a = issue(6); b = issue(6); outline(a); tint(b); color(a)", (_SKETCH,))),
        (0, _Card("second-sheet", "present",
                  "a = issue(7); b = issue(8); c = keep(a, b); complete(a); color(c)",
                  (_KEEP, _SKETCH, _COMPLETE))),
        (2, _Card("old-sheet", "absent",
                  "a = issue(6); b = a; complete(a); a = issue(6); color(b)", (_SKETCH, _COMPLETE))),
        (2, _Card("selected-sheet", "absent",
                  "a = issue(7); b = issue(8); c = keep(a, b); complete(b); color(c)",
                  (_KEEP, _SKETCH, _COMPLETE))),
        (None, _Card("loaned-sheet", "unknown",
                     "a = issue(9); draft(a); loan(a); tint(a); color(a)", (_LOAN,))),
        (None, _Card("unlisted-sheet", "unknown", "a = issue(3); b = findSheet(a); color(b)")),
    ),
    ("spec", "calibration"): (
        (3, _Card("bare-glaze", "present", "a = issue(1); glaze(a); color(a)")),
        (3, _Card("extra-glaze", "present",
                  "a = issue(2); b = a; prime(a); glaze(a); glaze(b); color(a)")),
        (2, _Card("one-glaze", "absent", "a = issue(3); prime(a); glaze(a); color(a)")),
        (2, _Card("fresh-base", "absent",
                  "a = issue(4); glaze(a); prime(a); glaze(a); color(a)")),
        (None, _Card("missing-glaze", "unknown", "a = issue(5); prime(a); dip(a); color(a)")),
        (None, _Card("missing-paper", "unknown", "a = spare; glaze(a); color(a)")),
    ),
    ("spec", "heldout"): (
        (1, _Card("reset-coat", "present",
                  "a = issue(6); b = a; coat(b); prime(a); color(b)", (_COAT,))),
        (0, _Card("other-paper", "present",
                  "a = issue(7); b = issue(7); frame(a, b); color(b)", (_COAT, _FRAME))),
        (2, _Card("selected-paper", "absent",
                  "a = issue(7); b = issue(7); frame(b, a); color(b)", (_COAT, _FRAME))),
        (2, _Card("saved-coat", "absent",
                  "a = issue(8); b = a; coat(a); a = issue(8); glaze(a); color(b)", (_COAT,))),
        (None, _Card("loaned-paper", "unknown",
                     "a = issue(9); coat(a); loan(a); color(a)", (_COAT, _LOAN))),
        (None, _Card("unlisted-paper", "unknown", "a = issue(6); b = findPaper(a); color(b)")),
    ),
}


def cases() -> list[dict]:
    rows = []
    for lang, extension in _EXTENSIONS.items():
        for (model, split), cards in _SETS.items():
            allowed, transitions = _RULES[model]
            markers = tuple(_Helper(name, "ink", "") for name in transitions)
            for state, card in cards:
                drawing = card._replace(helpers=markers + card.helpers)
                source, start, end = _render(lang, drawing)
                rows.append({
                    "id": f"{lang}-{model}-{split}-{card.family}",
                    "file": f"Sketch.{extension}", "language": lang, "source": source,
                    "model": model, "split": split, "family": card.family,
                    "start": start, "end": end, "expected": card.expected,
                    "group": "protection" if card.expected == "unknown" else "regular",
                    "state": state,
                    "options": {
                        "model": "typestate", "acquire": "issue", "release": "retire",
                        "use": "color", "allowed": allowed, "transitions": deepcopy(transitions),
                    },
                })
    return rows
