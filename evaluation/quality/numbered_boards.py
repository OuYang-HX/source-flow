"""Render classroom routines over small numeric identifiers. No execution."""
from . import helper_local_cases as syntax


def render(lang,procedures,selection):
    py,java = lang=="python",lang=="java"
    suffix = "" if py or lang=="go" else ";"
    indent = "    " if java else ""
    lines = [("#" if py else "//")+" 教室画板"]
    if java:
        lines.append("class Sketch {")
    elif lang=="go":
        lines.append("package sketch")

    def body(items,pad):
        if not items and py:
            lines.append(pad+"pass")
        for step in items:
            if type(step) is tuple:
                cond,yes,no = step
                op = "==" if cond[1]=="0" else "!="
                if lang in {"javascript","typescript","tsx","arkts"}:
                    op += "="
                test = f"{cond[0]} {op} 0"
                if lang not in ("python","go","rust"):
                    test = "("+test+")"
                lines.append(pad+"if "+test+(":" if py else " {"))
                body(yes,pad+"    ")
                if no:
                    lines.append(pad+("else:" if py else "} else {"))
                    body(no,pad+"    ")
                if not py:
                    lines.append(pad+"}")
            elif step=="return":
                lines.append(pad+step+suffix)
            else:
                name,*args = step.split()
                lines.append(pad+name+"("+", ".join(args)+")"+suffix)
    for name,args,items in procedures:
        lines.append(indent+syntax._header(lang,name,args,False))
        body(items,indent+"    ")
        if not py:
            lines.append(indent+"}")
        lines.append("")
    if java:
        lines.append("}")
    source = "\n".join(lines)+"\n"
    point = selection.encode()
    if source.encode().count(point)!=1:
        raise ValueError("ambiguous board selection")
    start = source.encode().index(point)
    return source,start,start+len(point)
