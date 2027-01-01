"""Inert drawing lessons with one selected call across three procedures."""

from .helper_local_cases import _header


_SCRIPTS = {"javascript", "typescript", "tsx", "arkts"}


def render(lang, main, bridge, leaf, explicit):
    if lang not in _SCRIPTS | {"python", "java", "cpp"}:
        raise ValueError("unsupported drawing language")
    py = lang == "python"
    lines = [("#" if py else "//") + f" 绘画课 · 混色 · {lang}"]
    if lang == "java":
        lines.append("class Sketch {")
    indent = "    " if lang == "java" else ""
    suffix = "" if py else ";"
    thrown = {"python": "raise ValueError()", "java": "throw new IllegalStateException()",
              "cpp": "throw 1"}.get(lang, "throw new Error()")
    receiver = "this." if lang=="java" and explicit else ""
    focus = receiver+"nib(p, q)"
    selected = None
    catches = 0

    def block(items, pad, caught=None):
        nonlocal selected, catches
        if py and not items:
            lines.append(pad + "pass")
        for item in items:
            if isinstance(item, str):
                if item == "focus":
                    if name != "blend" or selected is not None:
                        raise ValueError("expected one focus in draw")
                    selected = len(lines), pad
                    statement = focus
                elif item == "throw":
                    statement = thrown
                elif item == "again":
                    if caught is None:
                        raise ValueError("rethrow outside a handler")
                    statement = "raise" if py else "throw" if lang == "cpp" else f"throw {caught}"
                elif item == "return":
                    statement = item
                elif item == "unknown":
                    statement = "mist(p, q)"
                elif item.startswith(("leaf ","blend ")):
                    key,args = item.split()
                    method = "nib" if key=="leaf" else "blend"
                    if len(args) != 2 or any(c not in "pq01" for c in args):
                        raise ValueError("invalid nib arguments")
                    statement = f"{receiver}{method}({args[0]}, {args[1]})"
                else:
                    raise ValueError("invalid drawing step")
                lines.append(pad + statement + suffix)
                continue
            kind, first, second = item
            if kind in ("catch", "finally"):
                if kind == "finally" and lang == "cpp":
                    raise ValueError("C++ does not support finally")
                lines.append(pad + ("try:" if py else "try {"))
                block(first, pad + "    ", caught)
                binding = caught
                if kind == "finally":
                    clause = "finally:" if py else "} finally {"
                else:
                    catches += 1
                    binding = f"exc{catches}"
                    if py:
                        clause = "except ValueError:"
                    elif lang == "cpp":
                        clause = "} catch (...) {"
                    else:
                        prefix = "IllegalStateException " if lang == "java" else ""
                        clause = f"}} catch ({prefix}{binding}) {{"
                lines.append(pad + clause)
                block(second, pad + "    ", binding)
            elif kind in ("p0", "p1", "q0", "q1"):
                op = "==" if kind[1] == "0" else "!="
                test = f"{kind[0]} {op}{'=' if lang in _SCRIPTS else ''} 0"
                lines.append(pad + (f"if {test}:" if py else f"if ({test}) {{"))
                block(first, pad + "    ", caught)
                if second:
                    lines.append(pad + ("else:" if py else "} else {"))
                    block(second, pad + "    ", caught)
            else:
                raise ValueError("invalid drawing guard or handler")
            if not py:
                lines.append(pad + "}")

    for name, steps in (("nib", leaf), ("blend", bridge), ("draw", main)):
        header = _header(lang, "service" if name=="draw" else name, "p q", False)
        lines.append(indent + header.removeprefix("static "))
        block(steps, indent + "    ")
        if not py:
            lines.append(indent + "}")
        lines.append("")
    if lang == "java":
        lines.append("}")
    if selected is None:
        raise ValueError("missing focus in blend")
    row, pad = selected
    start = len(("\n".join(lines[:row]) + "\n" + pad).encode("utf-8"))
    return "\n".join(lines) + "\n", start, start + len(focus.encode("utf-8"))
