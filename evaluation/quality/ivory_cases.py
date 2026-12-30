"""Paired drawing exercises. The row lists are handwritten."""
import re

DOT = "dot()"
STOP = "return"


def branch(test, yes, no=()):
    return test, yes, no


def helper(name, args, *body):
    return name, args, body


def plan():
    # Each tuple is a family, entry parameters, positive rows, body and helpers.
    b, h, d, r = branch, helper, DOT, STOP
    yield "point", "a", [0, 1], [d], []
    yield "frame", "ab", [0, 1, 2, 3], ["edge(b)"], [
        h("edge", "x", "corner()"), h("corner", "", d)]
    yield "tile", "ab", [0, 1, 2, 3], [
        b("a & b", [d]), b("!a | !b", [d])], []
    yield "ray", "a", [0, 1], ["tip(a)", "tip(!a)"], [
        h("tip", "x", b("x", [d]))]
    yield "line", "ab", [0, 1, 2, 3], [
        b("a", [b("b", [d, r]), "cap()"], [d])], [h("cap", "", d)]

    yield "grid", "abc", [3, 7], [b("a", [b("b", [d])])], []
    yield "arch", "ab", [0, 2], [b("a", [r]), d], []
    yield "wave", "abc", [4, 6], ["crest(c, b, a)"], [
        h("crest", "xyz", b("x & !z", [d]))]
    yield "mesh", "ab", [1, 2], [b("a", ["knot(!b)"], ["knot(b)"])], [
        h("knot", "x", b("x", [d]))]
    yield "fan", "ab", [1, 2, 3], ["fold(a)", "fold(b)"], [
        h("fold", "x", b("!x", [r]), d)]

    yield "space", "a", [], ["gap(a)"], [h("gap", "x")]
    yield "band", "ab", [], [b("a", [b("!a & b", [d])])], []
    yield "trace", "a", [], ["tail(false)"], [h("tail", "x", b("x", [d]))]
    yield "rim", "ab", [], ["lip(b, b)"], [
        h("lip", "xy", b("x", [r]), b("y", [d]))]
    yield "stem", "ab", [], [b("a | b", [r]), "leaf(a)", "leaf(b)"], [
        h("leaf", "x", b("x", [d]))]

    yield "glow", "a", None, [b("a", ["missing()"], [d])], []
    yield "curl", "a", None, ["coil(a)"], [
        h("coil", "x", b("x", ["coil(false)"], [d]))]
    yield "dash", "a", None, [("while", "a", [d, r])], []

    # Held out: distinct routing and argument relationships.
    yield "prism", "abcd", list(range(16)), [
        "splitter(a, b)", "splitter(c, d)", "seal(a | c, b | d)"], [
        h("splitter", "xy", b("x | y", [d])),
        h("seal", "uv", b("u | v", [r]), d)]
    yield "bridge", "abc", list(range(8)), [
        b("a", ["near(b, c)"], ["far(c, b)"])], [
        h("near", "xy", "join(x & y, !x | !y)"),
        h("far", "xy", "join(x | y, !x & !y)"),
        h("join", "uv", b("u", [d], [b("v", [d])]))]
    yield "ring", "abc", list(range(8)), [
        "arc(a, b)", "arc(b, c)", "arc(c, a)"], [
        h("arc", "xy", b("x", [b("y", [d])], [b("!y", [d])]))]

    yield "spire", "abcd", [7, 11, 13, 14, 15], [
        "spireSide(a, b, c & d)", "spireSide(c, d, a & b)"], [
        h("spireSide", "xyz", b("!z", [r]), b("x | y", [d]))]
    yield "kite", "abc", [1, 2, 4, 7], [
        "wing(a, b, c)"], [
        h("wing", "xyz", b("x", ["bend(!y, z)"], ["bend(y, z)"])),
        h("bend", "uv", b("u & v", [r]), b("u | v", [d]))]
    yield "loom", "abcd", [3, 6, 9, 12], [
        b("a", ["thread(b, d, c)"], ["thread(b, d, !c)"])], [
        h("thread", "xyz", b("z", [r]), "weave(x | y, x & y)"),
        h("weave", "uv", b("u & !v", [d]))]

    yield "braid", "abc", [], ["loopEnd(a | b, b | c, a | c)"], [
        h("loopEnd", "xyz", b("x", ["strand(y, z)"])),
        h("strand", "uv", b("!u & !v", [d]))]
    yield "facet", "abcd", [], [
        "plane(a & b, c | d)", "plane(c & d, a | b)"], [
        h("plane", "xy", b("x", ["shade(y, true)"], ["shade(!y, false)"])),
        h("shade", "uv", b("v", ["shadeEdge(u, !u)"])),
        h("shadeEdge", "pq", b("p & q", [d]))]
    yield "groove", "abc", [], [
        b("a", [b("b", [r])], [b("!b", [r])]),
        "mark(a & c, b & c)", "mark(!a, !b)"], [
        h("mark", "xy", b("x & y", [d]))]

    yield "halo", "ab", None, ["outer(a, b)"], [
        h("outer", "xy", b("x & !y", ["missing()"], [d]))]
    yield "swirl", "ab", None, ["rotate(a, b)"], [
        h("rotate", "xy", b("x", ["turn(y)"], [d])),
        h("turn", "z", "rotate(false, z)")]
    yield "stroke", "ab", None, ["brush(a | b)"], [
        h("brush", "x", ("while", "x", [b("x", [d]), r]))]


