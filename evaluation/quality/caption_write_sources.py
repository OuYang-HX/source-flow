"""Render drawing captions and select the final materialized text."""


def render(lang, steps):
    py, java = lang == "python", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    if not (py or java or typed or lang == "javascript"):
        raise ValueError("unsupported caption language")
    lines = [("#" if py else "//") + f" 画室题字 · {lang}"]
    if java:
        lines.append("class Caption {")
    indent = "    " if java else ""
    empty = "new StringBuilder()" if java else "[]"
    append = "append" if java or py else "push"

    def variable(name, text=False):
        if java:
            return ("String " if text else "StringBuilder ") + name
        if typed:
            return name + (": string" if text else ": string[]")
        return name

    def declare(name, expr, text=False):
        prefix = "" if py or java else "let "
        return prefix + variable(name, text) + " = " + expr

    def function(name, containers, texts, body):
        params = [variable(p) for p in containers] + [variable(p, True) for p in texts]
        signature = f"{name}({', '.join(params)})"
        if py:
            lines.append(f"def {signature}:")
        else:
            head = "static void " if java else "function "
            result = ": void" if typed else ""
            lines.append(indent + head + signature + result + " {")
        lines.extend(indent + "    " + stmt + ("" if py else ";") for stmt in body)
        if not py:
            lines.append(indent + "}")
        lines.append("")

    def materialize(name):
        if py:
            return f'"".join({name})'
        return name + (".toString()" if java else '.join("")')

    function("put", ("dst",), ("v",),
             [declare("fresh", "dst"), f"fresh.{append}(v)"])
    function("wrap", ("dst",), ("v",),
             ['put(dst, "前")', "put(dst, v)", 'put(dst, "后")'])
    function("both", ("left", "right"), ("x", "y"),
             ["put(left, x)", "put(right, y)"])
    function("cycle", ("dst",), ("v",), ["cycle(dst, v)"])

    body = [declare("a", empty), declare("b", empty), declare("c", "a")]
    for step in steps:
        op, name, *rest = step.split()
        args = ['"固定文字"' if value == "k" else value for value in rest]
        if op == "push":
            body.append(f"{name}.{append}({args[0]})")
        elif op in ("put", "wrap", "both", "cycle", "opaque"):
            body.append(f"{op}({', '.join([name, *args])})")
        elif op == "set":
            body.append(f"{name} = {args[0]}")
        elif op == "new":
            body.append(f"{name} = {empty}")
        elif op == "save":
            body.append(declare(name, materialize(args[0]), text=True))
        else:
            raise ValueError("unsupported caption step")
    target = materialize("a")
    body.append(f"draw({target})")
    function("sketch", (), ("p",), body)
    if java:
        lines.append("}")
    source = "\n".join(lines).rstrip() + "\n"
    start = source.encode().rindex(target.encode())
    return source, start, start + len(target.encode())
