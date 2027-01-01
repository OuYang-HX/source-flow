"""Render a palette write through direct or argument-swapping helpers."""

from . import palette_cases


def render(lang, values, pos, new, held, guard=0):
    if lang not in palette_cases.EXT or guard not in (0, 1, 2):
        raise ValueError("unsupported brush sequence")
    py, java, rust = lang == "python", lang == "java", lang == "rust"
    typed = lang in ("typescript", "tsx", "arkts")
    outer = "    " if java else ""
    pad = outer + "    "
    suffix = "" if py or lang == "go" else ";"
    n = len(values)

    def parameter(name):
        if lang in ("c", "cpp"):
            return "int *" + name
        if java:
            return "int[] " + name
        if rust:
            return f"{name}: &mut [i32; {n}]"
        if lang == "go":
            return name + " []int"
        return name + (": number[]" if typed else "")

    def helper(name, params, body):
        head = {"java": "static void ", "python": "def ", "go": "func ", "rust": "fn ",
                "c": "void ", "cpp": "void "}.get(lang, "function ")
        tail = ":" if py else ": void {" if typed else " {"
        args = ", ".join(map(parameter, params))
        lines = [f"{outer}{head}{name}({args}){tail}"]
        lines.extend(pad + line for line in body)
        if not py:
            lines.append(outer + "}")
        return "\n".join(lines) + "\n\n"

    write = f"p[{pos}] = q[0]" + suffix
    if guard == 1:
        body = ["unknown(p, q)" + suffix]
    elif guard == 2:
        test = "q[0] != 0"
        if lang not in ("python", "go", "rust"):
            test = f"({test})"
        body = ["if " + test + (":" if py else " {"), "    " + write]
        if not py:
            body.append("}")
    else:
        body = [write]
    helpers = helper("tint", ("p", "q"), body)
    if held:
        helpers += helper("forward", ("t", "u"), ["tint(u, t)" + suffix])

    # Keep the existing draw declarations, array literals and selected read.
    ops = [("a", tuple(values)), ("b", (new,) + (7,) * (n - 1))]
    source, _, _ = palette_cases.render(lang, "shared", ops, ("a", 0), 0)
    prefix = {"java": "class Paint {\n", "go": "package paint\n\n"}.get(lang, "")
    source = prefix + helpers + source.removeprefix(prefix)
    name, args = ("forward", ("b", "a")) if held else ("tint", ("a", "b"))
    actuals = ", ".join(("&mut " if rust else "") + arg for arg in args)
    call = f"{pad}{name}({actuals}){suffix}\n"
    source = source.replace(pad + "return ", call + pad + "return ", 1)
    start = source.encode().rindex(b"a[0]")
    return source, start, start + len(b"a[0]")
