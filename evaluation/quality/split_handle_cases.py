"""Inert classroom markers. States are hand traced for 00, 01, 10, 11.

The first bit is flag, the second side. Each issue creates a distinct drawing
identity. The final color call inspects just the identity then bound to x.
"""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS, _header


class _If(NamedTuple):
    test: str
    yes: tuple
    no: tuple = ()


class _Drawing(NamedTuple):
    family: str
    expected: str
    states: tuple[int, ...]
    steps: tuple
    helper: tuple[str, str, tuple] | None = None


_SETS = {
    ("unpack", "calibration"): (
        _Drawing("paired-dots", "present", (1, 2, 0, 1), (
            "x = issue(1)",
            _If("flag == 0", ("unpack(x)",)),
            _If("side != 0", ("unpack(x)",)),
        )),
        _Drawing("saved-print", "present", (2, 2, 1, 1), (
            "x = issue(2)", "y = x",
            _If("flag != 0", ("x = issue(2)",)),
            "unpack(y)", "unpack(x)",
        )),
        _Drawing("alternate-edges", "absent", (1, 1, 1, 1), (
            "x = issue(3)",
            _If("flag == 0", ("unpack(x)",)),
            _If("flag != 0", ("unpack(x)",)),
        )),
        _Drawing("separate-panels", "absent", (0, 1, 0, 1), (
            "x = issue(4)", "y = issue(4)",
            _If("side == 0", ("unpack(y)",), ("unpack(x)",)),
            _If("side == 0", ("unpack(y)",)),
        )),
        _Drawing("missing-roller", "unknown", (), (
            "x = issue(5)", _If("flag == 0", ("rollInk(x)",)),
        )),
        _Drawing("shifted-sheet", "unknown", (), (
            "x = issue(6)", _If("side != 0", ("unpack(x + 1)",)),
        )),
    ),
    ("unpack", "heldout"): (
        _Drawing("folded-poster", "present", (0, 0, 2, 1), (
            "x = issue(7)",
            _If("flag != 0", (
                _If("side == 0", ("openSheet(x)",)),
                "openSheet(x)",
            )),
        ), ("openSheet", "sheet", ("unpack(sheet)",))),
        _Drawing("traced-patch", "present", (2, 1, 0, 0), (
            "x = issue(8)", "y = issue(9)",
            _If("flag == 0", ("x = y",)),
            "unpack(y)", _If("side == 0", ("unpack(y)",)),
        )),
        _Drawing("crossed-prints", "absent", (1, 1, 1, 1), (
            "x = issue(10)", "y = issue(10)",
            _If("flag == 0", ("lift(y)",), ("lift(x)",)),
            _If("flag == 0", ("lift(x)",), ("lift(y)",)),
        ), ("lift", "page", ("unpack(page)",))),
        _Drawing("fresh-border", "absent", (1, 1, 0, 0), (
            "x = issue(11)", "y = issue(12)",
            _If("side != 0", ("unpack(x)", "unpack(x)", "x = y")),
            _If("flag == 0", ("unpack(x)",)),
        )),
        _Drawing("missing-frame", "unknown", (), (
            "x = issue(13)", _If("side == 0", ("frameSheet(x)",)),
        ), ("frameSheet", "sheet", ("pressInk(sheet)",))),
        _Drawing("adjusted-print", "unknown", (), (
            "x = issue(14)", "y = x", _If("flag != 0", ("unpack(y + 2)",)),
        )),
    ),
    ("leave", "calibration"): (
        _Drawing("morning-pass", "present", (1, 2, 0, 2), (
            "x = issue(15)",
            _If("flag == 0", ("leave(x)",)),
            _If("side != 0", ("cancel(x)",)),
        )),
        _Drawing("guest-pass", "present", (2, 1, 2, 1), (
            "x = issue(16)", "y = x",
            _If("side != 0", ("y = issue(16)",)),
            "leave(x)", "cancel(y)",
        )),
        _Drawing("matched-pass", "absent", (0, 0, 2, 2), (
            "x = issue(17)",
            _If("flag != 0", ("leave(x)",)),
            _If("flag != 0", ("cancel(x)",)),
        )),
        _Drawing("other-studio", "absent", (0, 2, 0, 2), (
            "x = issue(18)", "y = issue(19)", "leave(y)",
            _If("side == 0", ("cancel(y)",), ("cancel(x)",)),
        )),
        _Drawing("missing-stamp", "unknown", (), (
            "x = issue(20)", _If("side == 0", ("stampPass(x)",)),
        )),
        _Drawing("offset-ticket", "unknown", (), (
            "x = issue(21)", _If("flag != 0", ("leave(x + 1)",)),
        )),
    ),
    ("leave", "heldout"): (
        _Drawing("shared-easel", "present", (0, 0, 2, 1), (
            "x = issue(22)", "y = issue(22)", "leave(y)",
            _If("flag != 0", ("x = y",)),
            _If("side == 0", ("closePass(y)",)),
        ), ("closePass", "ticket", ("cancel(ticket)",))),
        _Drawing("gallery-door", "present", (1, 0, 2, 0), (
            "x = issue(23)", "y = issue(24)",
            _If("side == 0", (
                "leave(x)", _If("flag != 0", ("cancel(x)",)),
            ), ("leave(y)",)),
        )),
        _Drawing("early-close", "absent", (2, 2, 0, 0), (
            "x = issue(25)", "y = issue(26)",
            _If("flag == 0", ("cancel(x)",)),
            _If("flag == 0", ("leave(x)",), ("leave(y)",)),
        )),
        _Drawing("evening-pass", "absent", (2, 2, 2, 0), (
            "x = issue(27)", "y = x",
            _If("side == 0", ("depart(y)",), (
                _If("flag == 0", ("cancel(x)",)),
            )),
        ), ("depart", "ticket", ("leave(ticket)", "cancel(ticket)"))),
        _Drawing("missing-punch", "unknown", (), (
            "x = issue(28)", _If("flag == 0", ("filePass(x)",)),
        ), ("filePass", "ticket", ("punchPass(ticket)",))),
        _Drawing("shifted-pass", "unknown", (), (
            "x = issue(29)", "y = x", _If("side != 0", ("cancel(y + 2)",)),
        )),
    ),
}


