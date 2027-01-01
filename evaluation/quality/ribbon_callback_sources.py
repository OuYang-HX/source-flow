"""Render classroom ribbon callbacks, selecting only the observe step."""

from .helper_local_cases import _EXTENSIONS, _header


def render(lang, steps):
    if lang not in _EXTENSIONS:
        raise ValueError("unsupported callback language")
    py = lang == "python"
    java = lang == "java"
    strict = lang in ("javascript", "typescript", "tsx", "arkts")
    lines = [("#" if py else "//") + f" 画带课 · {lang}"]
    if java:
        lines.append("class Sketch {")
    elif lang == "go":
        lines.append("package sketch")
    indent = "    " if java else ""
    suffix = "" if py or lang == "go" else ";"
    selected = None

    def listen(channel, callback):
        ref = "Sketch::" + callback if java else callback
        return f"listen({channel}, {ref})"

    def block(items, pad):
        nonlocal selected
        if py and not items:
            lines.append(pad + "pass")
        for item in items:
            if isinstance(item, tuple):
                guard, yes, no = item
                if guard not in ("p0", "p1", "q0", "q1"):
                    raise ValueError("invalid callback guard")
                op = "==" if guard[1] == "0" else "!="
                test = f"{guard[0]} {op}{'=' if strict else ''} 0"
                if lang not in ("python", "go", "rust"):
                    test = f"({test})"
                lines.append(pad + "if " + test + (":" if py else " {"))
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
                stmt = listen("2", "ink")
                selected = len(lines), pad, stmt
            elif item == "return":
                stmt = "return"
            else:
                name, channel = item.split()
                if channel not in ("1", "2", "3", "4"):
                    raise ValueError("invalid ribbon channel")
                if name in ("ink", "wash"):
                    stmt = listen(channel, name)
                elif name in ("send", "relay", "other", "opaque", "cycle"):
                    stmt = f"{name}({channel})"
                else:
                    raise ValueError("invalid callback step")
            lines.append(pad + stmt + suffix)

    for name, body in (("ink", ""), ("wash", ""), ("send", listen("v", "ink")),
                       ("relay", "send(v)"), ("other", listen("v", "wash")),
                       ("cycle", "cycle(v)")):
        lines.append(indent + _header(lang, name, "v", False))
        if body:
            lines.append(indent + "    " + body + suffix)
        elif py:
            lines.append("    pass")
        if not py:
            lines.append(indent + "}")
        lines.append("")

    lines.append(indent + _header(lang, "sketch", "p q", False))
    block(steps, indent + "    ")
    if not py:
        lines.append(indent + "}")
    if java:
        lines.append("}")
    if selected is None:
        raise ValueError("missing observation")
    row, pad, call = selected
    source = "\n".join(lines) + "\n"
    start = len(("\n".join(lines[:row]) + "\n" + pad).encode())
    return source, start, start + len(call.encode())
