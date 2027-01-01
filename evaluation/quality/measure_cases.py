"""Source and independent answer keys for small drawing calculations."""

import hashlib
import math

_EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", python="py", go="go", rust="rs", c="c", cpp="cpp", sql="sql")
_TYPED = {"typescript", "tsx", "arkts"}
_MAX = {"cyclomatic": 4, "halstead-volume": 20}
# Each tuple gives the expression, operator occurrences, distinct operators
# and distinct operands, counted by hand.
_FORMULAS = {
    "calibration": (
        ("span + span", 1, 1, 1),
        ("span * 2 + rise - 1", 3, 3, 4),
        ("span + rise + span + rise + 2", 4, 1, 3),
        ("span + rise + 2 + span - rise", 4, 2, 3),
        ("span * 2 + rise * 3 - 1", 4, 3, 5),
        ("span - 1 + span - 1 + span - 1", 5, 2, 2),
    ),
    "heldout": (
        ("(rise - 1) * span", 2, 2, 3),
        ("(rise + 3) * (span - 2)", 3, 3, 4),
        ("(rise + span) * (rise + span) * rise", 4, 2, 2),
        ("(rise + 2) * (span + 2) * span", 4, 2, 3),
        ("(rise - 2) * (span + 3) + 4", 4, 3, 5),
        ("(rise + rise) * (span + span) * (rise + span)", 5, 2, 2),
    ),
}


def _function(lang, name, lines):
    args = "span, rise"
    if lang in _TYPED:
        args = "span: number, rise: number"
    elif lang in {"java", "c", "cpp"}:
        args = "int span, int rise"
    elif lang == "go":
        args = "span, rise int"
    elif lang == "rust":
        args = "span: i32, rise: i32"
    signature = f"{name}({args})"
    body = "\n".join("    " + line for line in lines)
    if lang == "python":
        return f"def {signature}:\n{body}"
    prefix = dict(java="static int ", go="func ", rust="fn ", c="int ", cpp="int ")
    suffix = dict(go=" int", rust=" -> i32")
    head = prefix.get(lang, "function ") + signature
    head += ": number" if lang in _TYPED else suffix.get(lang, "")
    return head + " {\n" + body + "\n}"


def _statement(lang, value):
    return "return " + value + ("" if lang in {"go", "python"} else ";")


def _wrap(lang, text):
    if lang == "java":
        return "class Sketch {\n" + text + "\n}\n"
    if lang == "go":
        return "package sketch\n\n" + text + "\n"
    return text + "\n"


def _sql(selection):
    return "SELECT ~" + selection + "~ AS pixels FROM (SELECT 8 AS span, 6 AS rise) AS canvas;\n"


def _extra(lang, axis, index):
    """Out-of-scope constructs in an otherwise conventional function."""
    if lang in {"c", "cpp"}:
        options = (
            "goto paint;\npaint: (void)0;",
            "switch (X) { case 0: return 1; default: break; }",
        )
    elif lang == "go":
        options = ("switch X { case 0: return 1 }", "shade := func() int { return X }\n_ = shade()")
    elif lang == "rust":
        options = ("match X { 0 => return 1, _ => () }", "let shade = || X;\nlet _ = shade();")
    elif lang == "python":
        options = ("try:\n    pass\nfinally:\n    pass", "def shade():\n    return X")
    elif lang == "java":
        options = ("try { } finally { }", "java.util.function.IntSupplier shade = () -> X;")
    else:
        typed = ": number" if lang in _TYPED else ""
        options = ("try { } finally { }", f"const shade = (){typed} => {{ return X; }};")
    return options[index].replace("X", axis).splitlines()