def render(name, args, body, helpers, java):
    code = ("// " if java else "# ") + "Automatically generated drawing entry: draw\n"
    if java:
        code += "class " + name + " {\n"

    def expression(s):
        if java:
            return s.replace("&", "&&").replace("|", "||")
        return (re.sub(r"\b(true|false)\b", lambda m: m[0].title(), s)
                .replace("!", "not ").replace("&", "and").replace("|", "or"))

    def block(items, indent):
        lines = []
        for item in items:
            if isinstance(item, str):
                lines.append(indent + expression(item) + (";" if java else ""))
                continue
            test, yes, no = item
            keyword = "if"
            if test == "while":
                keyword, test, yes, no = test, yes, no, ()
            cond = expression(test)
            lines.append(indent + keyword + (" (" + cond + ") {" if java else " " + cond + ":"))
            lines.extend(block(yes, indent + "    "))
            if no:
                lines.append(indent + ("} else {" if java else "else:"))
                lines.extend(block(no, indent + "    "))
            if java:
                lines.append(indent + "}")
        return lines if lines or java else [indent + "pass"]

    spans = {}
    pad = "    " if java else ""
    for func, params, items in [("draw", args, body), *helpers, ("dot", "", ())]:
        code += "\n" + pad
        start = len(code.encode())
        formal = ", ".join(("boolean " if java else "") + p for p in params)
        code += ("static void " if java else "def ") + func + "(" + formal + ")"
        code += " {" if java else ":"
        for line in block(items, pad + "    "):
            code += "\n" + line
        if java:
            code += "\n" + pad + "}"
        spans[func] = [start, len(code.encode())]
        code += "\n"
    return code + ("}\n" if java else ""), spans


def cases():
    result = []
    for index, (family, args, rows, body, helpers) in enumerate(plan()):
        for language in ("java", "python"):
            java = language == "java"
            name = "Ivory" + family.title()
            source, spans = render(name, args, body, helpers, java)
            expected = ("unknown" if rows is None else "none" if not rows else
                        "all" if len(rows) == 2 ** len(args) else "some")
            result.append(dict(
                id=family + "_" + language, family=family,
                file=name + (".java" if java else ".py"), language=language,
                source=source, entry=spans["draw"], component=spans["dot"],
                split="calibration" if index < 18 else "heldout",
                group="protection" if rows is None else "regular",
                expected=expected, inputs=len(args), rows=None if rows is None else rows.copy()))
    return result
