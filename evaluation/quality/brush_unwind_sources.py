"""Render inert classroom brush exercises, selecting the first issue(1)."""

from .helper_local_cases import _header


_LOCALS = {
    "first": ("x", "issue(1)"),
    "second": ("y", "issue(2)"),
    "alias": ("z", "x"),
    "copy": ("w", "copyOf(x)"),
}
_CALLS = {"close": "retire", "use": "color", "finish": "finish", "unknown": "unknown"}
_SCRIPTS = {"javascript", "typescript", "tsx", "arkts"}


def render(lang, steps):
    if lang not in _SCRIPTS | {"java", "python", "cpp"}:
        raise ValueError("unsupported brush language")
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · 画笔 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    indent = "    " if lang == "java" else ""
    suffix = "" if py else ";"
    decl = {"java": "int ", "cpp": "int ", "python": ""}.get(lang, "let ")
    thrown = {"python": "raise ValueError()", "java": "throw new IllegalStateException()",
              "cpp": "throw 1"}.get(lang, "throw new Error()")
    catches = 0

    def statement(step):
        if step in _LOCALS:
            name, value = _LOCALS[step]
            return f"{decl}{name} = {value}"
        if step == "throw":
            return thrown
        if step == "return":
            return step
        op, *args = step.split()
        if op == "set" and len(args) == 2:
            return f"{args[0]} = {args[1]}"
        if op in _CALLS and len(args) == 1:
            return f"{_CALLS[op]}({args[0]})"
        raise ValueError("invalid brush step")

    def block(items, pad):
        nonlocal catches
        if py and not items:
            lines.append(pad + "pass")
        for item in items:
            if isinstance(item, str):
                lines.append(pad + statement(item) + suffix)
                continue
            kind, first, second = item
            if kind in ("catch", "finally"):
                if kind == "finally" and lang == "cpp":
                    raise ValueError("C++ does not support finally")
                lines.append(pad + ("try:" if py else "try {"))
                block(first, pad + "    ")
                if kind == "finally":
                    clause = "finally:" if py else "} finally {"
                elif py:
                    clause = "except ValueError:"
                elif lang == "cpp":
                    clause = "} catch (...) {"
                else:
                    catches += 1
                    prefix = "IllegalStateException " if lang == "java" else ""
                    clause = f"}} catch ({prefix}exc{catches}) {{"
                lines.append(pad + clause)
                block(second, pad + "    ")
            elif kind in ("p0", "p1", "q0", "q1"):
                op = "==" if kind[1] == "0" else "!="
                test = f"{kind[0]} {op}{'=' if lang in _SCRIPTS else ''} 0"
                lines.append(pad + (f"if {test}:" if py else f"if ({test}) {{"))
                block(first, pad + "    ")
                if second:
                    lines.append(pad + ("else:" if py else "} else {"))
                    block(second, pad + "    ")
            else:
                raise ValueError("invalid brush guard or handler")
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
    start = source.encode("utf-8").index(b"issue(1)")
    return source, start, start + len(b"issue(1)")
