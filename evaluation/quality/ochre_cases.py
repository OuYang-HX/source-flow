"""Frozen classroom exercises. Build source and provenance together."""
import hashlib
import json

EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
           arkts="ets", python="py", go="go", c="c", cpp="cpp", rust="rs")


def compact(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()


def digest(value):
    return hashlib.sha256(compact(value)).hexdigest()


def _case(lang, index, slot):
    key = (slot * 11 + index * 3) % 28
    pattern, choice = divmod(key, 2)
    guard = pattern >= 12
    hold = pattern in (1, 4, 7, 10, 13)
    style = pattern + index * 17
    count = 1 + (style % 3 != 0)
    names = ("row", "tile") if style % 2 else ("panel", "shade")
    func = ("mix", "sketch", "arrange", "draw")[style % 4]
    js = lang in ("javascript", "typescript", "tsx", "arkts")
    ctype = lang in ("c", "cpp", "java")
    py = lang == "python"
    gap = " " * (1 + style % 3)
    pad = gap * (2 if lang == "java" else 1)
    text = bytearray()

    def write(s):
        text.extend(s.encode())

    def mark(token, kind):
        start = len(text)
        write(token)
        return {(start, len(text), kind)}

    write(("#" if py else "//") + " 画板编号\n")
    if lang == "java":
        write("class Ochre {\n" + gap + "static ")
    if lang == "go":
        write("package palette\n\n")
    prefix = ("int " if ctype else "function " if js else
              "def " if py else "func " if lang == "go" else "fn ")
    write(prefix + func + "(")
    leaves = {}
    for j, name in enumerate(names[:count]):
        if j:
            write(", ")
        if ctype:
            write("int ")
        leaves[name] = mark(name, "parameter")
        write({"go": " int", "python": ": int", "rust": ": i32"}.get(
            lang, ": number" if js and lang != "javascript" else ""))
    write(")")
    if js and lang != "javascript":
        write(": number")
    write({"python": ":\n", "go": " int {\n", "rust": " -> i32 {\n"}.get(lang, " {\n"))
    endline = "\n" if py or lang == "go" else ";\n"

    def emit(expr):
        if isinstance(expr, int):
            return mark(str(expr), "literal")
        if isinstance(expr, str):
            write(expr)
            return leaves[expr]
        left, op, right = expr
        write("(")
        result = emit(left)
        write(" " + op + " ")
        result = result | emit(right)
        write(")")
        return result

    def declare(name, expr, level):
        write(pad + ("int " if ctype else "const " if js else
                     "let " if lang == "rust" else ""))
        write(name)
        write(" " * (1 + ((index * 28 + slot) >> (level * 3) & 7)))
        write(":= " if lang == "go" else "= ")
        start = len(text)
        leaves[name] = emit(expr)
        stop = len(text)
        write(endline)
        return start, stop

    a, b, c, d, e, f = (("sun", "lake", "hill", "sky", "sand", "tree")
                         if style % 2 else ("ink", "wash", "line", "dot", "arc", "edge"))
    n = 1 + style % 7
    p = names[style % count]
    q = names[count - 1]
    declare(a, (n, "+", 2) if style % 3 else n, 0)
    declare(b, p if style % 4 else (p, "+", q), 1)
    x, y = (a, b) if not choice else (b, a)
    if guard:
        declare(c, (x, "-" if (style + choice) % 2 else "*", 2), 2)
    else:
        declare(c, [x, (x, "+", a), (3, "+", x), (x, "+", x),
                    ((a, "+", x), "+", 1), (x, "+", (x, "+", 4))][style % 6], 2)
    declare(d, [(c, "+", c), (a, "+", c), c, (c, "+", 5)][style % 4], 3)
    last = d
    if style % 3:
        declare(e, (d, "+", c) if style % 2 else d, 4)
        last = e
    if style % 3 == 2:
        declare(f, (last, "+", (a, "+", d)), 5)
        last = f
    # Keep the second path live, including in Go.
    declare("border", (y, "+", 1), 6)
    start, stop = declare("canvas", last, 7)
    write(pad + "return canvas + border" + endline)
    if not py:
        write((gap if lang == "java" else "") + "}\n")
    if lang == "java":
        write("}\n")
    origins = [] if guard else [list(v) for v in sorted(leaves[last])]
    expected = ("unknown" if guard else "parameter-component"
                if any(v[2] == "parameter" for v in origins) else "literal-only")
    return dict(id=f"ochre-{lang}-{slot:02}", language=lang,
                file="Ochre." + EXT[lang], source=text.decode(), start=start,
                end=stop, group="protection" if guard else "regular",
                split="holdout" if hold else "calibration",
                expected=expected, origins=origins)


def frozen():
    return [_case(lang, index, slot) for index, lang in enumerate(EXT)
            for slot in range(28)]


def registration():
    rows = frozen()
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "origins")}
              for row in rows]
    labels = [{k: row[k] for k in ("id", "expected", "origins")} for row in rows]
    return dict(count=len(rows), inputs_sha256=digest(inputs), labels_sha256=digest(labels))
