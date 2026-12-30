"""Static drawing exercises. Source strings are data only."""

import hashlib
import json
from itertools import product

_PENS = ("dot", "arc", "line", "ring")
_FLAGS = ("warm", "wide", "soft", "pale")


def _digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((data + "\n").encode("utf-8")).hexdigest()


def _branch(flag, yes, no):
    return (flag, yes, no)


def _render(language, methods):
    java = language == "java"
    base = "    " if java else ""
    source = "class Canvas {\n" if java else ""
    spans = {}

    def block(statements, indent):
        lines = []
        for stmt in statements:
            if isinstance(stmt, str):
                lines.append(indent + stmt + (";" if java else ""))
                continue
            flag, yes, no = stmt
            lines.append(indent + (f"if ({flag}) {{" if java else f"if {flag}:"))
            lines.extend(block(yes, indent + "    "))
            lines.append(indent + ("} else {" if java else "else:"))
            lines.extend(block(no, indent + "    "))
            if java:
                lines.append(indent + "}")
        return lines

    for name, params, body in methods:
        args = ", ".join(("boolean " if java else "") + p for p in params)
        header = f"static void {name}({args}) {{" if java else f"def {name}({args}):"
        lines = [base + header, *block(body, base + "    ")]
        if java:
            lines.append(base + "}")
        start = len((source + base).encode())
        source += "\n".join(lines)
        spans[name] = [start, len(source.encode())]
        source += "\n\n"
    return source + "}\n" if java else source.rstrip() + "\n", spans


def _palette(size):
    if size == 2:
        return [_branch("light", ["dot()"], ["arc()"])]
    if size == 3:
        return [_branch("light", ["dot()"], ["arc()"]), "line()"]
    return [_branch("light", ["dot()", "arc()"], ["ring()", "line()"])]


def _rows(flags, size, probe, positive, reverse):
    # Truth sets over the original arguments, independent of the emitted methods.
    universe = set(range(1 << len(flags)))
    columns = [{r for r in universe if r & (1 << i)} for i in range(len(flags))]
    left = columns[0]
    right = universe - left
    active = columns[probe]
    if not positive:
        active = universe - active
    paint_left = left & active
    paint_right = right - active
    light = (paint_left & columns[-1]) | (paint_right & columns[1])
    painted = paint_left | paint_right
    if reverse:
        light = painted - light
    dark = painted - light
    sets = {2: [light, dark], 3: [light, dark, painted], 4: [light, light, dark, dark]}
    return [sorted(s) for s in sets[size]]


def _exercise(runtime, heldout, shape, variant):
    cyclic = variant is None
    flags = _FLAGS[:(2, 3, 4, 3)[shape]]
    size = (2, 3, 4, 2)[shape]
    probe = 1 if variant == 1 else 0
    positive = variant != 2
    methods = []
    paths = []
    for left, name in ((True, "wash"), (False, "shade")):
        tint = flags[-1] if left else flags[1]
        args = [flags[probe], tint]
        params = ["openInk", "light"]
        if shape == 3 or (runtime and left):
            args.reverse()
            params.reverse()
        paths.append([f"{name}({', '.join(args)})"])
        draw = ["brush(light)"] if heldout else _palette(size)
        if cyclic and left:
            draw = ["paint(" + ", ".join("light" for _ in flags) + ")"]
        if runtime and not heldout and not (cyclic and left):
            draw = [_branch("light", draw[0][2], draw[0][1]), *draw[1:]]
        yes, no = (draw, ["return"]) if left == positive else (["return"], draw)
        methods.append((name, params, [_branch("openInk", yes, no)]))
    if shape == 3:
        entry = [_branch(flags[0], [*paths[0], "return"], paths[1])]
    else:
        entry = [_branch(flags[0], *paths)]
    methods.insert(0, ("paint", flags, entry))
    if heldout:
        body = _palette(size)
        if runtime:
            body = [_branch("light", body[0][2], body[0][1]), *body[1:]]
        methods.append(("brush", ["light"], body))
    pens = _PENS[:size]
    methods.extend((pen, [], ["return"]) for pen in pens)
    rows = None if cyclic else _rows(flags, size, probe, positive, runtime)
    return methods, pens, rows


def cases():
    result = []
    for model, split in product(("platform", "runtime"), ("calibration", "heldout")):
        layouts = [*product(range(4), range(3)), (0, None), (2, None)]
        for shape, variant in layouts:
            methods, pens, rows = _exercise(model == "runtime", split == "heldout", shape, variant)
            family = "canvas_" + _digest(methods)[:16]
            count = len(methods[0][1])
            expected = "unknown"
            if rows is not None:
                covered = set().union(*rows)
                expected = "all" if len(covered) == 1 << count else "some" if covered else "none"
            for language in ("java", "python"):
                source, spans = _render(language, methods)
                result.append(dict(
                    id=f"{family}_{language}", language=language,
                    file=family + (".java" if language == "java" else ".py"),
                    source=source, model=model, inputs=count, entry=spans["paint"],
                    components=[spans[p] for p in pens],
                    rows=None if rows is None else [r.copy() for r in rows],
                    expected=expected, family=family, split=split,
                    group="protection" if rows is None else "regular",
                ))
    return sorted(result, key=lambda item: item["id"])


def registration():
    data = cases()
    return {
        "cases": _digest(data),
        "inputs": _digest([{k: v for k, v in c.items() if k not in ("rows", "expected")}
                           for c in data]),
        "labels": _digest([{k: c[k] for k in ("id", "rows", "expected")} for c in data]),
    }
