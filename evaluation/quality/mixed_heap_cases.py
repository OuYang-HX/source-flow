"""Hand-labelled Java drawing exercises combining storage and dynamic dispatch."""

_ROLLER = (
    "class Roller { Ink coat; Roller(Ink c) { this.coat = c; } "
    "public Ink roll() { return this.coat; } public void load(Ink c) { this.coat = c; } }"
)
_PLAIN = "class Plain extends Roller { Plain(Ink c) { super(c); } }"
_EDGE = (
    "class Edge extends Roller { Ink stripe; Edge(Ink c, Ink s) { super(c); this.stripe = s; } "
    "public Ink roll() { return this.stripe; } }"
)
_HIDDEN = "class Shade extends Roller { Ink coat; Shade(Ink x, Ink y) { super(x); this.coat = y; } }"
_STENCIL = "interface Stencil { Ink fill(Ink background); }"
_WINDOW = "class Window implements Stencil { public Ink fill(Ink background) { return background; } }"
_TILE = (
    "class Tile implements Stencil { Ink pattern; Tile(Ink p) { this.pattern = p; } "
    "public Ink fill(Ink background) { return this.pattern; } }"
)

# Container, relation, equal input rows, element declaration followed by implementations, body.
_CALIBRATION = [
    ("array", "must", [0, 1], (_ROLLER, _PLAIN),
     "Roller thin = new Plain(a); rack[1] = thin; Roller tool = rack[1]; "
     "thin.load(b); Ink left = tool.roll(); Ink right = b;"),
    ("array", "distinct", [], (_STENCIL, _TILE),
     "Stencil dot = new Tile(b); rack[0] = dot; Stencil tool = rack[0]; "
     "Ink left = tool.fill(a); Ink right = a;"),
    ("array-list", "may", [1], (_ROLLER, _PLAIN, _EDGE),
     "Roller flat = new Plain(a); Roller border = new Edge(a, b); rack.add(flat); "
     "if (turn) { rack.set(0, border); } Roller tool = rack.get(0); Ink left = tool.roll(); Ink right = b;"),
    ("array-list", "must", [0, 1], (_STENCIL, _WINDOW, _TILE),
     "Stencil block = new Tile(a); Stencil hole = new Window(); rack.add(block); rack.add(hole); "
     "Stencil tool = rack.get(1); Ink left = b; Ink right = tool.fill(b);"),
    ("linked-list", "distinct", [], (_ROLLER, _EDGE),
     "Roller rim = new Edge(b, a); rack.add(rim); Roller tool = rack.get(0); "
     "Ink left = tool.coat; Ink right = tool.roll();"),
    ("linked-list", "may", [0], (_STENCIL, _WINDOW),
     "Stencil cut = new Window(); rack.add(cut); Stencil tool = rack.get(0); "
     "Ink wash = b; if (turn) { wash = a; } Ink left = tool.fill(wash); Ink right = b;"),
    ("map", "must", [0, 1], (_ROLLER, _PLAIN),
     'Roller wide = new Plain(b); rack.put("sky", wide); rack.put("sea", wide); '
     'Roller tool = rack.get("sea"); Roller twin = rack.get("sky"); '
     "if (turn) { tool.load(a); } Ink left = tool.roll(); Ink right = twin.roll();"),
    ("map", "may", [1], (_STENCIL, _WINDOW, _TILE),
     'Stencil mask = new Tile(b); Stencil gap = new Window(); rack.put("moon", mask); '
     'if (turn) { rack.put("moon", gap); } Stencil tool = rack.get("moon"); '
     "Ink left = a; Ink right = tool.fill(a);"),
    ("array", "unknown", None, (_ROLLER, _EDGE),
     "Roller rim = new Edge(a, b); rack[0] = rim; Roller tool = rack[2]; Ink left = tool.roll(); Ink right = b;"),
    ("array-list", "unknown", None, (_STENCIL, _TILE),
     "Stencil disk = new Tile(a); rack.add(disk); Stencil tool = rack.get(slot()); "
     "Ink left = tool.fill(b); Ink right = a;"),
    ("linked-list", "unknown", None, (_ROLLER, _HIDDEN),
     "Shade dark = new Shade(a, b); rack.add(dark); Roller tool = rack.get(0); "
     "Ink left = tool.roll(); Ink right = dark.coat;"),
    ("map", "unknown", None, (_STENCIL, _WINDOW),
     'Stencil gap = new Window(); rack.put("arch", gap); Stencil tool = rack.get("arch"); '
     "Ink left = tool.fill(mix(a, b)); Ink right = b;"),
]

