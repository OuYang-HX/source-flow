"""Render inert palette exercises with a separate final observation."""


def render(lang, steps, role):
    py, java, go = lang == "python", lang == "java", lang == "go"
    lines = [("#" if py else "//") + f" 绘画课 · 画板配色 · {lang}"]
    if java:
        lines.append("class Sketch {")
    elif go:
        lines.append("package paint")
    outer = "    " if java else ""
    body = outer + "    "
    suffix = "" if py or go else ";"
    mapping = "java.util.HashMap<String,Object>" if java else "map[string]any" if go else "Record<string, number>"
    empty = f"new {mapping}()" if java else mapping + "{}" if go else "{}"
    types = {"m": mapping, "p": "bool" if go else "boolean"}

    def parameter(name):
        kind = types.get(name, "String" if java else "string")
        if py or lang == "javascript":
            return name
        if java:
            return f"{kind} {name}"
        return name + (" " if go else ": ") + kind

    def begin(name, params):
        args = ", ".join(parameter(key) for key in params)
        prefix = "def " if py else "func " if go else "static void " if java else "function "
        end = ":" if py else " {" if java or go or lang == "javascript" else ": void {"
        lines.append(f"{outer}{prefix}{name}({args}){end}")

    def finish():
        if not py:
            lines.append(outer + "}")
        lines.append("")

    def key(word):
        return f'"{word}"' if word in ("rim", "fill", "edge", "tag") else word

    def write(obj, name):
        return f"{obj}.put({name}, 1)" if java else f"{obj}[{name}] = 1"

    def block(items, pad):
        for item in items:
            if isinstance(item, tuple):
                flag, yes, no = item
                test = flag if py or go else f"({flag})"
                lines.append(f"{pad}if {test}" + (":" if py else " {"))
                block(yes, pad + "    ")
                if no:
                    lines.append(pad + ("else:" if py else "} else {"))
                    block(no, pad + "    ")
                if not py:
                    lines.append(pad + "}")
                continue
            if item == "return":
                statement = item
            else:
                action, obj, *args = item.split()
                if action == "put":
                    statement = write(obj, key(args[0]))
                elif action in ("move", "key"):
                    statement = f"{obj} = {key(args[0])}"
                else:
                    statement = f"{action}({obj}, {', '.join(map(key, args))})"
            lines.append(pad + statement + suffix)

    for name, params, statements in (
        ("send", ("m", "key"), (write("m", "key"),)),
        ("pair", ("m", "first", "second"), ("send(m, first)", "send(m, second)")),
        ("cycle", ("m", "key"), ("cycle(m, key)",)),
    ):
        begin(name, params)
        lines.extend(body + statement + suffix for statement in statements)
        finish()

    begin("sketch", ("a", "b", "p"))
    prefix = "" if py or go else "var " if java else "let "
    assign = " := " if go else " = "
    for name, value in (("x", empty), ("y", empty), ("z", "x"), ("k", "a"), ("h", "b")):
        lines.append(body + prefix + name + assign + value + suffix)
    block(steps, body)
    call = {"slot": "showSlot(x)", "batch": "showBoard(x)"}[role]
    start = len(("\n".join(lines) + "\n" + body).encode("utf-8"))
    lines.append(body + call + suffix)
    finish()
    if java:
        lines.append("}")
    return "\n".join(lines) + "\n", start, start + len(call.encode("utf-8"))
