"""Finite label exercises. Source text is never run or parsed."""
from itertools import product

LANG = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", python="py")


def _families(lang):
    py = lang == "python"
    def choice(test, yes, no):
        return (f"({yes} if {test} else {no})" if py
                else f"({test} ? {yes} : {no})")

    neg = "not " if py else "!"
    both = " and " if py else " && "
    either = " or " if py else " || "
    a, b, c, d = "abcd"
    na, nb = neg + a, neg + b
    ab, union = a + both + b, a + either + b
    red, tan, sky = '"red"', '"tan"', '"sky"'
    first = choice(a, '"r"', '"re"')
    last = choice(a, '"ed"', '"d"')
    # Rows: arity, assignments/control statements, independent label formula.
    # Pairs declare a local. Triples select between two writes to that local.
    return [
        (1, [("ink", red), ("label", "(ink)")], lambda a: "red"),
        (1, [("label", choice(a, red, sky))], lambda a: "sky" if not a else "red"),
        (1, [("label", na, tan, tan)], lambda a: "tan"),
        (2, [("label", ab, sky, red)], lambda a,b: "red" if not a or not b else "sky"),
        (1, [("left", first), ("right", last), ("label", "left + right")],
         lambda a: "red"),
        (2, [("left", first), ("right", choice(b, '"ed"', '"d"')),
             ("label", "left + right")],
         lambda a,b: "red" if a == b else ("rd" if a else "reed")),
        (2, [("tone", union, red, sky), ("label", choice(union, "tone", red))],
         lambda a,b: "red"),
        (1, [("tone", choice(na, sky, tan)), ("label", '"dot" + tone')],
         lambda a: "dottan" if a else "dotsky"),
        (2, [("tone", choice(ab, tan, sky)), ("label", na + either + nb, tan, "tone")],
         lambda a,b: "tan"),
        (3, [("label", choice(a, choice(b, sky, tan), choice(c, sky, tan)))],
         lambda a,b,c: "sky" if (a and b) or (not a and c) else "tan"),
        (1, [("left", a, '"s"', '"sk"'), ("right", na, '"y"', '"ky"'),
             ("label", "(left + right)")], lambda a: "sky"),
        (2, [("exit", na), ("label", b, red, sky)],
         lambda a,b: None if not a else ("red" if b else "sky")),

        (3, [("exit", ab), ("tone", choice(b, tan, sky)),
             ("label", a + both + c, "tone", sky)], lambda a,b,c: None if a and b else "sky"),
        (3, [("exit", union), ("tone", c, tan, red), ("label", "tone + tone")],
         lambda a,b,c: None if a or b else ("tantan" if c else "redred")),
        (2, [("left", ab, '"t"', '"ta"'), ("copy", "(left)"),
             ("label", "copy + " + choice(nb + either + na, '"n"', '"an"'))],
         lambda a,b: "tan"),
        (4, [("tone", choice(ab, red, sky)), ("label", c + either + d, "tone", tan)],
         lambda a,b,c,d: "tan" if not c and not d else ("red" if a and b else "sky")),
        (3, [("tone", a + both + "(" + b + either + c + ")", red, sky),
             ("alt", choice(ab, "tone", red)), ("label", "alt + " + tan)],
         lambda a,b,c: "redtan"),
        (2, [("tone", a, red, tan), ("copy", "tone"),
             ("label", choice(nb, "copy + copy", "copy"))],
         lambda a,b: ("red" if a else "tan") * (1 if b else 2)),
        (4, [("tone", choice("(" + ab + ")" + either + "(" + c + both + d + ")", sky, tan)),
             ("label", "(" + d + both + c + ")" + either + "(" + b + both + a + ")",
              "tone", sky)], lambda a,b,c,d: "sky"),
        (3, [("left", first), ("right", b + both + c, '"ed"', '"d"'),
             ("label", '("pin" + left) + right')],
         lambda a,b,c: "pinred" if a == (b and c) else ("pinrd" if a else "pinreed")),

        (1, [("tone", choice(a, sky, tan)),
             ("label", "tone.upper()" if py else "tone.toUpperCase()")], None),
        (1, [("label", red), ("loop", a)], None),
        (2, [("tone", ab, red, sky),
             ("label", "tone.substring(0, 1)" if lang == "java" else "tone[0]")], None),
        (2, [("tone", choice(union, '" tan "', '" sky "')),
             ("label", "tone.strip()" if py else "tone.trim()")], None),
    ]


def _render(lang, arity, steps):
    java, py, js = lang == "java", lang == "python", lang == "javascript"
    typed = not (java or py or js)
    args = ", ".join(("boolean " if java else "") + name +
                     (": boolean" if typed else "") for name in "abcd"[:arity])
    lines = []
    depth = 0

    def emit(text):
        lines.append("    " * depth + text)

    if java:
        emit("class Palette {")
        depth += 1
        emit(f"static String paint({args}) {{")
    elif py:
        emit(f"def paint({args}):")
    else:
        emit(f"function paint({args})" + (": string" if typed else "") + " {")
    depth += 1
    end = "" if py else ";"
    for name, value, *arms in steps:
        if name in ("exit", "loop") or arms:
            if arms and not py:
                emit(("String " if java else "let ") + name + (": string" if typed else "") + ";")
            keyword = "while" if name == "loop" else "if"
            emit(keyword + (f" {value}:" if py else f" ({value}) {{"))
            depth += 1
            if arms:
                emit(name + " = " + arms[0] + end)
                depth -= 1
                emit("else:" if py else "} else {")
                depth += 1
                emit(name + " = " + arms[1] + end)
            elif name == "exit":
                emit('return "skip"' + end)
            else:
                emit('label = "sky"' + end)
                emit("break" + end)
            depth -= 1
            if not py:
                emit("}")
        else:
            prefix = "" if py else ("String " if java else "let ")
            emit(prefix + name + (": string" if typed else "") + " = " + value + end)
    emit("return label" + end)
    while depth and not py:
        depth -= 1
        emit("}")
    return "\n".join(lines) + "\n"


def cases():
    rows = []
    for lang, ext in LANG.items():
        for n, (arity, steps, oracle) in enumerate(_families(lang), 1):
            family = f"shade{n:02}"
            source = _render(lang, arity, steps)
            start = source.encode().rindex(b"return label") + len(b"return ")
            outputs, expected = None, "unknown"
            if oracle is not None:
                outputs = [oracle(*bits[::-1]) for bits in product((False, True), repeat=arity)]
                expected = "fixed" if len(set(outputs) - {None}) == 1 else "varies"
            rows.append(dict(id=family + "-" + lang, family=family,
                             file=family + "." + ext, language=lang, source=source,
                             start=start, end=start + 5,
                             split="calibration" if n <= 12 or n in (21, 22) else "heldout",
                             group="regular" if oracle else "protection",
                             expected=expected, inputs=arity, outputs=outputs))
    return rows