_HELDOUT = [
    ("array", "may", [0], (_ROLLER, _EDGE, _PLAIN),
     "Roller rim = new Edge(a, b); Roller base = new Plain(a); rack[0] = rim; rack[1] = base; "
     "Roller saved = rack[0]; if (turn) { rack[0] = rack[1]; } Roller tool = rack[0]; "
     "Ink left = saved.roll(); Ink right = tool.roll();"),
    ("array", "must", [0, 1], (_STENCIL, _TILE, _WINDOW),
     "Stencil square = new Tile(a); Stencil hole = new Window(); rack[1] = square; "
     "Stencil tool = rack[1]; rack[1] = hole; Ink left = tool.fill(b); Ink right = a;"),
    ("array-list", "distinct", [], (_ROLLER, _PLAIN),
     "Roller front = new Plain(b); Roller back = new Plain(b); rack.add(front); rack.add(back); "
     "Roller tool = rack.get(1); Roller other = rack.get(0); tool.load(a); "
     "Ink left = tool.roll(); Ink right = other.roll();"),
    ("array-list", "may", [1], (_STENCIL, _TILE, _WINDOW),
     "Stencil spot = new Tile(b); Stencil gap = new Window(); rack.add(spot); rack.add(gap); "
     "Stencil copy = rack.get(0); if (turn) { rack.set(1, copy); } Stencil tool = rack.get(1); "
     "Ink left = copy.fill(a); Ink right = tool.fill(a);"),
    ("linked-list", "must", [0, 1], (_ROLLER, _EDGE),
     "Roller band = new Edge(a, b); rack.add(band); Roller tool = rack.get(0); "
     "Ink left = tool.roll(); tool.load(b); Ink right = tool.roll();"),
    ("linked-list", "distinct", [], (_STENCIL, _TILE),
     "Stencil red = new Tile(a); Stencil blue = new Tile(b); rack.add(red); Stencil old = rack.get(0); "
     "rack.set(0, blue); Stencil tool = rack.get(0); Ink left = old.fill(b); Ink right = tool.fill(a);"),
    ("map", "may", [0], (_ROLLER, _PLAIN),
     'Roller wash = new Plain(a); rack.put("hill", wash); Roller tool = rack.get("hill"); '
     "Ink left = tool.roll(); if (turn) { wash.load(b); } Ink right = tool.roll();"),
    ("map", "must", [0, 1], (_STENCIL, _TILE, _WINDOW),
     'Stencil sun = new Tile(b); Stencil arc = new Window(); rack.put("halo", arc); Ink sample = a; '
     'if (turn) { rack.put("halo", sun); sample = b; } Stencil tool = rack.get("halo"); '
     "Ink left = sample; Ink right = tool.fill(a);"),
    ("array", "unknown", None, (_ROLLER, _HIDDEN),
     "Shade mist = new Shade(b, a); rack[1] = mist; Roller tool = rack[1]; "
     "mist.coat = b; Ink left = mist.coat; Ink right = tool.roll();"),
    ("array-list", "unknown", None, (_ROLLER, _PLAIN),
     "Roller wash = new Plain(a); rack.add(wash); Roller tool = rack.get(1); Ink left = tool.roll(); Ink right = a;"),
    ("linked-list", "unknown", None, (_STENCIL, _TILE),
     "Stencil dot = new Tile(a); rack.add(dot); rack.set(0, borrow()); Stencil tool = rack.get(0); "
     "Ink left = b; Ink right = tool.fill(a);"),
    ("map", "unknown", None, (_STENCIL, _WINDOW),
     'Stencil gap = new Window(); rack.put("leaf", gap); Stencil tool = rack.get(key()); '
     "Ink left = tool.fill(b); Ink right = a;"),
]

_COLLECTIONS = {"array-list": "ArrayList", "linked-list": "LinkedList", "map": "HashMap"}


def cases() -> list[dict]:
    result = []
    package = "package studio;\n"
    for split, lessons in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for number, (family, expected, rows, types, body) in enumerate(lessons, 1):
            files = {
                f"studio/{decl.split()[1]}.java": package + decl + "\n"
                for decl in ("class Ink {}", *types)
            }
            element = types[0].split()[1]
            header = package
            if family == "array":
                storage = f"{element}[] rack = new {element}[2];"
            else:
                collection = _COLLECTIONS[family]
                header += f"import java.util.{collection};\n"
                args = f"String,{element}" if family == "map" else element
                storage = f"{collection}<{args}> rack = new {collection}<>();"
            prefix = (
                header + "class Canvas {\n"
                "    static void inspect() {}\n"
                "    static void paint(boolean turn) {\n"
                "        Ink a = new Ink();\n"
                "        Ink b = new Ink();\n"
                f"        {storage}\n"
                f"        {body}\n"
                "        "
            )
            file = "studio/Canvas.java"
            start = len(prefix.encode("utf-8"))
            call = "inspect()"
            files[file] = prefix + call + ";\n    }\n}\n"
            result.append({
                "id": f"mixed-heap-{family}-{split}-{number:02d}",
                "family": family, "split": split, "files": files, "file": file,
                "start": start, "end": start + len(call),
                "expected": expected, "equalRows": None if rows is None else rows.copy(),
            })
    return result
