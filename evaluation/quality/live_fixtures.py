"""Neutral, immutable text workloads for block liveness. No target is run."""
from __future__ import annotations

from hashlib import sha256
import json

LANGUAGES = ("python", "rust", "java", "go", "typescript", "c")
SUFFIXES = dict(zip(LANGUAGES, ("py","rs","java","go","ts","c"), strict=True))
TIERS = ("short", "medium", "long")
# copies per file, straight-line updates, repeated loop diamonds, colour slots
PLAN = {"short": (3,7,1,5), "medium": (2,58,7,24), "long": (1,148,19,80)}


def require(ok, note):
    if not ok:
        raise ValueError(note)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"),
                      allow_nan=False).encode("utf-8")


def digest(value):
    return sha256(encoded(value)).hexdigest()


def _method(lang, scene, copies, variant):
    name = scene + str(variant)
    head = {
        "python": f"def {name}(ink, edge):",
        "rust": f"fn {name}(ink: i32, edge: i32) -> i32 {{",
        "java": f"static int {name}(int ink, int edge) {{",
        "go": f"func {name}(ink int, edge int) int {{",
        "typescript": f"function {name}(ink: number, edge: number): number {{",
        "c": f"int {name}(int ink, int edge) {{",
    }[lang]
    lines = [head]
    py = lang == "python"
    semi = "" if lang in ("python","go") else ";"

    def line(text, depth=1):
        lines.append("    "*depth+text)

    def stmt(text, depth=1):
        line(text+semi,depth)

    def assign(slot, expression, depth=1, *, new=False):
        intro = {"java":"int ", "c":"int ", "rust":"let mut ", "typescript":"let "}.get(lang,"")
        op = " := " if new and lang == "go" else " = "
        stmt((intro if new else "")+slot+op+expression,depth)

    def branch(kind, expression, depth=1):
        if lang == "go" and kind == "while":
            kind = "for"
        cond = expression if lang in ("python","go","rust") else "("+expression+")"
        line(kind+" "+cond+(":" if py else " {"),depth)

    def other(depth=1):
        line("else:" if py else "} else {",depth)

    def end(depth=1):
        if not py:
            line("}",depth)

    assign("shade","ink",new=True)
    if scene == "ribbon":
        for j in range(copies):
            term = "edge" if j%3 == 0 else str((j+variant)%4+1)
            assign("shade","shade"+(" + " if (j+variant)%2 else " - ")+term)
    elif scene == "weave":
        assign("step","0",new=True)
        for j in range(copies):
            assign("step",str(2+(variant+j)%4))
            branch("while","step > 0")
            branch("if","shade > edge",2)
            assign("shade","shade - step",3)
            other(2)
            assign("shade","shade + ink",3)
            end(2)
            assign("step","step - 1",2)
            end()
    elif scene in ("palette","many"):
        # All swatches coexist before the fold. A same-spelling slot is
        # declared in each sibling arm. In Python it is function-local.
        for j in range(copies):
            assign("tint"+str(j),"ink + "+str((j+variant)%12),new=True)
        shadows = lang in {"c", "go", "rust", "typescript"}
        if shadows:
            assign("tone","shade",new=True)
        branch("if","ink > edge")
        assign("tone","ink",2,new=True)
        assign("shade","tone + edge",2)
        other()
        assign("tone","edge",2,new=True)
        assign("shade","tone - ink",2)
        end()
        if shadows:
            assign("shade","shade + tone")
        for j in range(copies):
            term = "tint"+str(copies-1-j)
            assign("shade","shade"+(" - " if j%2 else " + ")+term)
    elif scene == "limit":
        for j in range(copies):
            assign("shade",str(j%11))
    elif scene == "opaque":
        if py:
            assign("shade","edge if ink < edge else ink")
        elif lang == "rust":
            assign("shade","match ink { 0 => edge, _ => ink }")
        elif lang == "go":
            line("switch ink {")
            line("case 0:")
            assign("shade","edge",2)
            end()
        else:
            assign("shade","ink < edge ? edge : ink")
    else:
        raise ValueError("unexpected scene")
    stmt("return shade")
    end(0)
    return "\n".join(lines)


def _snapshot(lang, tier):
    text = ("# " if lang == "python" else "// ") + "画板配色\n"
    if lang == "java":
        text += "class Swatches {\n"
    if lang == "go":
        text += "package swatches\n\n"
    if tier == "guard":
        jobs = [("many",97,0), ("limit",262,0), ("opaque",1,0)]
    else:
        count,straight,loops,width = PLAN[tier]
        jobs = [(scene,n,i) for i in range(count) for scene,n in
                (("ribbon",straight),("weave",loops),("palette",width))]
    ranges = []
    for scene,n,i in jobs:
        function = _method(lang,scene,n,i)
        start = len(text.encode("utf-8"))
        stop = start + len(function.encode("utf-8"))
        ranges.append(dict(scene=scene, start=start, end=stop, line=text.count("\n")+1))
        text += function+"\n\n"
    if lang == "java":
        text += "}\n"
    return dict(language=lang, tier=tier, file="Swatches."+SUFFIXES[lang],
                source=text, ranges=ranges)


def sources():
    data = [_snapshot(lang,tier) for tier in (*TIERS,"guard") for lang in LANGUAGES]
    for row in data:
        b = row["source"].encode("utf-8")
        stop = 0
        for place in row["ranges"]:
            start,end = place["start"],place["end"]
            require(stop < start < end <= len(b), "source ranges overlap")
            require(b[:start].count(b"\n")+1 == place["line"], "wrong function line")
            require(b[start:end].decode().strip().endswith(("shade","}")), "incomplete range")
            stop = end
    return data

