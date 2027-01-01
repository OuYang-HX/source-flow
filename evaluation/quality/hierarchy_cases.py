"""Hand-labelled drawing lessons. Each entry supplies its own Java compilation units."""

_BRUSH = "class Brush { Ink tip; Brush(Ink x) { this.tip = x; } public Ink dab() { return this.tip; } }"
_FINE = "class Fine extends Brush { Fine(Ink x) { super(x); } }"
_DUAL = (
    "class Dual extends Brush { Ink spare; Dual(Ink x, Ink y) { super(x); this.spare = y; } "
    "public Ink dab() { return this.spare; } }"
)
_TOOL = "interface Tool { Ink mark(Ink x); }"
_PEN = "class Pen implements Tool { public Ink mark(Ink x) { return x; } }"
_STAMP = (
    "class Stamp implements Tool { Ink pad; Stamp(Ink p) { this.pad = p; } "
    "public Ink mark(Ink x) { return this.pad; } }"
)

# Family, expected relation, equal input masks, declarations, paint statements.
_CALIBRATION = [
    ("inheritance", "must", [0, 1], (_BRUSH, _FINE),
     "Fine nib = new Fine(a); Brush handle = nib; Ink left = handle.dab(); Ink right = a;"),
    ("inheritance", "distinct", [], (_BRUSH, _FINE),
     "Fine nib = new Fine(b); Ink left = nib.tip; nib.tip = a; Ink right = nib.dab();"),
    ("inheritance", "may", [1], (_BRUSH, _FINE),
     "Brush handle = new Fine(b); if (turn) { handle.tip = a; } Ink left = handle.tip; Ink right = a;"),
    ("override", "distinct", [], (_BRUSH, _DUAL),
     "Brush p = new Dual(a, b); Ink left = p.dab(); Ink right = p.tip;"),
    ("override", "may", [0], (_BRUSH, _DUAL),
     "Brush p = new Brush(b); if (turn) { p = new Dual(b, a); } Ink left = b; Ink right = p.dab();"),
    ("interface", "must", [0, 1], (_TOOL, _PEN),
     "Tool pen = new Pen(); Ink copy = b; Ink left = pen.mark(copy); Ink right = b;"),
    ("interface", "distinct", [], (_TOOL, _STAMP),
     "Tool seal = new Stamp(a); Ink left = b; Ink right = seal.mark(b);"),
    ("interface", "may", [1], (_TOOL, _PEN, _STAMP),
     "Tool t = new Pen(); if (turn) { t = new Stamp(b); } Ink left = t.mark(a); Ink right = b;"),
    ("inheritance", "unknown", None, (_BRUSH,
     "class Mask extends Brush { Ink tip; Mask(Ink x, Ink y) { super(x); this.tip = y; } }"),
     "Mask m = new Mask(a, b); Brush base = m; Ink left = m.tip; Ink right = base.tip;"),
    ("override", "unknown", None, (_BRUSH,
     "class Fold extends Brush { Fold(Ink x) { this(x, x); } Fold(Ink x, Ink y) { super(y); } "
     "public Ink dab() { return this.tip; } }"),
     "Brush folded = new Fold(a); Ink left = folded.dab(); Ink right = a;"),
    ("interface", "unknown", None, (
     "interface Wash { default Ink wet(Ink x) { return x; } }",
     "class Sponge implements Wash {}"),
     "Wash wash = new Sponge(); Ink left = wash.wet(b); Ink right = b;"),
    ("interface", "unknown", None, (_PEN,),
     "Tool pencil = new Pen(); Ink left = pencil.mark(a); Ink right = b;"),
]

