"""Chalkboard drawing problems. The model never reads Java text."""
import hashlib
import json
from pathlib import Path


FAMILIES = ("margin", "mirror", "shift", "frame", "layers", "stripes")


def model(kind, n, width, flip, limit, rounds):
    table = {"enabled": [], "disabled": []}
    for mask in range(1 << n):
        left = bool(mask & 1)
        bold = bool(mask & 2) if n >= 2 else width > 2
        erase = bool(mask & 4)
        x = 3 if left else 1
        ink = bold != left
        if kind == 1 and ink == flip:
            visits, miss = [], "returned"
        elif kind == 3 and x + 1 > width:
            visits, miss = [], "bypassed"
        elif kind == 0:
            visits = [width + x <= limit]
        elif kind == 1:
            visits = [x * 2 < limit]
        elif kind == 2:
            visits = [width + 2 * (x - 1) >= limit]
        elif kind == 3:
            visits = [(ink != flip) == erase]
        elif kind == 4:
            visits = [2 * x + width < 2 * (4 - x) + 6 - width]
        else:
            visits = [width + 2 * (x + i) <= limit for i in range(rounds)]
        if not visits:
            on = off = [miss, 0, False]
        else:
            first = next((i for i, ok in enumerate(visits) if not ok), len(visits))
            on = ["passed" if first else "stopped", min(first + 1, len(visits)),
                  first < len(visits)]
            off = ["skipped", len(visits), False]
        table["enabled"].append(on)
        table["disabled"].append(off.copy())
    return table


def unit(package, name, source, token):
    start = len(source[:source.index(token)].encode())
    return dict(file=package.replace(".", "/") + "/" + name + ".java",
                source=source, start=start, end=start + len(token.encode()))


def render(i, family, n, members, lines, condition, truth):
    ident = f"chalk{i:03}"
    package = "drawing." + ident
    head = f"package {package};\n"
    providers = []
    for j, body in enumerate(members):
        name = ("Ruler", "Guide")[j]
        origin = package + ".tools" if (i + j) % 2 else package
        if origin != package:
            head += f"import {origin}.{name};\n"
        source = (f"package {origin};\n// 尺规\npublic final class {name} {{\n"
                  + "    " + "\n    ".join(body) + "\n}\n")
        providers.append(unit(origin, name, source, name))
    args = ", ".join("boolean " + a for a in ("left", "bold", "erase")[:n])
    target = f"assert {condition};"
    source = (head + "// 画板\nclass Sketch {\n" + f"    void draw({args}) {{\n"
              + "".join("        " + line.replace("@", target) + "\n" for line in lines)
              + "    }\n}\n")
    return dict(id=ident, language="java", family=family, providers=providers,
                group="regular" if truth else "protection", truth=truth,
                **unit(package, "Sketch", source, target))


def regular(i):
    k, r = divmod(i, 16)
    n = r % 4
    width = 1 + (r * 3 + k) % 5
    flip = bool((r // 2 + k) % 2)
    limit = 2 + (r * 5 + k) % 10
    rounds = 1 + r // 4
    truth = model(k, n, width, flip, limit, rounds)

    def scale(value):
        return [f"private static final int EDGE = {value};",
                "private static int twice(int v) { return v * 2; }",
                "public static int shift(int v) { return twice(v) + EDGE; }"]

    flag = str(flip).lower()
    members = [[f"public static final int WIDTH = {width};"]]
    lines = ["int x = 1;"]
    if n:
        lines.append("if (left) { x = 3; }")
    if k in (1, 3):
        members[0].append(f"public static final boolean FLIP = {flag};")
        bold = "bold" if n >= 2 else str(width > 2).lower()
        left = "left" if n else "false"
        lines.append(f"boolean ink = {bold} != {left};")
    if k == 0:
        condition = f"x + Ruler.WIDTH <= {limit}"
    elif k == 1:
        lines.append("if (ink == Ruler.FLIP) { return; }")
        condition = f"x * 2 < {limit}"
    elif k == 2:
        members = [scale(width)]
        condition = f"Ruler.shift(x - 1) >= {limit}"
    elif k == 3:
        members[0] += ["public static boolean fits(int v) { return v <= WIDTH; }",
                       "public static boolean dark(boolean b) { return b != FLIP; }"]
        lines += ["if (Ruler.fits(x + 1)) {", "    @", "}"]
        condition = "Ruler.dark(!ink) != " + ("erase" if n == 3 else "false")
    elif k == 4:
        members = [scale(width), scale(6 - width)]
        lines.append("int edge = Guide.shift(4 - x);")
        condition = "Ruler.shift(x) < edge"
    else:
        members = [scale(width)]
        lines += [f"for (int j = 0; j < {rounds}; j++) {{", "    @", "}"]
        condition = f"Ruler.shift(x + j) <= {limit}"
    if k not in (3, 5):
        lines.append("@")
    return render(i, FAMILIES[k], n, members, lines, condition, truth)


def protection(i):
    variants = [
        ("mutable", ["public static int edge = 3;"], "Ruler.edge > x"),
        ("mutable", ["public static boolean visible = true;"], "Ruler.visible"),
        ("instance", ["public final int edge = 2;"], "new Ruler().edge == x"),
        ("instance", ["public boolean dark = false;"], "!new Ruler().dark"),
        ("indirect", ["public static int mark(int v) { int t = v + 1; return t; }"],
         "Ruler.mark(x) > 2"),
        ("indirect", ["public static boolean fits(int v) { if (v > 2) { return false; } return true; }"],
         "Ruler.fits(x)"),
        ("mutable", ["private static int pad = 1;",
                     "public static int mark(int v) { return pad + v; }"], "Ruler.mark(x) == 3"),
        ("mutable", ["private static boolean wide = true;",
                     "public static final boolean SHOW = wide;"], "Ruler.SHOW"),
    ]
    family, body, test = variants[i]
    return render(96 + i, family, 1, [body], ["int x = 1;", "if (left) { x = 3; }", "@"],
                  test, None)


def frozen():
    return [regular(i) for i in range(96)] + [protection(i) for i in range(8)]


def registration():
    def digest(data):
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    cases = frozen()
    labels = [dict(id=c["id"], truth=c.pop("truth")) for c in cases]
    return dict(generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=digest(cases), labels_sha256=digest(labels))
