"""Inert studio exercises. Each issue or borrow denotes a fresh identity.

Pool: the drawing archive is read through a pooled connection, including one
handed to the pool before use. Deadline: a request awaiting a remote canvas
must still have a finite wait limit. Markers have no runtime effects.
"""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _Branch(NamedTuple):
    test: str
    yes: str
    no: str = ""


class _Card(NamedTuple):
    family: str
    expected: str
    states: tuple[int, ...]
    steps: tuple[str | _Branch, ...]


# Handwritten observations in (flag, side) order 00, 01, 10, 11.
_CALIBRATION = {
    "pool": (
        _Card("late-admission", "present", (1, 1, 0, 0),
              ("x = issue(1)", _Branch("flag == 0", "join(x)"))),
        _Card("direct-replacement", "present", (1, 0, 1, 0),
              ("x = borrow(2)", _Branch("side != 0", "x = issue(2)"))),
        _Card("two-loans", "absent", (1, 1, 1, 1),
              ("x = borrow(3)", _Branch("flag != 0", "x = borrow(4)"))),
        _Card("joined-copy", "absent", (1, 1, 1, 1),
              ("x = issue(5)", "copy = x", _Branch("side == 0", "join(copy)", "join(x)"))),
        _Card("unknown-tray", "unknown", (),
              ("x = borrow(6)", _Branch("side == 0", "x = issue(7)"), "mountTray(x)")),
        _Card("shifted-tray", "unknown", (),
              ("x = issue(8)", _Branch("flag == 0", "join(x + 1)"))),
    ),
    "deadline": (
        _Card("short-wait", "present", (0, 1, 0, 1),
              ("x = issue(1)", _Branch("side != 0", "limit(x)"))),
        _Card("cancelled-wait", "present", (0, 0, 1, 1),
              ("x = issue(2)", "copy = x", "limit(x)", _Branch("flag == 0", "unlimit(copy)"))),
        _Card("two-timers", "absent", (1, 1, 1, 1),
              ("x = issue(3)", "other = issue(4)", "limit(x)", "limit(other)",
               _Branch("flag != 0", "x = other"))),
        _Card("retained-timer", "absent", (1, 1, 1, 1),
              ("x = issue(5)", "other = issue(5)", "limit(x)",
               _Branch("side == 0", "unlimit(other)", "limit(other)"))),
        _Card("unknown-sketch", "unknown", (),
              ("x = issue(6)", _Branch("flag != 0", "limit(x)"), "drySheet(x)")),
        _Card("shifted-sketch", "unknown", (),
              ("x = issue(7)", "limit(x)", _Branch("side != 0", "unlimit(x + 2)"))),
    ),
}

_HELDOUT = {
    "pool": (
        _Card("separate-racks", "present", (1, 0, 0, 1),
              ("a = issue(1)", "b = issue(1)", "x = a",
               _Branch("flag == 0", "join(a)", "join(b)"), _Branch("side != 0", "x = b"))),
        _Card("lost-loan", "present", (1, 1, 0, 1),
              ("x = borrow(2)", "saved = x", _Branch("flag != 0", "x = issue(3)"),
               _Branch("side != 0", "x = saved"))),
        _Card("matched-rack", "absent", (1, 1, 1, 1),
              ("a = issue(4)", "b = issue(5)", "x = a",
               _Branch("side == 0", "join(a)", "join(b)"), _Branch("side != 0", "x = b"))),
        _Card("returned-panel", "absent", (1, 1, 1, 1),
              ("x = issue(6)", "saved = x", _Branch("flag == 0", "x = borrow(7)"),
               _Branch("flag != 0", "join(saved)"))),
        _Card("unlisted-panel", "unknown", (),
              ("x = issue(8)", _Branch("flag != 0", "join(x)", "x = sparePanel(x)"))),
        _Card("adjusted-panel", "unknown", (),
              ("x = borrow(9)", "a = x", _Branch("side == 0", "x = a + 1", "join(a)"))),
    ),
    "deadline": (
        _Card("split-timer", "present", (0, 1, 1, 0),
              ("a = issue(1)", "b = issue(2)", "x = a",
               _Branch("flag == 0", "limit(b)", "limit(a)"), _Branch("side != 0", "x = b"))),
        _Card("restored-wait", "present", (1, 1, 1, 0),
              ("x = issue(3)", "saved = x", "limit(saved)", _Branch("side != 0", "unlimit(x)"),
               _Branch("flag == 0", "limit(saved)"))),
        _Card("paired-clock", "absent", (1, 1, 1, 1),
              ("x = issue(4)", "other = issue(5)", _Branch("flag == 0", "x = other"),
               _Branch("flag != 0", "limit(x)", "limit(other)"))),
        _Card("restarted-clock", "absent", (1, 1, 1, 1),
              ("x = issue(6)", "alias = x", "limit(x)", _Branch("side == 0", "unlimit(alias)"),
               _Branch("side == 0", "limit(x)"))),
        _Card("unlisted-clock", "unknown", (),
              ("x = issue(7)", _Branch("side == 0", "limit(x)", "x = newSketch(x)"))),
        _Card("adjusted-clock", "unknown", (),
              ("x = issue(8)", "a = x", _Branch("flag == 0", "limit(a)", "limit(a + 1)"))),
    ),
}


