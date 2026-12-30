"""Single-file drawing exercises with source spans annotated at construction."""

import hashlib
import json
import re


_EXT = dict(java="java", python="py", javascript="js", typescript="ts",
            tsx="tsx", arkts="ets", c="c", cpp="cpp", go="go", rust="rs")


def _function(lang, name, args, result, *bindings):
    """Keep annotations until rendering. Bare calls are used for cycle cases."""
    prefix, suffix, parameter, local = {
        "python": ("def ", ":", "{}", ""),
        "javascript": ("function ", " {", "{}", "const "),
        "java": ("static int ", " {", "int {}", "int "),
        "c": ("int ", " {", "int {}", "int "),
        "cpp": ("int ", " {", "int {}", "int "),
        "go": ("func ", " int {", "{} int", "var "),
        "rust": ("fn ", " -> i32 {", "{}: i32", "let "),
    }.get(lang, ("function ", ": number {", "{}: number", "const "))
    params = ", ".join(parameter.format(arg) for arg in args.split())
    indent = "    " if lang == "java" else ""
    lines = [indent + prefix + name + "(" + params + ")" + suffix]
    terminator = "" if lang in ("python", "go") else ";"
    for binding in bindings:
        declaration = local if " = " in binding else ""
        lines.append(indent + "    " + declaration + binding + terminator)
    lines.append(indent + "    return " + result + terminator)
    if lang != "python":
        lines.append(indent + "}")
    return "\n".join(lines)


# Each plan gives functions in declaration order and the entry called by the
# drawing routines. @ marks a contributing token and ^ marks the selected read.
# Each root consumes the entry's first input. No labels depend on parsing code.
_PLANS = {
    "calibration": [
        ("stroke", [
            ("padEdge", "edge", "edge + @3"),
            ("stroke", "size", "^width", "width = padEdge(size)"),
        ]),
        ("frameEdge", [
            ("joinSides", "left right", "left + right"),
            ("frameEdge", "span", "^extent", "side = span",
             "extent = (joinSides(side, @4) + @4)"),
        ]),
        ("mapPoint", [
            ("takeAxis", "axis spare", "axis"),
            ("plotPoint", "offset", "^pixel", "pixel = takeAxis(offset, 7)"),
            ("mapPoint", "coord", "plotPoint(coord + @2)"),
        ]),
    ],
    "heldout": [
        ("drawArc", [
            ("growArc", "base", "base + @6"),
            ("arcLength", "radius gap", "growArc(radius) + gap"),
            ("drawArc", "scale", "^length", "length = arcLength(scale, scale)"),
        ]),
        ("drawTile", [
            ("topEdge", "height", "height + @2"),
            ("bottomEdge", "height", "height + height"),
            ("drawTile", "unit", "^total", "high = topEdge(unit)",
             "low = bottomEdge(@2)", "total = high + low"),
        ]),
        ("drawGrid", [
            ("columnSize", "extra cell", "cell + @5"),
            ("gridWidth", "pitch border", "^width", "step = columnSize(9, pitch)",
             "width = step + border"),
            ("drawGrid", "spacing", "gridWidth(spacing, spacing)"),
        ]),
    ],
}


def _drivers(entry, shape, mode):
    # Explicit alternatives preserve correlation between calls. A duplicated
    # formal in a plan still contributes its actual's source position only once.
    closed, opened = [
        (("paintLine", "", f"{entry}(@8)"),
         ("paintBand", "@thickness", f"{entry}(thickness)")),
        (("paintBox", "", f"{entry}(base)", "base = @4"),
         ("paintPanel", "@breadth", f"{entry}(base)", "base = breadth")),
        (("paintDot", "", f"{entry}(@1 + @1)"),
         ("paintMark", "@shift", f"{entry}(shift + @1)")),
    ][shape]
    return [[closed], [opened], [closed, opened]][mode]


def _cycle(plan, remote):
    funcs = list(plan)
    # The selected variable depends on this formal. Its incoming argument
    # reads the same formal again, either here or in the enclosing routine.
    index = -1 if remote else next(i for i, fn in enumerate(funcs) if fn[2][0] == "^")
    name, args, result, *bindings = funcs[index]
    actuals = ", ".join(args.split())
    if remote:
        funcs[index] = (name, args, f"{name}({actuals})", *bindings, result)
    else:
        funcs[index] = (name, args, result, f"{name}({actuals})", *bindings)
    return funcs


def _render(lang, funcs):
    raw = "\n\n".join(_function(lang, *fn) for fn in funcs) + "\n"
    if lang == "java":
        raw = "class Drawing {\n" + raw + "}\n"
    elif lang == "go":
        raw = "package drawing\n\n" + raw
    marks = {"@": [], "^": []}
    data = bytearray()
    cursor = 0
    for token in re.finditer(r"([@^])([A-Za-z0-9]+)", raw):
        data.extend(raw[cursor:token.start()].encode("utf-8"))
        start = len(data)
        data.extend(token[2].encode("utf-8"))
        marks[token[1]].append([start, len(data)])
        cursor = token.end()
    data.extend(raw[cursor:].encode("utf-8"))
    (selection,) = marks["^"]
    return data.decode("utf-8"), selection, marks["@"]


def cases():
    rows = []
    for lang, ext in _EXT.items():
        for split, plans in _PLANS.items():
            for n in range(11):
                guard = n >= 9
                shape = (2 if n == 10 else n % 3)
                entry, plan = plans[shape]
                if guard:
                    funcs = _cycle(plan, n == 10)
                    expected = "unknown"
                else:
                    mode = (n // 3 + shape) % 3
                    funcs = plan + _drivers(entry, shape, mode)
                    expected = ("literal-only", "parameter-component", "mixed")[mode]
                source, (start, end), leaves = _render(lang, funcs)
                family = f"vine-{split}-{n + 1:02}"
                rows.append(dict(id=f"{family}-{lang}", family=family, language=lang,
                                 split=split, group="protection" if guard else "regular",
                                 file="Drawing." + ext, source=source, start=start, end=end,
                                 expected=expected, leaves=None if guard else leaves))
    return sorted(rows, key=lambda row: row["id"])


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((data + "\n").encode("utf-8")).hexdigest()


def registration():
    rows = cases()
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "leaves")}
              for row in rows]
    labels = [{k: row[k] for k in ("id", "expected", "leaves")} for row in rows]
    return dict(cases=_digest(rows), inputs=_digest(inputs), labels=_digest(labels))