_HELDOUT = [
    ("inheritance", "must", [0, 1], (_BRUSH, _FINE),
     "Fine f = new Fine(a); Brush p = f; if (turn) { p.tip = b; } Ink left = f.dab(); Ink right = p.tip;"),
    ("inheritance", "distinct", [], (_BRUSH, _FINE),
     "Brush first = new Fine(a); Brush second = new Fine(a); second.tip = b; "
     "Ink left = first.dab(); Ink right = second.tip;"),
    ("override", "must", [0, 1], (_BRUSH, _DUAL),
     "Dual d = new Dual(b, a); Brush p = d; d.spare = b; p.tip = a; Ink left = p.dab(); Ink right = b;"),
    ("override", "distinct", [], (_BRUSH, _DUAL),
     "Dual d = new Dual(a, b); Brush p = d; Ink left = p.dab(); d.spare = a; Ink right = p.dab();"),
    ("override", "may", [1], (_BRUSH, _DUAL, _FINE),
     "Brush p = new Dual(b, a); if (turn) { p = new Fine(b); } Ink left = p.dab(); Ink right = p.tip;"),
    ("interface", "may", [0], (_TOOL, _STAMP),
     "Stamp s = new Stamp(b); Tool t = s; Ink left = t.mark(a); if (turn) { s.pad = a; } "
     "Ink right = t.mark(b);"),
    ("interface", "must", [0, 1], (_TOOL, _STAMP, _PEN),
     "Tool p = new Stamp(a); Ink chosen = a; if (turn) { p = new Pen(); chosen = b; } "
     "Ink left = chosen; Ink right = p.mark(b);"),
    ("interface", "distinct", [], (_TOOL, _STAMP, _PEN),
     "Tool seal = new Stamp(b); Tool line = new Pen(); Ink left = seal.mark(a); Ink right = line.mark(a);"),
    ("inheritance", "unknown", None, (_BRUSH,
     "class Mirror extends Brush { Ink tip; Mirror(Ink x) { super(x); this.tip = x; } }"),
     "Mirror m = new Mirror(b); m.tip = a; Ink left = m.dab(); Ink right = m.tip;"),
    ("override", "unknown", None, (
     "interface Wet {}", "interface Dry {}", "class Chalk implements Wet, Dry {}",
     "class Tray { Ink base; Tray(Ink x) { this.base = x; } public Ink pick(Wet w) { return this.base; } }",
     "class Box extends Tray { Ink extra; Box(Ink x, Ink y) { super(x); this.extra = y; } "
     "public Ink pick(Wet w) { return this.extra; } public Ink pick(Dry d) { return this.base; } }"),
     "Box box = new Box(a, b); Chalk chalk = new Chalk(); Ink left = box.pick(chalk); Ink right = b;"),
    ("interface", "unknown", None, (
     "interface Print { Ink press(Ink x); default Ink edge(Ink x) { return this.press(x); } }",
     "class Block implements Print { Ink pad; Block(Ink x) { this.pad = x; } "
     "public Ink press(Ink x) { return this.pad; } }"),
     "Print block = new Block(b); Ink left = block.edge(a); Ink right = a;"),
    ("interface", "unknown", None, (
     "class Roller implements Coater { Ink dye; Roller(Ink x) { this.dye = x; } "
     "public Ink coat(Ink y) { return this.dye; } }",),
     "Roller r = new Roller(a); Coater c = r; Ink left = r.dye; Ink right = c.coat(b);"),
]


def cases() -> list[dict]:
    result = []
    for split, lessons in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for number, (family, expected, rows, types, body) in enumerate(lessons, 1):
            package = "package studio;\n"
            files = {
                f"studio/{decl.split()[1]}.java": package + decl + "\n"
                for decl in ("class Ink {}", *types)
            }
            prefix = (
                package + "class Canvas {\n"
                "    static void inspect() {}\n"
                "    static void paint(boolean turn) {\n"
                "        Ink a = new Ink();\n"
                "        Ink b = new Ink();\n"
                f"        {body}\n"
                "        "
            )
            start = len(prefix.encode("utf-8"))
            call = "inspect()"
            file = "studio/Canvas.java"
            files[file] = prefix + call + ";\n    }\n}\n"
            result.append({
                "id": f"hierarchy-{family}-{split}-{number:02d}",
                "family": family, "split": split, "files": files, "file": file,
                "start": start, "end": start + len(call),
                "expected": expected, "equalRows": None if rows is None else rows.copy(),
            })
    return result
