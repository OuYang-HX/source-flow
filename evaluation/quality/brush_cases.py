"""Frozen drawing exercises. The oracle consumes plans only."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path


@dataclass(frozen=True)
class Plan:
    family: str
    loop: str
    route: str
    helpers: bool
    nested: bool
    n: int
    bound: int
    dark: bool
    shift: int
    guard: int
    rule: int
    edge: int


def plans():
    for family, loop, route, helpers, nested in (
        ("palette", "for", "plain", True, False),
        ("firstStroke", "do", "plain", False, False),
        ("skipLine", "for", "skip", False, False),
        ("skipArc", "while", "skip", True, False),
        ("skipDot", "do", "skip", False, False),
        ("chooseLine", "for", "switch", False, False),
        ("chooseDot", "do", "switch", True, False),
        ("layers", "while", "switch", True, True),
    ):
        for i in range(20):
            yield Plan(family, loop, route, helpers, nested,
                       i % 4, (i * 3 + i // 4) % 6, i % 3 == 0,
                       (i // 3) % 3, (i + i // 4) % 5,
                       (i // 2 + i // 5) % 4, 1 + (i * 3) % 7)


def trace(p, mask, enabled):
    # Unroll bounded stroke slots, without emulating Java control statements.
    ink = mask % 3
    warm = (mask % 2 == 1) == p.dark
    visits = 0
    first = None
    slots = max(int(p.loop == "do"), p.bound)
    for layer in range(1 + int(p.nested)):
        for step in range(1, slots + 1):
            key = (step + layer + mask + p.shift) % 3
            if p.route != "plain" and key == 0:
                ink += 1
                continue
            if p.route == "switch" and key == 1:
                ink += 2
            else:
                ink += int(warm)
            if p.guard in (1, 3) and not warm and step == 2:
                return [first or "returned", visits, False]
            if p.guard in (2, 3) and enabled and key == 2 and ink > 1:
                return [first or "earlierStop", visits, False]
            if p.guard == 4 and key != 1:
                continue
            visits += 1
            if not enabled:
                first = "skipped"
                continue
            ok = (ink < p.edge, step != p.edge, warm or ink % 2 == 0,
                  ink + step <= p.edge)[p.rule]
            first = first or ("passed" if ok else "stopped")
            if not ok:
                return [first, visits, True]
    return [first or "bypassed", visits, False]


def render(p, name):
    args = ["red", "blue", "gold"][:p.n]
    mask = " + ".join(f"({a} ? {1 << j} : 0)" for j, a in enumerate(args)) or "0"
    dark = str(p.dark).lower()
    bound = str(p.bound)
    lines = [f"class {name} {{", "    // 画笔练习"]
    if p.helpers:
        access = ("private ", "protected ", "public ", "")
        lines.extend([
            f"    {access[p.n]}static final int WIDTH = {bound};",
            f"    {access[(p.n+1)%4]}static final boolean DARK = {dark};",
            "    private static int shade(int color, int row) {",
            f"        return (color + row + {p.shift}) % 3;",
            "    }",
            "    public static boolean mix(boolean bright) {",
            "        return bright == DARK;",
            "    }",
        ])
        bound = "WIDTH"
    warm = "mix(seed % 2 == 1)" if p.helpers else f"(seed % 2 == 1) == {dark}"
    key = ("shade(seed + layer, step)" if p.helpers else
           f"(step + layer + seed + {p.shift}) % 3")
    params = ", ".join("boolean " + a for a in args)
    lines.extend([f"    void paint({params}) {{", f"        int seed = {mask};",
                  "        int ink = seed % 3;", f"        boolean warm = {warm};"])
    pad = "        "
    if p.nested:
        lines.append(pad + "for (int layer = 0; layer < 2; layer++) {")
        pad += "    "
    else:
        lines.append(pad + "int layer = 0;")
    if p.loop == "for":
        lines.append(pad + f"for (int step = 1; step <= {bound}; step++) {{")
    else:
        lines.append(pad + "int step = 0;")
        # A nonconstant local keeps zero-bound while bodies reachable in Java.
        lines.append(pad + ("do {" if p.loop == "do" else f"while (step < {bound}) {{"))
        lines.append(pad + "    step++;")
    body = [f"int key = {key};"]
    if p.route == "switch":
        body += ["switch (key) {", "    case 0:", "        ink++;",
                 "        continue;", "    case 1:", "        ink += 2;",
                 "        break;", "    default:", "        if (warm) ink++;", "}"]
    else:
        if p.route == "skip":
            body += ["if (key == 0) {", "    ink++;", "    continue;", "}"]
        body += ["if (warm) ink++;"]
    if p.guard in (1, 3):
        body.append("if (!warm && step == 2) return;")
    if p.guard in (2, 3):
        body.append("assert key != 2 || ink <= 1;")
    if p.guard == 4:
        body.append("if (key == 1) {")
    expr = (f"ink < {p.edge}", f"step != {p.edge}", "warm || ink % 2 == 0",
            f"ink + step <= {p.edge}")[p.rule]
    target = f"assert {expr};"
    body.append(("    " if p.guard == 4 else "") + target)
    if p.guard == 4:
        body.append("}")
    lines.extend(pad + "    " + line for line in body)
    lines.append(pad + ("}" if p.loop != "do" else f"}} while (step < {bound});"))
    if p.nested:
        lines.append("        }")
    return "\n".join(lines + ["    }", "}", ""]), target


def record(name, family, source, target, truth):
    raw = source.encode()
    token = target.encode()
    assert raw.count(token) == 1
    start = raw.index(token)
    return dict(id=name, language="java", file=name + ".java", source=source,
                start=start, end=start + len(token), family=family,
                group="regular" if truth is not None else "protection", truth=truth)


def frozen():
    rows = []
    for number, p in enumerate(plans(), 1):
        name = f"Brush{number:03}"
        truth = {mode: [trace(p, m, mode == "enabled") for m in range(1 << p.n)]
                 for mode in ("enabled", "disabled")}
        source, target = render(p, name)
        rows.append(record(name, p.family, source, target, truth))
    for number, (field, expr) in enumerate((
        ("static int paintLevel;", "paintLevel > 0"),
        ("static boolean wet;", "wet"),
        ("static int dots;\n    static int dab() { return ++dots; }", "dab() == 1"),
        ("static boolean fill;\n    static boolean flip() { fill = !fill; return fill; }", "flip()"),
    ), 1):
        name = f"Canvas{number:03}"
        target = f"assert {expr};"
        source = (f"class {name} {{\n    {field}\n    void paint() {{\n"
                  f"        {target}\n    }}\n}}\n")
        rows.append(record(name, "mutable", source, target, None))
    return rows


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def registration():
    rows = frozen()
    return {
        "generator_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "inputs_sha256": digest([{k: v for k, v in r.items() if k != "truth"} for r in rows]),
        "labels_sha256": digest([{"id": r["id"], "truth": r["truth"]} for r in rows]),
    }
