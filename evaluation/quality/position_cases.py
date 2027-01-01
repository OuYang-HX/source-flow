"""Inert drawing labels with hand-written matching rows (night 0, day 1)."""

_EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", python="py", go="go")

# Night, day, matching rows. The second block uses longer edge runs or a later cut.
_LABELS = {
    "relative": (
        (" ink ", "red ink", (1,)),
        (" sea sky", "sky sea ", (0, 1)),
        (" pen", "pen ", ()),
        (" wet ", "dry", ()),
        (" fog  mist ", "  fog", (0,)),
        ("sun ray  ", "  moon beam  ", (0, 1)),
        ("  fern  ", "leaf  ", ()),
        ("   ", "  ash ", ()),
    ),
    "absolute": (
        ("in~ky", "ink~y", (1,)),
        ("s~~ea", "sk~~y", (0, 1)),
        ("pe~n", "pi~n", ()),
        ("we~t", "dried", ()),
        ("fo~ggy", "fog~gy", (0,)),
        ("~su~n", "moo~n~", (0, 1)),
        ("fer~n", "lea~f", ()),
        ("shade", "ash~es", ()),
    ),
}


def _expression(language, model, cut, guard):
    value = "swatch(label, day)" if guard == "source" else "label"
    if model == "relative":
        if guard == "method":
            return "brush.trim(label)"
        if language == "go":
            expr = f"strings.TrimSpace({value})"
        else:
            method = "strip" if language == "python" else "trim"
            expr = f"{value}.{method}()"
    else:
        end = "edge(day)" if guard == "dynamic" else str(cut)
        if language in ("python", "go"):
            expr = f"{value}[:{end}] + {value}[{cut + 1}:]"
        else:
            method = "substring" if language == "java" else "slice"
            expr = f"{value}.{method}(0, {end}) + {value}.{method}({cut + 1})"
    if guard == "transform":
        return f"tint({expr}, day)"
    if guard == "suffix":
        return f"{expr} + accent(day)"
    return expr


def _render(language, night, day, expr):
    if language == "python":
        return (f'def sketch(day):\n    label = "{night}"\n    if day:\n'
                f'        label = "{day}"\n    out = {expr}\n    paint(out)\n')
    if language == "go":
        imports = 'import "strings"\n' if "strings.TrimSpace(" in expr else ""
        return (f'package palette\n{imports}func sketch(day bool) {{\n'
                f'    label := "{night}"\n    if day {{\n        label = "{day}"\n    }}\n'
                f'    out := {expr}\n    paint(out)\n}}\n')
    if language == "java":
        header, decl, close = "class Panel {\nstatic void sketch(boolean day) {", "String", "}\n"
    else:
        name = dict(typescript="sketch", tsx="panel", arkts="palette").get(language)
        header = f"function {name}(day: boolean): void {{" if name else "function sketch(day) {"
        decl, close = "let", ""
    return (f'{header}\n    {decl} label = "{night}";\n    if (day) {{\n'
            f'        label = "{day}";\n    }}\n    {decl} out = {expr};\n'
            f'    paint(out);\n}}\n{close}')


def cases() -> list[dict]:
    result = []
    for model, labels in _LABELS.items():
        special = "method" if model == "relative" else "dynamic"
        for language, ext in _EXT.items():
            for offset, split, guards in ((0, "calibration", ("source", "transform")),
                                          (4, "heldout", (special, "suffix"))):
                cut = 2 if offset == 0 else 3
                family = "trim" if model == "relative" else "third" if cut == 2 else "fourth"
                for index, guard in enumerate((None, None, None, None, *guards)):
                    night, day, matches = labels[offset + (2 if guard == "suffix" else index % 4)]
                    if guard:
                        night, day = day, night
                    expr = _expression(language, model, cut, guard)
                    source = _render(language, night, day, expr)
                    start = source.encode("ascii").index(b"paint(out)")
                    result.append({
                        "id": f"{split}-{model}-{language}-{index}",
                        "file": f"Panel.{ext}", "language": language, "source": source,
                        "model": model, "token": " " if model == "relative" else "~",
                        "split": split, "family": guard or family,
                        "start": start, "end": start + len(b"paint(out)"),
                        "argStart": start + len(b"paint("), "argEnd": start + len(b"paint(out"),
                        "group": "protection" if guard else "regular",
                        "expected": "unknown" if guard else "present" if matches else "absent",
                        "matching": None if guard else list(matches),
                    })
    return result
