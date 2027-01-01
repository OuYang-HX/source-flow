"""Hand-labelled, inert drawings for two by-value handle questions."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Helper(NamedTuple):
    name: str
    params: str
    body: str


class _Card(NamedTuple):
    family: str
    expected: str
    paint: str
    helpers: tuple[_Helper, ...] = ()


_FINISH = _Helper("finish", "ink", "copy = ink; retire(copy)")
_PICK = _Helper("pick", "left right", "copy = right; return copy")
_FRAME = _Helper("frame", "back front", "color(front); finish(back)")
_ROUTE = _Helper("route", "one two three", "frame(three, one); color(two)")
_KEEP = _Helper("keep", "top base rim", "saved = base; return saved")
_WRAP = _Helper("wrap", "shade", "return shade")

_SETS = {
    ("released-use", "calibration"): (
        _Card("copy-before", "present",
              "a = issue(1); b = a; retire(a); a = issue(1); color(b)"),
        _Card("copy-after", "absent",
              "a = issue(1); b = a; a = issue(1); retire(a); color(b)"),
        _Card("second-brush", "present",
              "a = issue(2); b = issue(3); c = pick(a, b); finish(b); color(c)",
              (_PICK, _FINISH)),
        _Card("first-brush", "absent",
              "a = issue(2); b = issue(3); c = pick(a, b); finish(a); color(c)",
              (_PICK, _FINISH)),
        _Card("missing-dryer", "unknown", "a = issue(4); dry(a); color(a)"),
        _Card("shifted-ink", "unknown", "a = issue(5); retire(a + 1); color(a)"),
    ),
    ("released-use", "heldout"): (
        _Card("rear-layer", "present",
              "x = issue(6); y = issue(6); z = x; route(y, y, z); color(x)",
              (_FINISH, _FRAME, _ROUTE)),
        _Card("front-layer", "absent",
              "x = issue(6); y = issue(6); z = x; route(z, z, y); color(x)",
              (_FINISH, _FRAME, _ROUTE)),
        _Card("late-stroke", "present",
              "x = issue(7); y = issue(8); z = keep(y, x, y); color(z); x = y; retire(z); color(z)",
              (_KEEP,)),
        _Card("new-stroke", "absent",
              "x = issue(7); y = issue(8); z = keep(y, x, y); retire(z); color(z); z = y; color(z)",
              (_KEEP,)),
        _Card("hidden-dryer", "unknown", "x = issue(2); wash(x); color(x)",
              (_Helper("wash", "ink", "dry(ink)"),)),
        _Card("offset-layer", "unknown", "x = issue(4); finish(x + 2); color(x)", (_FINISH,)),
    ),
    ("lost-reference", "calibration"): (
        _Card("plain-overwrite", "present", "a = issue(1); color(a); a = issue(1); color(a)"),
        _Card("saved-copy", "absent", "a = issue(1); b = a; a = issue(1); color(b); color(a)"),
        _Card("finish-later", "present",
              "a = issue(2); b = issue(3); a = b; finish(a); color(b)", (_FINISH,)),
        _Card("finish-earlier", "absent",
              "a = issue(2); b = issue(3); finish(a); a = b; color(b)", (_FINISH,)),
        _Card("missing-cache", "unknown", "a = issue(2); cache(a); a = issue(3); color(a)"),
        _Card("adjusted-copy", "unknown",
              "a = issue(3); b = wrap(a + 1); a = issue(4); color(b); color(a)", (_WRAP,)),
    ),
    ("lost-reference", "heldout"): (
        _Card("last-copy", "present",
              "x = issue(5); y = wrap(x); x = issue(6); color(y); y = x; color(y)", (_WRAP,)),
        _Card("shared-copy", "absent",
              "x = issue(5); y = wrap(x); z = y; x = issue(6); y = x; color(z); color(y)", (_WRAP,)),
        _Card("background-copy", "present",
              "x = issue(7); y = issue(8); z = keep(x, y, x); frame(y, x); x = z; x = issue(9); color(x)",
              (_KEEP, _FINISH, _FRAME)),
        _Card("foreground-copy", "absent",
              "x = issue(7); y = issue(8); z = keep(x, y, x); frame(x, y); x = z; x = issue(9); color(x)",
              (_KEEP, _FINISH, _FRAME)),
        _Card("hidden-cache", "unknown", "x = issue(7); store(x); x = issue(2); color(x)",
              (_Helper("store", "ink", "cache(ink)"),)),
        _Card("shifted-frame", "unknown",
              "x = issue(8); y = issue(9); frame(x + 1, y); x = y; color(x)", (_FINISH, _FRAME)),
    ),
}


def _render(lang, card):
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘图 · {lang}"]
    if lang == "go":
        lines.append("package sketch")
    if lang == "java":
        lines.append("class Sketch {")
    indent = "    " if lang == "java" else ""
    suffix = "" if py or lang == "go" else ";"
    roles = (_Helper("issue", "v", "return v"), _Helper("color", "v", ""),
             _Helper("retire", "v", ""))
    for function in (*roles, *card.helpers, _Helper("paint", "v", card.paint)):
        name, params, body = function
        steps = body.split("; ") if body else (["pass"] if py else [])
        returns = bool(steps and steps[-1].startswith("return "))
        lines.append(indent + _header(lang, name, params, returns))
        bound = set(params.split())
        for index, step in enumerate(steps):
            target, assignment, value = step.partition(" = ")
            if assignment and target not in bound:
                bound.add(target)
                if lang == "go":
                    step = f"{target} := {value}"
                elif lang == "rust":
                    mutable = any(s.startswith(target + " = ") for s in steps[index + 1:])
                    step = ("let mut " if mutable else "let ") + step
                elif lang in {"c", "cpp", "java"}:
                    step = "int " + step
                elif not py:
                    step = "let " + step
            lines.append(indent + "    " + step + suffix)
        if not py:
            lines.append(indent + "}")
        lines.append("")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    data = source.encode("utf-8")
    start = data.rindex(b"color(")
    return source, start, data.index(b")", start) + 1


def cases() -> list[dict]:
    rows = []
    for lang, extension in _EXTENSIONS.items():
        for (model, split), cards in _SETS.items():
            for card in cards:
                source, start, end = _render(lang, card)
                rows.append({
                    "id": f"{lang}-{model}-{split}-{card.family}",
                    "file": f"Sketch.{extension}", "language": lang, "source": source,
                    "model": model, "split": split, "family": card.family,
                    "start": start, "end": end, "expected": card.expected,
                    "group": "protection" if card.expected == "unknown" else "regular",
                })
    return rows
