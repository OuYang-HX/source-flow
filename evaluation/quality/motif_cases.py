"""Standalone drawing exercises. Annotations are removed before publication."""

import hashlib
import json
import re


_EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", python="py", go="go", rust="rs", c="c", cpp="cpp")
_TYPED = {"typescript", "tsx", "arkts"}
_LABELS = ("literal-only", "parameter-component", "mixed")

# Each pair lists the two live inputs of one call, in drawing order.
# @ marks a leaf occurrence, including when the same number appears twice.
_VECTORS = {
    "literal-only": (("@11", "@12"), ("@13", "@14")),
    "parameter-component": (("width", "@12"), ("@13", "height")),
    "mixed": (("@11", "@12"), ("width", "height")),
}

# Local binding followed by the selected argument. Axis is a template
# placeholder for the first live formal. The other live formal is depth.
_EXPRESSIONS = {
    "calibration": (
        ("axis & @31", "ink + (depth & @15)"),
        ("depth % @9", "(axis & @63) - ink"),
        ("axis ^ depth", "-(ink & @7)"),
        ("axis & @15", "(ink << @2) | (depth & @3)"),
    ),
    "heldout": (
        ("(depth & @63) >> @1", "(ink ^ axis) & @15"),
        ("axis & @7", "(depth & @31) * (ink + @1)"),
        ("(axis | depth) & @63", "(ink - @8) % @5"),
        ("depth & @7", "-((axis & @15) + (ink * @3))"),
    ),
}


def _function(lang, name, args, body):
    def parameter(arg):
        if lang in _TYPED:
            return arg + ": number"
        if lang == "go":
            return arg + " int"
        if lang == "rust":
            return arg + ": i32"
        if lang in {"java", "c", "cpp"}:
            return "int " + arg
        return arg

    signature = name + "(" + ", ".join(map(parameter, args)) + ")"
    if lang == "python":
        return "def " + signature + ":\n" + "\n".join(
            "    " + line for line in body or ["pass"])
    prefix = {"java": "static void ", "go": "func ", "rust": "fn ",
              "c": "void ", "cpp": "void "}.get(lang, "function ")
    header = prefix + signature + (": void" if lang in _TYPED else "")
    return header + " {\n" + "".join("    " + line + "\n" for line in body) + "}"


def _local(lang, name, expr, mutable=False):
    if lang == "python":
        return f"{name} = {expr}"
    if lang == "go":
        return f"{name} := {expr}"
    if lang == "rust":
        prefix = "let mut " if mutable else "let "
    elif lang in {"c", "cpp", "java"}:
        prefix = "int "
    else:
        prefix = "let " if mutable else "const "
    return f"{prefix}{name} = {expr};"


def _guard(lang, index, axis, stop):
    if index == 0:
        array = {
            "java": "int[] tones = {4, 9};",
            "c": "int tones[] = {4, 9};",
            "cpp": "int tones[] = {4, 9};",
            "go": "tones := [2]int{4, 9}",
            "rust": "let tones = [4, 9];",
            "python": "tones = [4, 9]",
            "arkts": "const tones: number[] = [4, 9];",
        }.get(lang, "const tones = [4, 9];")
        key = "(depth & 1) as usize" if lang == "rust" else "depth & 1"
        return [array, _local(lang, "ink", f"tones[{key}]"), "mark(~ink~)" + stop]
    body = [_local(lang, "ink", axis + " & 15", True),
            _local(lang, "step", "depth & 3", True)]
    header = {"python": "while step > 0:", "go": "for step > 0 {",
              "rust": "while step > 0 {"}.get(lang, "while (step > 0) {")
    update = "ink + step" if index == 1 else "(ink ^ step) * 2"
    body.extend([header, "    ink = " + update + stop, "    step = step - 1" + stop])
    if lang != "python":
        body.append("}")
    return body + ["mark(~ink~)" + stop]


def _drawing(lang, split, label, index):
    stop = "" if lang in {"python", "go"} else ";"
    straight = split == "calibration"
    axis = "across" if straight else "rise"
    if label == "unknown":
        body = _guard(lang, index, axis, stop)
    else:
        binding, selected = (s.replace("axis", axis) for s in _EXPRESSIONS[split][index])
        body = [_local(lang, "ink", binding), "mark(~" + selected + "~)" + stop]
    functions = [_function(lang, "mark", ["tone"], []),
                 _function(lang, "stamp", ["across", "rise", "depth"], body)]
    args = ["x", "y", "z"]
    if straight:
        functions.append(_function(lang, "line", args, [
            _local(lang, "offset", "z"), "stamp(offset, x, y)" + stop]))
    else:
        functions.extend([
            _function(lang, "edge", args, ["stamp(y, z, x)" + stop]),
            _function(lang, "arc", args, [
                _local(lang, "offset", "y"), "stamp(z, x, offset)" + stop]),
        ])
    first, last = _VECTORS.get(label, _VECTORS["parameter-component"])
    a, b = first
    c, d = last
    if straight:
        calls = [f"line(pad, {b}, {a})", f"line(88, {d}, {c})"]
    else:
        calls = [f"edge({b}, pad, {a})", f"arc({c}, {d}, 88)"]
    prefix = "@" if label in {"parameter-component", "mixed"} else ""
    functions.append(_function(lang, "draw", [prefix + "width", prefix + "height", "pad"],
                               [call + stop for call in calls]))
    source = "\n\n".join(functions) + "\n"
    if lang == "java":
        source = "class Motif {\n" + source + "}\n"
    if lang == "go":
        source = "package motif\n\n" + source
    return source


def _render(template):
    # ASCII only. Count positions after removing annotation characters.
    source = ""
    bounds, leaves = [], []
    cursor = 0
    for match in re.finditer(r"~|@([a-z]+|[0-9]+)", template):
        source += template[cursor:match.start()]
        cursor = match.end()
        token = match.group(1)
        if token is None:
            bounds.append(len(source))
        else:
            leaves.append([len(source), len(source) + len(token)])
            source += token
    source += template[cursor:]
    start, end = bounds
    assert source.isascii() and "@" not in source and start < end
    return source, start, end, leaves


def cases():
    rows = []
    for lang, ext in _EXT.items():
        for split, expressions in _EXPRESSIONS.items():
            family = "line" if split == "calibration" else "edge-arc"
            for number in range(15):
                protection = number >= 12
                label = "unknown" if protection else _LABELS[number // 4]
                template = _drawing(lang, split, label, number % len(expressions))
                source, start, end, leaves = _render(template)
                key = hashlib.sha256(source.encode("ascii")).hexdigest()[:16]
                rows.append(dict(
                    id=f"motif-{split}-{lang}-{key}", language=lang,
                    file="Motif." + ext, source=source, start=start, end=end,
                    split=split, family=family,
                    group="protection" if protection else "regular",
                    expected=label, leaves=None if protection else leaves,
                ))
    return sorted(rows, key=lambda row: row["id"])


def registration():
    rows = cases()

    def digest(fields):
        projection = [{key: row[key] for key in fields.split()} for row in rows]
        payload = json.dumps(projection, sort_keys=True, separators=(",", ":")) + "\n"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    return dict(count=len(rows),
                inputs_sha256=digest("id language file source start end split family"),
                labels_sha256=digest("id group expected leaves"))
