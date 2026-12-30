"""Each witness table lists the receiver and argument for FF FT TF TT."""
from itertools import product

# Every lesson starts from Brush p = new Red(), x = 2.
LESSONS = [
    ("repeat", "if (a) p = new Blue(); if (a) x = 7;", "R2 R2 B7 B7"),
    ("opposite", "if (a) p = new Blue(); if (!a) x = 7;", "R7 R7 B2 B2"),
    ("independent", "if (a) p = new Blue(); if (b) x = 7;", "R2 R7 B2 B7"),
    ("joint", "if (a) { p = new Blue(); x = 7; } else { x = 4; }", "R4 R4 B7 B7"),
    ("alias", "if (a) p = new Blue(); Brush q = p; p = new Green(); if (a) x = 7; p = q;", "R2 R2 B7 B7"),
    ("saved", "Brush q = p; if (a) p = new Blue(); if (b) p = q; if (a) x = 4;", "R2 R2 B4 R4"),
    ("overwrite", "if (a) p = new Blue(); if (b) p = new Green(); if (a) p = new Red(); if (b) x = 4;", "R2 G4 R2 R4"),
    ("last", "if (b) x = 7; if (a) { p = new Green(); x = 4; } if (b) p = new Blue();", "R2 B7 G4 B4"),
    ("early", "if (a) p = new Blue(); if (a) return 9; if (b) x = 4;", "R2 R4 - -"),
    ("late", "if (a) p = new Blue(); if (!a) return 4; if (b) x = 7;", "- - B2 B7"),
    ("nested", "if (a) { if (b) p = new Blue(); else p = new Green(); } if (b) x = 7;", "R2 R7 G2 B7"),
    ("copy", "boolean c = a; if (c) p = new Blue(); if (a) x = 4;", "R2 R2 B4 B4"),
    ("changed", "if (a) p = new Blue(); a = b; if (a) x = 4;", "R2 R4 B2 B4"),
    ("reused", "if (a) p = new Blue(); if (a) p = new Green(); if (!b) x = 7;", "R7 R2 G7 G2"),
    ("diagonal", "if (a) p = new Blue(); if (a != b) return 2; if (b) x = 4;", "R2 - - B4"),
    ("mirror", "if (a) p = new Blue(); if (b) { if (a) x = 4; else x = 7; }", "R2 R7 B2 B4"),
    ("forget", "if (a) p = new Blue(); if (a) x = 7; x = 4;", "R4 R4 B4 B4"),
    ("second", "if (a) p = new Blue(); Brush q = p; if (b) q = new Green(); if (!a) x = 7; p = q;", "R7 G7 B2 G2"),
]
PALETTE = dict(R="Red", B="Blue", G="Green", Y="Yellow", V="Violet")


def location(file, source, token, start=0):
    data = source.encode()
    i = data.index(token.encode(), start)
    return dict(file=file, line=1 + data[:i].count(b"\n"),
                byteOffset=dict(start=i, end=i + len(token.encode())))


def scene(index, style, lesson, code, table, policy="finite"):
    name = "width" if style in ("plain", "inherit") else "color"
    base = "Brush" if style != "plain" else "Red"
    classes = "// 画笔\n"
    owners = {}
    offsets = dict(R=1, B=6, G=12, Y=15, V=20)
    if style == "equal":
        offsets["B"] = 1
    if style == "inherit":
        offsets["R"] = 3
    if style == "plain":
        code = code.replace("Brush", "Red").replace("Blue", "Red").replace("Green", "Red")
    if style == "sealed":
        classes += "abstract sealed class Brush permits Red, Blue { abstract int color(int n); }\n"
    elif style != "plain":
        classes += "class Brush { int " + name + "(int n) { return n + 3; } }\n"
    keys = "R" if style == "plain" else ("RB" if style == "sealed" else "RBGYV")
    for key in keys:
        prefix = "final " if style == "sealed" else ""
        parent = "" if style == "plain" else " extends Brush"
        classes += prefix + "class " + PALETTE[key] + parent + " { "
        if style == "inherit" and key == "R":
            owners[key] = "Brush"
        else:
            owners[key] = PALETTE[key]
            classes += f"int {name}(int n) {{ return n + {offsets[key]}; }} "
        classes += "}\n"
    external = policy in ("open", "incomplete") or style == "sealed"
    params = ", Brush p" if external else ""
    if policy == "limit":
        params += ", boolean c, boolean d"
    init = "" if external else f"{base} p = new Red(); "
    if policy == "incomplete":
        classes = "// 缺少声明\nclass Swatch {}\n"
    call = "p." + name + "(x)"
    body = (f"// 画板\nclass Canvas{index} {{\n  int paint(boolean a, boolean b{params}) {{\n"
            f"    {init}int x = 2;\n    {code}\n    return {call};\n  }}\n}}\n")
    file = f"Canvas{index}.java"
    pick = location(file, body, call)
    witnesses = []
    if policy == "finite":
        for (a, b), symbol in zip(product((False, True), repeat=2), table.split(), strict=True):
            if symbol == "-":
                continue
            for k in symbol[:-1]:
                key = "R" if style == "plain" else k
                arg = int(symbol[-1])
                owner = owners[key]
                start = classes.encode().index(("class " + owner + " ").encode())
                expr = "n + " + str(offsets[key])
                method = f"int {name}(int n) {{ return {expr}; }}"
                witnesses.append(dict(a=a, b=b, receiver=PALETTE[key], argument=arg,
                                      value=arg + offsets[key], owner=owner,
                                      callee=location("Brush.java", classes, method, start),
                                      result=location("Brush.java", classes, expr, start)))
    return dict(id=str(index), style=style, lesson=lesson, policy=policy,
                files={"Brush.java": classes, file: body}, selection=pick,
                receiver=location(file, body, "p", pick["byteOffset"]["start"]), witnesses=witnesses)


def cases():
    rows = []
    for style in ("plain", "inherit", "equal", "distinct"):
        for lesson, code, table in LESSONS:
            rows.append(scene(len(rows), style, lesson, code, table))
    for i, (code, table) in enumerate([
        ("if (a) x = 7;", "RB2 RB2 RB7 RB7"),
        ("if (a) p = new Blue(); if (a) x = 4;", "RB2 RB2 B4 B4"),
        ("if (b) return 3; if (!b) x = 4;", "RB4 - RB4 -"),
        ("if (b) p = new Red(); if (a) x = 7;", "RB2 R2 RB7 R7"),
    ]):
        for policy in ("finite", "open", "incomplete", "limit"):
            style = "sealed" if policy == "finite" else "distinct"
            if policy == "incomplete":
                code2 = code.replace("new Blue()", "p").replace("new Red()", "p")
            elif policy == "limit":
                code2 = ("if (a) p = new Blue(); if (b) p = new Green(); "
                         "if (c) p = new Yellow(); if (d) p = new Violet(); "
                         + ["if (a) x = 7;", "if (b) x = 4;", "if (c) x = 4;", "if (d) x = 7;"][i])
            else:
                code2 = code
            rows.append(scene(len(rows), style, "control" + str(i), code2, table, policy))
    return rows
