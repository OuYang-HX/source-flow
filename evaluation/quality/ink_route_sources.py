"""Render drawing routes with the final draw call selected in UTF-8 bytes."""


def render(ext, steps, target):
    if ext not in ("java", "go", "js", "ts", "tsx", "ets", "py"):
        raise ValueError("unsupported drawing language")
    java, go, py = ext == "java", ext == "go", ext == "py"
    typed = ext in ("ts", "tsx", "ets")
    base = int(java)
    lines = []
    if java:
        lines.extend(["import java.util.Map;", "", "class Page {"])
    elif go:
        lines.extend(["package page", ""])

    def emit(text, depth=1):
        lines.append("    " * (base + depth) + text)

    def statement(text, depth=1):
        emit(text if py or go else text + ";", depth)

    def begin(name, objects, flags, returns=False):
        if java:
            result = "Map<String,Object>" if returns else "void"
            params = [f"Map<String,Object> {p}" for p in objects] + [f"boolean {p}" for p in flags]
            head = f"static {result} {name}"
        elif go:
            params = [f"{p} map[string]any" for p in objects] + [f"{p} bool" for p in flags]
            head = "func " + name
        elif typed:
            params = [f"{p}: any" for p in objects] + [f"{p}: boolean" for p in flags]
            head = "function " + name
        else:
            params = objects + flags
            head = ("def " if py else "function ") + name
        tail = ""
        if go and returns:
            tail = " map[string]any"
        elif typed:
            tail = ": any" if returns else ": void"
        emit(head + "(" + ", ".join(params) + ")" + tail + (":" if py else " {"), 0)

    def close():
        if not py:
            emit("}", 0)
        lines.append("")

    def branch(test, yes, no=None):
        emit(f"if {test}:" if py else f"if {test} {{" if go else f"if ({test}) {{")
        statement(yes, 2)
        if no is not None:
            emit("else:" if py else "} else {")
            statement(no, 2)
        if not py:
            emit("}")

    def write(obj, tone):
        return f'{obj}.put("ink", "{tone}")' if java else f'{obj}["ink"] = "{tone}"'

    def bind(name, rhs):
        decl = "var " if java else "" if py or go else "const "
        statement(decl + name + (" := " if go else " = ") + rhs)

    predicates = {p: p for p in ("x", "y", "!x", "!y", "true", "false")}
    if py:
        predicates.update({"!x": "not x", "!y": "not y", "true": "True", "false": "False"})

    begin("chooseTone", ("first", "second"), ("on",), returns=True)
    branch("on", "return first", "return second")
    close()

    begin("paintTone", ("obj",), ("on",))
    branch("on", write("obj", "gold"), write("obj", ""))
    close()

    begin("stampTone", ("obj",), ("on",))
    branch("on", "paintTone(obj, " + predicates["true"] + ")")
    close()

    begin("page", (), ("x", "y"))
    for obj, tone in (("a", "red"), ("b", "")):
        if java:
            bind(obj, "new java.util.HashMap<String,Object>()")
            statement(write(obj, tone))
        else:
            bind(obj, ("map[string]any" if go else "") + f'{{"ink": "{tone}"}}')

    for op, *args in steps:
        if op == "alias":
            bind(*args)
        elif op == "choose":
            name, first, second, pred = args
            bind(name, f"chooseTone({first}, {second}, {predicates[pred]})")
        elif op in ("paint", "stamp"):
            obj, pred = args
            statement(f"{op}Tone({obj}, {predicates[pred]})")
        elif op == "skip":
            branch(predicates[args[0]], "return")
        elif op == "opaque":
            statement(f"alter({args[0]})")
        else:
            raise ValueError("unsupported drawing step")

    call = f"draw({target})"
    statement(call)
    close()
    if java:
        lines.extend(["}", ""])
    src = "\n".join(lines)
    start = src.encode().rindex(call.encode())
    return src, start, start + len(call.encode())
