"""Render inert floating-point drawing lessons without evaluating expressions."""

from .helper_local_cases import _EXTENSIONS


_TYPED = {"typescript", "tsx", "arkts"}
_BINARY64_ONLY = _TYPED | {"javascript", "python"}
_HELPERS = (("tone", ("v",), "v"), ("blend", ("a", "b"), "a + b"),
            ("fade", ("a", "b"), "a * b"))
_CALLS = {"copy": "tone", "mix": "blend", "fade": "fade", "bad": "mist"}


def render(lang, bits, expr):
    if lang not in _EXTENSIONS or bits not in (32, 64) or (lang in _BINARY64_ONLY and bits != 64):
        raise ValueError("unsupported drawing language or precision")
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · 点位 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    elif lang == "go":
        lines.append("package sketch")
    outer = "    " if lang == "java" else ""
    inner = outer + "    "
    end = "" if py or lang == "go" else ";"
    scalar = "float" if bits == 32 else "double"
    suffix = ""
    if lang == "rust":
        scalar = suffix = f"f{bits}"
    elif lang == "go":
        scalar = f"float{bits}"
    elif bits == 32:
        suffix = "f"

    def parameter(name):
        if lang in _TYPED:
            return f"{name}: number"
        if lang == "rust":
            return f"{name}: {scalar}"
        if lang == "go":
            return f"{name} {scalar}"
        if py or lang == "javascript":
            return name
        return f"{scalar} {name}"

    def header(name, params, returns):
        signature = f"{name}({', '.join(map(parameter, params))})"
        if py:
            return f"def {signature}:"
        if lang == "go":
            return "func " + signature + (f" {scalar}" if returns else "") + " {"
        if lang == "rust":
            return "fn " + signature + (f" -> {scalar}" if returns else "") + " {"
        if lang in _TYPED or lang == "javascript":
            result = (": number" if returns else ": void") if lang in _TYPED else ""
            return f"function {signature}{result} {{"
        prefix = "static " if lang == "java" else ""
        result = scalar if returns else "void"
        return f"{prefix}{result} {signature} {{"

    for name, params, body in _HELPERS:
        lines.append(outer + header(name, params, True))
        lines.append(inner + "return " + body + end)
        if not py:
            lines.append(outer + "}")
        lines.append("")
    lines.append(outer + header("draw", (), False))

    def declare(name, value):
        if py:
            binding = name
        elif lang == "go":
            binding = f"var {name} {scalar}"
        elif lang == "rust":
            binding = f"let {name}: {scalar}"
        elif lang in _TYPED or lang == "javascript":
            binding = "const " + parameter(name)
        else:
            binding = f"{scalar} {name}"
        lines.append(f"{inner}{binding} = {value}{end}")

    count = 0

    def emit(node):
        nonlocal count
        if isinstance(node, str):
            value = node + suffix
        else:
            op, *children = node
            args = [emit(child) for child in children]
            if op in ("+", "-", "*", "/"):
                left, right = args
                value = f"{left} {op} {right}"
            elif op in _CALLS and len(args) == (1 if op in ("copy", "bad") else 2):
                value = f"{_CALLS[op]}({', '.join(args)})"
            else:
                raise ValueError("unsupported drawing expression")
        name = f"v{count}"
        count += 1
        declare(name, value)
        return name

    declare("point", emit(expr))
    call = "show(point)"
    lines.append(inner + call + end)
    if not py:
        lines.append(outer + "}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode("utf-8").rindex(call.encode("utf-8"))
    return source, start, start + len(call.encode("utf-8"))
