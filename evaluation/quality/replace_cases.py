"""Inert palette labels. Matching row numbers are hand-written, never inferred."""

_EXT = dict(java="java", python="py", javascript="js", typescript="ts",
            tsx="tsx", arkts="ets", go="go")
_LANGUAGES = dict(collapse=tuple(_EXT), first=tuple(k for k in _EXT if k != "java"),
                  partial=("python", "go"))

# Night label, day label, search text, replacement, matching rows.
# Each block of four has two hits and two misses.
_LABELS = {
    "collapse": (
        ("ink:x", "red:x:sky", "x", "", (1,)),
        ("sea:y:sun", "sun:y:sea", "y", "", (0, 1)),
        ("pen:x", "pen:xblue:", "x", "", ()),
        ("wet:q:dry", "dry:q:wet", "r", "", ()),
        ("fern:pad:oak", "leaf:pad", "pad", "", (0,)),
        ("fog:dot:mist", "sun:dotdot:ray", "dot", "", (0, 1)),
        ("ash:barl:tan", "tan:bar:ash", "barn", "", ()),
        ("oil:lip:ink", "wax:lip:clay", "lip:", "", ()),
    ),
    "first": (
        ("pen::tip", "pen::tip::red", "::", "", (1,)),
        ("sea::ice::sky", "sea::fog::ice::sky", "::", "", (0, 1)),
        ("blue", "blue::wash", "::", "", ()),
        ("::ink", "ink::", "::", "", ()),
        ("ash::leaf::oak", "ash::leaf", "::", "and", (0,)),
        ("::ray::", "sun::ray::gold", "::", "or", (0, 1)),
        ("fern::lime", "fern:lime", "::", "on", ()),
        ("sand::", "::shell", "::", "by", ()),
    ),
    "partial": (
        ("sea::ice::sky", "sea::ice::sky::sun", "::", "", (1,)),
        ("::ink::tip::", "red::ink::tip::pen::lid", "::", "", (0, 1)),
        ("oak::ash", "oak::ash::elm", "::", "", ()),
        ("::wax::", "oil", "::", "", ()),
        ("leaf::ash::elm::bud", "leaf::ash::elm", "::", "or", (0,)),
        ("::fog::sky::sea", "fog::sky::sea::", "::", "by", (0, 1)),
        ("sun::sky::", "::sun::sky", "::", "and", ()),
        ("red:pen", "red::pen::cap", "::", "on", ()),
    ),
}


def _expression(language, model, search, replacement, guard):
    old = '""' if guard == "empty" else "swatch()" if guard == "search" else f'"{search}"'
    new = "shade()" if guard == "replacement" else f'"{replacement}"'
    limited = model != "collapse"
    counted = limited and language in ("go", "python")
    count = "limit()" if guard == "external" and counted else "1" if model == "first" else "2"
    args = f"{old}, {new}" + (f", {count}" if counted else "")
    value = "tint(label, day)" if guard == "external" and not counted else "label"
    if language == "go":
        method = "Replace" if limited else "ReplaceAll"
        return f"strings.{method}({value}, {args})"
    method = "replace" if limited or language in ("java", "python") else "replaceAll"
    return f"{value}.{method}({args})"


def _render(language, night, day, expression):
    if language == "python":
        return (f'def sketch(day):\n    label = "{night}"\n    if day:\n'
                f'        label = "{day}"\n    out = {expression}\n    paint(out)\n')
    if language == "go":
        return ('package palette\nimport "strings"\nfunc sketch(day bool) {\n'
                f'    label := "{night}"\n    if day {{\n        label = "{day}"\n    }}\n'
                f'    out := {expression}\n    paint(out)\n}}\n')
    if language == "java":
        header, decl, close = "class Panel {\nstatic void sketch(boolean day) {", "String", "}\n"
    else:
        name = dict(typescript="sketch", tsx="panel", arkts="palette").get(language)
        header = f"function {name}(day: boolean): void {{" if name else "function sketch(day) {"
        decl, close = "let", ""
    return (f'{header}\n    {decl} label = "{night}";\n    if (day) {{\n'
            f'        label = "{day}";\n    }}\n    {decl} out = {expression};\n'
            f'    paint(out);\n}}\n{close}')


def cases() -> list[dict]:
    result = []
    for model, labels in _LABELS.items():
        for language in _LANGUAGES[model]:
            for offset, split, guards in ((0, "calibration", ("empty", "search")),
                                          (4, "heldout", ("replacement", "external"))):
                block = labels[offset:offset + 4]
                for index, guard in enumerate((None, None, None, None, *guards)):
                    night, day, old, new, matches = block[index % 4]
                    if guard:
                        night, day = day, night
                    expression = _expression(language, model, old, new, guard)
                    source = _render(language, night, day, expression)
                    start = source.encode().index(b"paint(out)")
                    result.append({
                        "id": f"{split}-{model}-{language}-{index}",
                        "file": f"Panel.{_EXT[language]}", "language": language, "source": source,
                        "model": model, "token": "::", "split": split,
                        "family": guard or ("substitution" if new else "deletion"),
                        "start": start, "end": start + len(b"paint(out)"),
                        "argStart": start + len(b"paint("), "argEnd": start + len(b"paint(out"),
                        "group": "protection" if guard else "regular",
                        "expected": "unknown" if guard else "present" if matches else "absent",
                        "matching": None if guard else list(matches),
                    })
    return result
