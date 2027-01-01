"""Render inert drawing lessons and select the single observation call."""

from .helper_local_cases import _EXTENSIONS, _header


def render(lang, steps, sink):
    if lang not in _EXTENSIONS:
        raise ValueError("unsupported drawing language")
    if not sink.isascii() or not sink.isidentifier():
        raise ValueError("expected a simple drawing marker")
    py = lang == "python"
    java = lang == "java"
    strict = lang in ("javascript", "typescript", "tsx", "arkts")
    lines = [("#" if py else "//") + f" 绘画课 · 调色盘 · {lang}"]
    if java:
        lines.append("class Sketch {")
    elif lang == "go":
        lines.append("package sketch")
    indent = "    " if java else ""
    body = indent + "    "
    suffix = "" if py or lang == "go" else ";"
    call = f"{sink}(x, y)"
    selected = None

    def condition(name, zero):
        op = "==" if zero else "!="
        test = f"{name} {op}{'=' if strict else ''} 0"
        if lang not in ("python", "go", "rust"):
            test = f"({test})"
        return "if " + test + (":" if py else " {")

    def block(items, pad):
        nonlocal selected
        if py and not items:
            lines.append(pad + "pass")
        for item in items:
            if isinstance(item, tuple):
                guard, yes, no = item
                if len(guard) != 2 or guard[0] not in "upqxy" or guard[1] not in "01":
                    raise ValueError("invalid drawing guard")
                lines.append(pad + condition(guard[0], guard[1] == "0"))
                block(yes, pad + "    ")
                if no:
                    lines.append(pad + ("else:" if py else "} else {"))
                    block(no, pad + "    ")
                if not py:
                    lines.append(pad + "}")
                continue
            if item == "observe":
                if selected is not None:
                    raise ValueError("duplicate observation")
                selected = len(lines), pad
                statement = call
            elif item == "return":
                statement = item
            else:
                name, _, expr = item.partition("=")
                if name not in ("x", "y") or not expr.strip():
                    raise ValueError("invalid drawing assignment")
                statement = f"{name} = {expr.strip()}"
            lines.append(pad + statement + suffix)

    for name, params, result in (("mirror", "a", "a"), ("pool", "a b", "a + b"),
                                 ("cancel", "a", "a - a"), ("pick", "a b", "a"),
                                 ("cycle", "a", "cycle(a)")):
        lines.append(indent + _header(lang, name, params, True))
        if name == "pick":
            lines.append(body + condition("a", True))
            lines.append(body + "    return b" + suffix)
            if not py:
                lines.append(body + "}")
        lines.append(body + "return " + result + suffix)
        if not py:
            lines.append(indent + "}")
        lines.append("")

    lines.append(indent + _header(lang, "sketch", "u p q", False))
    prefix = {"python": "", "go": "", "rust": "let mut ", "java": "int ",
              "c": "int ", "cpp": "int "}.get(lang, "let ")
    assign = " := " if lang == "go" else " = "
    for name, value in (("x", 0), ("y", 1)):
        lines.append(f"{body}{prefix}{name}{assign}{value}{suffix}")
    block(steps, body)
    if not py:
        lines.append(indent + "}")
    if java:
        lines.append("}")
    if selected is None:
        raise ValueError("missing observation")
    row, pad = selected
    source = "\n".join(lines) + "\n"
    start = len(("\n".join(lines[:row]) + "\n" + pad).encode("utf-8"))
    return source, start, start + len(call.encode("utf-8"))
