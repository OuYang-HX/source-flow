"""Render inert pencil exercises with the first issue call selected."""

from .helper_local_cases import _EXTENSIONS, _header


_LOCALS = {
    "first": ("x", "issue(1)"),
    "second": ("y", "issue(2)"),
    "alias": ("z", "x"),
    "copy": ("w", "copyOf(x)"),
}
_CALLS = {"close": "retire", "use": "color", "finish": "finish", "unknown": "unknown"}


def render(lang, steps):
    if lang not in _EXTENSIONS:
        raise ValueError("unsupported pencil language")
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    elif lang == "go":
        lines.append("package sketch")
    indent = "    " if lang == "java" else ""
    suffix = "" if py or lang == "go" else ";"
    decl = {"java": "int ", "c": "int ", "cpp": "int ", "rust": "let mut ",
            "go": "", "python": ""}.get(lang, "let ")
    assign = " := " if lang == "go" else " = "
    strict = lang in {"javascript", "typescript", "tsx", "arkts"}

    def statement(step):
        if step in _LOCALS:
            name, value = _LOCALS[step]
            return decl + name + assign + value
        if step == "return":
            return step
        op, *args = step.split()
        if op == "set":
            name, value = args
            return f"{name} = {value}"
        name, = args
        return f"{_CALLS[op]}({name})"

    def block(items, pad):
        if py and not items:
            lines.append(pad + "pass")
        for item in items:
            if isinstance(item, str):
                lines.append(pad + statement(item) + suffix)
                continue
            guard, yes, no = item
            if guard not in ("p0", "p1", "q0", "q1"):
                raise ValueError("invalid pencil guard")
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

    for name, body in (("copyOf", "return v"), ("finish", "retire(v)")):
        lines.append(indent + _header(lang, name, "v", name == "copyOf"))
        lines.append(indent + "    " + body + suffix)
        if not py:
            lines.append(indent + "}")
        lines.append("")
    lines.append(indent + _header(lang, "sketch", "p q", False))
    block(steps, indent + "    ")
    if not py:
        lines.append(indent + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(b"issue(1)")
    return source, start, start + len(b"issue(1)")
