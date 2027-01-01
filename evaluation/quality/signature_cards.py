"""Hand-labelled fictional Java drawing lessons, not a real-project accuracy sample.

Calibration isolates direct declaration lookup. Held cases vary the type relation,
overload set or availability of declarations. Each label describes the declared
return category of one stand-alone call, in source order. Within the exercise,
ordinary closed classes and fixed arity are assumed for definite answers.
"""


_BRUSH = ("art.Brush", "class Brush", """    public int tint() { return 3; }
    public void stroke() {}
    public int tint(int depth) { return depth; }""")
_STAMP = ("room.Stamp", "class Stamp", """    public void press() {}
    public int width() { return 2; }""")
_OTHER = ("garden.Brush", "class Brush", """    public void tint() {}
    public int stroke() { return 4; }""")
_BASIC = ("art.Basic", "class Basic", """    public int size() { return 5; }
    public void trace() {}
    public int mark(int x) { return x; }""")
_FINE = ("art.Fine", "class Fine extends Basic", """    public void mark() {}
    public int edge() { return 2; }""")


def _card(key, labels, body, *types, params="", imports=(), members="", base=""):
    files = {}
    for qualified, declaration, content in types:
        package, name = qualified.rsplit(".", 1)
        files[f"{package}/{name}.java"] = (
            f"package {package};\n\npublic {declaration} {{\n{content}\n}}\n"
        )
    file = "room/Lesson.java"
    prefix = "package room;\n" + "".join(f"import {name};\n" for name in imports)
    parent = f" extends {base}" if base else ""
    prefix += f"\npublic class Lesson{parent} {{\n{members}    // 绘画课 · 色彩练习\n    "
    method = f"public void draw({params}) {{\n"
    method += "".join(f"        {line}\n" for line in body)
    method += "    }"
    files[file] = prefix + method + "\n}\n"
    start = len(prefix.encode())
    return dict(key=key, files=files, file=file, start=start, end=start + len(method.encode()),
                expected=labels.split())


def _direct():
    yield _card("stamp", "void value", ["s.press();", "s.width();"], _STAMP, params="Stamp s")
    yield _card("paint", "value void", ["b.tint();", "b.stroke();"], _BRUSH,
                params="Brush b", imports=("art.Brush",))
    yield _card("wash", "void value", ["b.stroke();", "b.tint(3);"], _BRUSH,
                params="Brush b", imports=("art.*",))
    yield _card("tiles", "value void", ["Stamp tile = new Stamp();", "tile.width();", "tile.press();"],
                _STAMP)
    yield _card("outline", "void value", ["Brush pen = new Brush();", "pen.stroke();", "pen.tint();"],
                _BRUSH, imports=("art.Brush",))
    yield _card("fresh", "value void", ["new Brush().tint();", "new Stamp().press();"],
                _BRUSH, _STAMP, imports=("art.Brush",))
    yield _card("ink", "value void", ["depth();", "fill();"],
                members="    public int depth() { return 2; }\n    public void fill() {}\n")
    yield _card("curve", "void value", ["this.bend();", "this.radius();"],
                members="    public void bend() {}\n    public int radius() { return 8; }\n")
    yield _card("garden", "void value", ["pen.tint();", "pen.stroke();"], _BRUSH, _OTHER,
                params="Brush pen", imports=("garden.Brush",))
    yield _card("notes", "value void", ["// b.stroke();", "b.tint();", "/* 留白 b.tint(); */", "b.stroke();"],
                _BRUSH, params="Brush b", imports=("art.Brush",),
                members="    // public void tint() {}\n")
    yield _card("tray", "void value void", ["s.press();", "b.tint(4);", "b.stroke();"],
                _STAMP, _BRUSH, params="Stamp s, Brush b", imports=("art.Brush",))
    yield _card("ruler", "value void", ["r.tick();", "r.tick(3);"],
                ("room.Ruler", "class Ruler", """    public int tick() { return 1; }
    public void tick(int x) {}"""), params="Ruler r")


def _combined():
    yield _card("paper", "value void", ["size();", "trace();"], _BASIC,
                imports=("art.Basic",), base="Basic")
    yield _card("charcoal", "void value", ["this.trace();", "super.size();"], _BASIC,
                imports=("art.Basic",), base="Basic")
    yield _card("silk", "void value value", ["f.mark();", "f.mark(2);", "f.size();"],
                _FINE, _BASIC, imports=("art.Fine",), params="Fine f")
    yield _card("border", "value void value", ["Fine tip = new Fine();", "tip.edge();",
                "tip.trace();", "tip.mark(9);"], _FINE, _BASIC, imports=("art.*",))
    yield _card("frame", "value value", ["this.size();", "super.size();"], _BASIC,
                imports=("art.Basic",), base="Basic",
                members="    public int size() { return 7; }\n")
    yield _card("palette", "value value", ["p.mix(2);", 'p.mix("blue");'],
                ("room.Palette", "class Palette", """    public int mix(int n) { return n; }
    public int mix(String color) { return 6; }"""), params="Palette p")
    yield _card("poster", "void void", ['p.add("red");', "p.add(4);"],
                ("room.Poster", "class Poster", """    public void add(int n) {}
    public void add(String color) {}"""), params="Poster p")
    yield _card("mural", "unknown unknown value", ["m.dot(2);", 'm.dot("gold");', "m.dot();"],
                ("room.Mural", "class Mural", """    public void dot(int n) {}
    public int dot(String color) { return 3; }
    public int dot() { return 1; }"""), params="Mural m")
    yield _card("canvas", "unknown", ['c.mark("green");'],
                ("art.Canvas", "class Canvas extends Basic", "    public void mark(String color) {}"),
                _BASIC, params="Canvas c", imports=("art.Canvas",))
    yield _card("dots", "unknown", ["t.scatter(3);"],
                ("room.Tip", "class Tip", "    public int scatter(int... dots) { return 3; }"),
                params="Tip t")
    yield _card("chalk", "unknown void", ["c.tint();", "s.press();"], _STAMP, _OTHER,
                params="Chalk c, Stamp s", imports=("art.Chalk",))
    yield _card("forest", "unknown", ["b.stroke();"], _BRUSH, _OTHER,
                params="Brush b", imports=("art.*", "garden.*"))
    yield _card("cloth", "unknown", ["super.fold();"], imports=("art.Fabric",), base="Fabric")
    yield _card("print", "unknown", ["p.press();"],
                ("room.Print", "interface Print", "    int press();"), params="Print p")
    yield _card("pigment", "unknown", ["p.sample();"],
                ("room.Pigment", "class Pigment<T>", "    public T sample() { return null; }"),
                params="Pigment<String> p")
    yield _card("pattern", "unknown", ["p.weave();"],
                ("room.Pattern", "class Pattern implements Weave", ""),
                ("room.Weave", "interface Weave", "    default int weave() { return 2; }"),
                params="Pattern p")


def cards():
    for split, examples in (("calibration", _direct), ("held", _combined)):
        for card in examples():
            yield dict(card, split=split)
