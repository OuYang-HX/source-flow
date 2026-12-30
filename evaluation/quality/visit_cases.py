"""Deterministic classroom exercises. Java is emitted as text only."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

GROUPS = ("brush", "wash", "tile", "palette", "sketch", "frame")
PARAMS = ("red", "blue", "gold", "white")
OPS = ("<", "!=", ">=", "==", "<=", ">")


def settings(g, n):
    return (n % 5, 2 + (n // 5 + g) % 4, (n + 3*g) % 6,
            (n*3 + n//5 + g) % 9 - 2, (n + g) % 2)


def render(g, n):
    arity, count, op, limit, reverse = settings(g, n)
    flags = [p if i < arity else str(bool((n + g) >> i & 1)).lower()
             for i, p in enumerate(PARAMS)]
    red, blue, gold, white = flags
    lines = ["int ink = 0;", f"boolean dark = {red};"]
    check = f"assert ink {OPS[op]} {limit};"
    if g == 0:
        lines += [f"for (int stroke = 0; stroke < {count}; stroke++) {{",
                  "    if (dark) { ink += 2; } else { ink--; }",
                  "    @", "    dark = !dark;", "}"]
    elif g == 1:
        lines += [f"int wash = {count};", "while (wash > 0) {",
                  "    wash--;", f"    if ({blue}) {{ ink -= 2; }} else {{ ink++; }}",
                  "    if (dark) {", "        @", "    }", "    dark = !dark;", "}"]
    elif g == 2:
        lines += ["for (int row = 0; row < 2; ++row) {",
                  f"    int tile = {count};", "    while (tile > 0) {",
                  "        --tile;", "        if (dark) { ++ink; } else { --ink; }",
                  f"        if ({blue} && tile == 1) {{ break; }}",
                  "        @", "    }", "    dark = !dark;", "}"]
    elif g == 3:
        lines += [f"int tone = {reverse};",
                  f"for (int layer = 0; layer < {count}; layer++) {{",
                  "    switch (tone) {", "        case 0:", "            ink += 2;",
                  "        case 1:", "            ink--;",
                  "            if (dark) { break; }", "        default:",
                  "            ink++;", "            @", "            break;",
                  "    }", "    tone++;", "}"]
    elif g == 4:
        lines += [f"if ({white}) {{ return; }}", f"int pass = {count};",
                  "while (pass > 0) {", "    pass--;",
                  f"    if ({blue} && pass == 1) {{ return; }}",
                  f"    assert !dark || pass != {reverse};",
                  "    ink++;", f"    if (!{gold} || pass > 0) {{",
                  "        @", "    }", "}"]
    else:
        lines += [f"for (int panel = {count}; panel > 0; --panel) {{",
                  f"    if ({blue}) {{ ink += 2; }} else {{ ink++; }}",
                  f"    assert !dark || panel > {reverse + 1};",
                  "    @", f"    assert !{gold} || ink < 3;",
                  f"    if ({white}) {{ return; }}", "}"]
    return arity, lines, check


def events(g, n, bits):
    """Describe the path as visits, other assertion checks and early exits."""
    arity, count, op, limit, reverse = settings(g, n)
    red, blue, gold, white = [
        bool((bits if i < arity else n + g) & (1 << i)) for i in range(4)]
    if g == 4 and white:
        yield "return", False
        return
    if g == 2:
        width = count - 2 if blue else count
        sign = 1 if red else -1
        for value in list(range(1, width+1)) + list(range(width-1+int(blue), int(blue)-1, -1)):
            yield "target", sign * value
        return
    for k in range(count):
        left = count - k - 1
        if g == 0:
            yield "target", (k+1)//2 + (0 if k % 2 else 2 if red else -1)
        elif g == 1:
            if k % 2 == int(not red):
                yield "target", (k+1) * (-2 if blue else 1)
        elif g == 3:
            tone = reverse + k
            if not red or tone >= 2:
                base = 2 * (1-reverse)
                yield "target", base + max(0, tone-1) - (2-reverse if red else 0)
        elif g == 4:
            if blue and left == 1:
                yield "return", False
                return
            yield "other", not (red and left == reverse)
            if not gold or left:
                yield "target", k+1
        elif g == 5:
            value = (k+1) * (1 + int(blue))
            yield "other", not red or left > reverse
            yield "target", value
            yield "other", not gold or value < 3
            if white:
                yield "return", False
                return


def outcome(g, n, bits, enabled):
    _, _, op, limit, _ = settings(g, n)
    visits, first, failed, exit_kind = 0, None, False, "bypass"
    for kind, value in events(g, n, bits):
        if kind == "return":
            exit_kind = "return"
            break
        if kind == "other":
            if enabled and not value:
                exit_kind = "prior"
                break
            continue
        visits += 1
        if enabled:
            delta = value - limit
            passed = (delta < 0, delta != 0, delta >= 0,
                      delta == 0, delta <= 0, delta > 0)[op]
            failed = not passed
            first = first or ("pass" if passed else "fail")
            if failed:
                break
        else:
            first = "skip"
    return dict(first=first or exit_kind, visits=visits, failed=failed)

def package(name, group, arity, lines, check, rows):
    args = ", ".join("boolean " + p for p in PARAMS[:arity])
    body = "\n".join("        " + line for line in lines)
    template = (f"class {name} {{\n    // 绘画练习\n"
                f"    static void paint({args}) {{\n{body}\n    }}\n}}\n")
    prefix, suffix = template.split("@")
    start = len(prefix.encode())
    return dict(id=name, file=name+".java", source=prefix+check+suffix,
                start=start, end=start+len(check.encode()), group=group,
                arity=arity, outcomes=rows)


def frozen():
    cases = []
    for g, n in product(range(6), range(20)):
        arity, lines, check = render(g, n)
        rows = [dict(bits=b, enabled=outcome(g, n, b, True),
                     disabled=outcome(g, n, b, False)) for b in range(1 << arity)]
        cases.append(package(f"Atelier{g}{n:02}", GROUPS[g], arity, lines, check, rows))
    for i, header in enumerate((
            "for (int brush = 0; brush < 6; brush++) {",
            "for (int brush = 7; brush > 0; brush--) {",
            "for (int brush : new int[]{1, 2, 3}) {",
            "for (int brush : new int[]{3, 2}) {")):
        cases.append(package(f"Gallery{i}", "control", 0,
                             ["int ink = 0;", header, "    ink += brush;",
                              "    @", "}"], "assert ink < 5;", None))
    return cases


def registration():
    cases = frozen()
    encoded = json.dumps(cases, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return dict(schema=1, canonical="UTF-8 JSON sorted keys compact unescaped Unicode",
                sha256=sha256(encoded).hexdigest(),
                generator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                cases=len(cases), controls=sum(c["outcomes"] is None for c in cases),
                rows=sum(len(c["outcomes"] or []) for c in cases),
                groups={key: sum(c["group"] == key for c in cases)
                        for key in GROUPS + ("control",)},
                bit_order="parameter zero is LSB", span="UTF-8 bytes [start,end)")

