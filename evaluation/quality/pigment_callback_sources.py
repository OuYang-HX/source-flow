"""Drawing lessons with a single selected registration."""

from .helper_local_cases import _EXTENSIONS, _header


def render(lang, steps):
    if lang not in _EXTENSIONS:
        raise ValueError("unsupported drawing language")
    py, java = lang == "python", lang == "java"
    suffix = "" if py or lang == "go" else ";"
    indent = "    " if java else ""
    lines = [("#" if py else "//") + f" 画室颜料 · {lang}"]
    if java:
        lines.append("class Sketch {")
    elif lang == "go":
        lines.append("package sketch")

    def body(items, pad):
        if py and not items:
            lines.append(pad + "pass")
        for step in items:
            if isinstance(step, str):
                if step not in ("paint", "coat", "relay", "cycle", "stamp", "fog", "return"):
                    raise ValueError("invalid ink step")
                lines.append(pad + (step if step == "return" else step + "(v)") + suffix)
                continue
            guard, yes, no = step
            op = {"v0": "==", "v1": "!="}[guard]
            if lang in ("javascript", "typescript", "tsx", "arkts"):
                op += "="
            test = f"v {op} 0"
            if lang not in ("python", "go", "rust"):
                test = f"({test})"
            lines.append(pad + "if " + test + (":" if py else " {"))
            body(yes, pad + "    ")
            if no:
                lines.append(pad + ("else:" if py else "} else {"))
                body(no, pad + "    ")
            if not py:
                lines.append(pad + "}")

    for name, items in (("paint", ()), ("coat", ("stamp",)), ("relay", ("coat",)),
                        ("cycle", ("cycle",)), ("ink", steps)):
        lines.append(indent + _header(lang, name, "v", False))
        body(items, indent + "    ")
        if not py:
            lines.append(indent + "}")
        lines.append("")

    call = "listen(7, Sketch::ink)" if java else "listen(7, ink)"
    lines.append(indent + _header(lang, "sketch", "", False))
    lines.append(indent + "    " + call + suffix)
    if not py:
        lines.append(indent + "}")
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(call.encode())
    return source, start, start + len(call.encode())