def _branches(lang, split, number):
    descending = split == "heldout"
    axis, op = ("rise", ">") if descending else ("span", "<")
    d = number + 1 if number < 6 else 4
    tests = [f"{axis} {op} {18 - i if descending else i + 2}" for i in range(d)]
    if lang == "sql":
        base = "CASE"
        if number == 6:
            base += " " + axis
            tests = [str(i + 1) for i in range(d)]
        elif number == 7:
            tests[0] = f"{axis} {op} (SELECT 7)"
        arms = [f"  WHEN {test} THEN {i + 1}" for i, test in enumerate(tests)]
        template = _sql("\n".join([base, *arms, "  ELSE 9", "END"]))
    else:
        lines = _extra(lang, axis, number - 6) if number >= 6 else []
        python = lang == "python"
        pad = ""
        for i, test in enumerate(tests):
            if lang not in {"python", "go", "rust"}:
                test = "(" + test + ")"
            lines.append(pad + "if " + test + (":" if python else " {"))
            lines.append(pad + "    " + _statement(lang, str(i + 1)))
            if descending:
                lines.append(pad + ("else:" if python else "} else {"))
                pad += "    "
            elif not python:
                lines.append("}")
        lines.append(pad + _statement(lang, "9"))
        if descending and not python:
            lines.extend("    " * i + "}" for i in reversed(range(d)))
        name = "shadeHeight" if descending else "shadeWidth"
        template = _wrap(lang, "~" + _function(lang, name, lines) + "~")
    if number >= 6:
        return template, None, "unknown"
    counts = dict(decisions=d, complexity=1 + d)
    return template, counts, "over-limit" if d + 1 > _MAX["cyclomatic"] else "within-limit"


def _volume(lang, split, number):
    held = split == "heldout"
    helper = ""
    lines = []
    counts, expected = None, "unknown"
    if number < 6:
        expr, k, a, b = _FORMULAS[split][number]
        length, vocabulary = 2 * k + 1, a + b
        counts = dict(operators=k, operands=k + 1, distinctOperators=a,
                      distinctOperands=b, length=length, vocabulary=vocabulary)
        over = length * math.log2(vocabulary) > _MAX["halstead-volume"]
        expected = "over-limit" if over else "within-limit"
    else:
        if lang == "sql":
            atom = "ABS(span)" if number == 6 else "(SELECT 3)"
        elif number == 6:
            helper = _function(lang, "stroke", [_statement(lang, "rise")]) + "\n\n"
            atom = "stroke(span, rise)"
        else:
            lines.append({
                "python": "inks = [2, 3]", "go": "inks := [2]int{2, 3}",
                "rust": "let inks = [2, 3];", "java": "int[] inks = {2, 3};",
                "c": "int inks[] = {2, 3};", "cpp": "int inks[] = {2, 3};",
                "arkts": "const inks: number[] = [2, 3];",
            }.get(lang, "const inks = [2, 3];"))
            atom = "inks[0]"
        expr = f"(rise + 2) * ({atom} - 1)" if held else f"{atom} + rise * 2"
    if lang == "sql":
        template = _sql(expr)
    else:
        lines.append(_statement(lang, "~" + expr + "~"))
        template = _wrap(lang, helper + _function(lang, "area" if held else "width", lines))
    return template, counts, expected


def cases():
    rows = []
    for lang, ext in _EXT.items():
        for metric, make in (("cyclomatic", _branches), ("halstead-volume", _volume)):
            for split in _FORMULAS:
                if metric == "cyclomatic":
                    family = "height-bands" if split == "heldout" else "width-bands"
                else:
                    family = "products" if split == "heldout" else "sums"
                for number in range(8):
                    template, counts, expected = make(lang, split, number)
                    before, selected, after = template.split("~")
                    source = before + selected + after
                    start = len(before.encode("utf-8"))
                    end = start + len(selected.encode("utf-8"))
                    key = hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]
                    rows.append(dict(
                        id=f"measure-{metric}-{split}-{lang}-{key}",
                        file="Sketch." + ext, language=lang, source=source,
                        start=start, end=end, metric=metric, maximum=_MAX[metric],
                        family=family, split=split, expected=expected, counts=counts,
                        group="regular" if counts else "protection",
                    ))
    return sorted(rows, key=lambda row: row["id"])
