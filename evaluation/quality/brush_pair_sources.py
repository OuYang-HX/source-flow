"""Drawing lessons with two independent callback registrations."""

from .helper_local_cases import _EXTENSIONS, _header


def render(lang,left,right,locks,held):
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

    enter,leave = ("take","drop") if locks else ("pause","resume")
    acquire,release = ("hold","freepen") if locks else ("quiet","openup")
    names = {"read":"look","write":"mark",enter:"cover",leave:"uncover"}
    def body(items, pad):
        if py and not items:
            lines.append(pad + "pass")
        for step in items:
            if isinstance(step, str):
                if step=="return":
                    lines.append(pad+step+suffix)
                else:
                    key,arg = step.split()
                    lines.append(pad+names.get(key,key)+"("+arg+")"+suffix)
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

    for name,items in (("dab",["write v"]),("see",["read v"]),
                       (acquire,[enter+" v"]),(release,[leave+" v"]),("ink",left),("dye",right)):
        lines.append(indent + _header(lang, name, "v", False))
        body(items, indent + "    ")
        if not py:
            lines.append(indent + "}")
        lines.append("")

    lines.append(indent + _header(lang, "sketch", "", False))
    qualifier = "Sketch::" if java else ""
    call = "listen(7, "+qualifier+"ink)"
    peer = "listen(9, "+qualifier+"dye)"
    for stmt in ((peer,call) if held else (call,peer)):
        lines.append(indent + "    " + stmt + suffix)
    if not py:
        lines.append(indent + "}")
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(call.encode())
    return source, start, start + len(call.encode())
