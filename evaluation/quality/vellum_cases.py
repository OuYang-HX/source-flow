"""Deterministic drawing-ticket fixtures. No Go execution."""
from hashlib import sha256
import json
import re
from string import ascii_lowercase

SEED = 77
HEADER = """package drawing

func use(n int) {}
func finish(n int) {}

"""
VARIANTS = {
    "short": "{} := {}",
    "inferred": "var {} = {}",
    "typed": "var {} int = {}",
}


def _case(family, variant, split, helpers, lines, rows):
    source = HEADER + helpers + "\nfunc draw(f bool, g bool) {\n"
    source += "".join("    " + line + "\n" for line in lines) + "}\n"
    data = source.encode()
    start = data.index(b"func draw")
    body = data[start:]

    def spans(pattern):
        return [[start + m.start(), start + m.end()] for m in re.finditer(pattern, body)]

    return dict(id=family + variant, family=family, variant=variant,
                language="go", split=split,
                group="regular" if rows is not None else "protection",
                source=source, tickets=spans(rb"\b[0-9]+\b"),
                events=spans(rb"\b(?:use|finish)\([a-z]+\)"),
                target=[start, len(data) - 1], rows=rows)


def _regular(i, variant):
    # Compose argument permutations from the innermost selector outward.
    depth = 1 + (i + SEED) % 3
    pick = (i // 2) % 2
    helpers = ""
    for level, name in enumerate(("ink", "wash", "glaze")[:depth]):
        if not level:
            expr = ("x", "y")[pick]
        else:
            swap = (SEED + i + level) % 2
            expr = prior + ("(y, x)" if swap else "(x, y)")
            pick ^= swap
        helpers += f"func {name}(x int, y int) int {{ return {expr} }}\n"
        prior = name

    declare = VARIANTS[variant].format
    first = 1 + (SEED + 7 * i) % 29
    names = ("red", "blue")
    selected, other = names[pick], names[1 - pick]
    mode = i % 8
    before = i // 8
    lines = [declare("red", str(first)), declare("blue", str(first + 1)),
             declare("copybrush", selected),
             declare("brush", name + ("(red, copybrush)" if pick else "(copybrush, blue)")),
             "copybrush = " + other]
    if before == 1:
        lines.append("finish(copybrush)")
    elif before == 2:
        lines.extend(["use(copybrush)", "finish(copybrush)"])
    lines.extend(["if f {", "    brush = copybrush", "}", "use(brush)"])
    actions = [
        ("finish(brush)", "finish(copybrush)"),
        ("use(copybrush)", "use(brush)"),
        (f"finish({selected})", "finish(copybrush)"),
        ("finish(copybrush)", f"finish({selected})"),
        ("finish(brush)", "use(brush)"),
        ("use(copybrush)", "finish(brush)"),
        (f"finish({selected})", f"use({selected})"),
        ("finish(copybrush)", "use(copybrush)"),
    ]
    always, gated = actions[mode]
    lines.extend([always, "if g {", "    " + gated, "}"])

    rows = []
    for f in (False, True):
        for g in (False, True):
            state = [0, 0]
            if before:
                state[1 - pick] = 1
            brush = pick ^ f
            state[brush] = 2
            effects = [
                ((brush, 1), (1 - pick, 1)),
                ((1 - pick, 2), (brush, 2)),
                ((pick, 1), (1 - pick, 1)),
                ((1 - pick, 1), (pick, 1)),
                ((brush, 1), (brush, 2)),
                ((1 - pick, 2), (brush, 1)),
                ((pick, 1), (pick, 2)),
                ((1 - pick, 1), (1 - pick, 2)),
            ]
            for ticket, status in effects[mode][:1 + g]:
                state[ticket] = status
            rows.append(state)
    split = "calibration" if i < 16 else "holdout"
    return _case("paint" + ascii_lowercase[i], variant, split, helpers, lines, rows)


def _guard(i):
    pairs = [
        ["a, b := 3, 7", "use(a)", "finish(b)"],
        ["var a int8 = 4", "b := 8", "c := int(a)", "use(c)", "finish(b)"],
        ["a := 5", "b := 9", "p := &a", "c := *p", "use(c)", "finish(b)"],
        ["a := 6", "b := 10", "v := struct{ n int }{a}", "c := v.n", "use(c)", "finish(b)"],
        ["var a, b int = 7, 11", "use(b)", "finish(a)"],
        ["a := 8", "var b uint = 12", "c := int(b)", "use(a)", "finish(c)"],
        ["a := 9", "b := 13", "var p *int = &b", "c := *p", "use(a)", "finish(c)"],
        ["a := 10", "b := 14", "v := struct{ n int }{n: b}", "c := v.n", "use(c)", "finish(a)"],
    ]
    return _case("edge" + ascii_lowercase[i], "guard",
                 "calibration" if i < 4 else "holdout", "", pairs[i], None)


def frozen():
    return ([_regular(i, variant) for i in range(24) for variant in VARIANTS]
            + [_guard(i) for i in range(8)])


def registration():
    records = frozen()
    labels = [dict(id=item["id"], rows=item.pop("rows")) for item in records]

    def digest(items):
        data = json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return sha256(data.encode("utf-8")).hexdigest()

    return dict(count=len(records), input_sha256=digest(records), labels_sha256=digest(labels))