def _options(model):
    options = dict(model="typestate", acquire="issue", release="retire", use="color",
                   branches="zero-tests", allowed=2)
    if model == "pool":
        options.update(transitions={"join": [1, 1]}, otherAcquire="borrow")
    else:
        options.update(transitions={"limit": [1, 1], "unlimit": [0, 0]})
    return options


def _render(lang, options, card):
    py, go = lang == "python", lang == "go"
    suffix = "" if py or go else ";"
    prefix = "    " if lang == "java" else ""
    indent = prefix + "    "
    lines = [("#" if py else "//") + f" 画室 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    if go:
        lines.append("package sketch")
    acquisitions = ["issue"]
    if "otherAcquire" in options:
        acquisitions.append(options["otherAcquire"])
    for name in (*acquisitions, "retire", "color", *options["transitions"]):
        returns = name in acquisitions
        lines.append(prefix + _header(lang, name, "v", returns))
        if returns:
            lines.append(indent + "return v" + suffix)
        elif py:
            lines.append(indent + "pass")
        if not py:
            lines.append(prefix + "}")
        lines.append("")
    lines.append(prefix + _header(lang, "paint", "flag side", False))
    reassigned = {arm.partition(" = ")[0] for step in card.steps if isinstance(step, _Branch)
                  for arm in (step.yes, step.no) if " = " in arm}
    for step in card.steps:
        if isinstance(step, _Branch):
            if py:
                header = f"if {step.test}:"
            elif go or lang == "rust":
                header = f"if {step.test} {{"
            else:
                header = f"if ({step.test}) {{"
            lines.extend([indent + header, indent + "    " + step.yes + suffix])
            if step.no:
                lines.append(indent + ("else:" if py else "} else {"))
                lines.append(indent + "    " + step.no + suffix)
            if not py:
                lines.append(indent + "}")
        else:
            target, assign, value = step.partition(" = ")
            if assign and not py:
                if go:
                    step = f"{target} := {value}"
                elif lang == "rust":
                    step = ("let mut " if target in reassigned else "let ") + step
                elif lang in {"java", "c", "cpp"}:
                    step = "int " + step
                else:
                    step = "let " + step
            lines.append(indent + step + suffix)
    call = "color(x)"
    lines.append(indent + call + suffix)
    if not py:
        lines.append(prefix + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, cards in models.items():
                for card in cards:
                    options = _options(model)
                    source, start, end = _render(lang, options, card)
                    rows.append({
                        "id": f"{lang}-{model}-{split}-{card.family}",
                        "file": f"Sketch.{ext}", "language": lang, "source": source,
                        "model": model, "split": split, "family": card.family,
                        "start": start, "end": end,
                        "group": "protection" if card.expected == "unknown" else "regular",
                        "expected": card.expected, "options": options, "states": list(card.states),
                    })
    return rows