def _options(model):
    if model == "unpack":
        transitions, allowed = {"unpack": [1, 2, 2]}, 3
    else:
        transitions, allowed = {"leave": [1, 1, 2], "cancel": [2, 2, 2]}, 5
    return dict(model="typestate", acquire="issue", release="retire", use="color",
                branches="zero-tests", transitions=transitions, allowed=allowed)


def _render(lang, drawing, events):
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    if lang == "go":
        lines.append("package sketch")
    indent = "    " if lang == "java" else ""
    suffix = "" if py or lang == "go" else ";"

    def block(steps, pad, bound):
        for step in steps:
            if isinstance(step, _If):
                test = step.test
                if lang in {"javascript", "typescript", "tsx", "arkts"}:
                    test = test.replace("==", "===").replace("!=", "!==")
                if not py and lang not in {"go", "rust"}:
                    test = f"({test})"
                lines.append(f"{pad}if {test}" + (":" if py else " {"))
                block(step.yes, pad + "    ", bound)
                if step.no:
                    lines.append(pad + ("else:" if py else "} else {"))
                    block(step.no, pad + "    ", bound)
                if not py:
                    lines.append(pad + "}")
                continue
            name, assign, expr = step.partition(" = ")
            if assign and name not in bound:
                bound.add(name)
                if lang == "go":
                    step = f"{name} := {expr}"
                elif lang == "rust":
                    step = "let mut " + step
                elif lang in {"java", "c", "cpp"}:
                    step = "int " + step
                elif not py:
                    step = "let " + step
            lines.append(pad + step + suffix)

    def function(name, params, steps=(), returns=False):
        lines.append(indent + _header(lang, name, params, returns))
        block(steps, indent + "    ", set(params.split()))
        if py and not steps:
            lines.append("    pass")
        if not py:
            lines.append(indent + "}")
        lines.append("")

    function("issue", "v", ("return v",), True)
    for marker in ("retire", "color", *events):
        function(marker, "v")
    if drawing.helper:
        function(*drawing.helper)
    function("paint", "flag side", (*drawing.steps, "color(x)"))
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(b"color(x)")
    return source, start, start + len(b"color(x)")


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for (model, split), drawings in _SETS.items():
            for drawing in drawings:
                options = _options(model)
                source, start, end = _render(lang, drawing, options["transitions"])
                rows.append(dict(
                    id=f"{lang}-{model}-{split}-{drawing.family}", file=f"Sketch.{ext}",
                    language=lang, source=source, model=model, split=split, family=drawing.family,
                    start=start, end=end, group="protection" if drawing.expected == "unknown" else "regular",
                    expected=drawing.expected, options=options, states=list(drawing.states),
                ))
    return rows
