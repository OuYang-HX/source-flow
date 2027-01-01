"""Render classroom palette writes using integer board handles."""


def render(lang, steps, role):
    if lang not in ("c", "cpp", "rust"):
        raise ValueError("unsupported board language")
    rust = lang == "rust"
    lines = [f"// 绘画课 · 画板配色 · {lang}"]

    def parameter(name):
        if rust:
            kind = {"m": "i32", "p": "bool"}.get(name, "&str")
            return f"{name}: {kind}"
        prefix = {"m": "int ", "p": "_Bool " if lang == "c" else "bool "}
        return prefix.get(name, "const char *") + name

    def begin(name, params):
        args = ", ".join(map(parameter, params))
        lines.append(("fn " if rust else "void ") + f"{name}({args}) {{")

    def key(word):
        return f'"{word}"' if word in ("rim", "fill", "edge", "tag") else word

    def block(items, pad):
        for item in items:
            if isinstance(item, tuple):
                flag, yes, no = item
                if flag != "p":
                    raise ValueError("unsupported board condition")
                lines.append(pad + ("if p {" if rust else "if (p) {"))
                block(yes, pad + "    ")
                if no:
                    lines.append(pad + "} else {")
                    block(no, pad + "    ")
                lines.append(pad + "}")
                continue
            if item == "return":
                stmt = "return"
            else:
                action, obj, *args = item.split()
                if action in ("move", "key"):
                    stmt = f"{obj} = {key(args[0])}"
                else:
                    name = "stamp" if action == "put" else action
                    stmt = f"{name}({obj}, {', '.join(map(key, args))})"
            lines.append(pad + stmt + ";")

    for name, params, body in (
        ("send", ("m", "key"), ("put m key",)),
        ("pair", ("m", "first", "second"), ("send m first", "send m second")),
        ("cycle", ("m", "key"), ("cycle m key",)),
    ):
        begin(name, params)
        block(body, "    ")
        lines.extend(["}", ""])

    begin("sketch", ("a", "b", "p"))
    for name, value in (("x", "fresh()"), ("y", "fresh()"), ("z", "x"), ("k", "a"), ("h", "b")):
        prefix = "let mut " if rust else "int " if name in ("x", "y", "z") else "const char *"
        lines.append(f"    {prefix}{name} = {value};")
    block(steps, "    ")
    call = {"slot": "showSlot(x)", "batch": "showBoard(x)"}[role]
    lines.extend(["    " + call + ";", "}", ""])
    source = "\n".join(lines)
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())
