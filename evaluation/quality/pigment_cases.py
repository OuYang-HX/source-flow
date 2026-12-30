"""Frozen pigment classroom exercises. Java is inert text throughout."""
import hashlib
import json
from pathlib import Path


def _case(number, family, fields, methods, count, guard, expression, oracle=None):
    name = f"Palette{number:03d}"
    header = "final " if oracle and number % 3 == 2 else ""
    modifier = ("private ", "final ", "")[number % 3] if oracle else ""
    params = ", ".join("boolean " + x for x in "abc"[:count])
    source = f"{header}class {name} {{\n"
    for field in fields:
        source += f"    {field}\n"
    for method in methods:
        source += f"    {modifier}{method}\n"
    source += f"    void paint({params}) {{\n        // 调色\n"
    if guard:
        source += f"        if ({guard}) {{\n            "
    else:
        source += "        "
    start = len(source.encode())
    source += f"assert {expression};"
    end = len(source.encode())
    source += ("\n        }" if guard else "") + "\n    }\n}\n"
    truth = None
    if oracle:
        truth = {"enabled": [], "disabled": []}
        for i in range(1 << count):
            reached, ok = oracle(i)
            truth["enabled"].append(
                ["bypassed", 0, False] if not reached else
                ["passed", 1, False] if ok else ["stopped", 1, True])
            truth["disabled"].append(
                ["skipped", 1, False] if reached else ["bypassed", 0, False])
    return dict(id=name, language="java", file=name + ".java", source=source,
                start=start, end=end, family=family,
                group="regular" if oracle else "protection", truth=truth)


def _regular(k, v):
    n = 8 * k + v
    count = (v + k) % 4
    tone = 2 + v
    x, y, z = [s if j < count else ("true" if v & (1 << j) else "false")
               for j, s in enumerate("abc")]
    receiver = "this." if v % 2 else ""
    fields = []
    guard = ""
    scale = "int tint(int p) { return p * 2 + 1; }"
    compare = "boolean fits(int p, int q) { return p <= q; }"
    invert = "boolean clear(boolean p) { return !p; }"
    mix = "boolean blend(boolean p, boolean q) { return p && !q; }"
    high = "boolean deep(int p) { return p > base; }"
    base = f"final int base = {tone};"
    switch = f"final boolean warm = {z if count < 3 else 'true'};"
    warm = count == 3 or bool(v & 4)
    threshold = 2 * tone + v % 4 - 1
    if k == 0:
        family, methods = "reflection", [invert]
        expr = f"{receiver}clear({x}) || {y}"
        rule = lambda a,b,c: (True, a <= b)
    elif k == 1:
        family, methods = "scale", [scale]
        expr = f"{receiver}tint({tone}) >= {threshold} && ({x} || !{y})"
        rule = lambda a,b,c: (True, v % 4 <= 2 and b <= a)
    elif k == 2:
        family, methods = "mask", [mix]
        guard = f"{receiver}blend({x}, {y})"
        expr = f"{z} == {x}"
        rule = lambda a,b,c: (a > b, c == a)
    elif k == 3:
        family, methods, fields = "offset", [high], [base]
        guard = f"{x} || !{y}"
        expr = f"{receiver}deep({tone + (v % 4) - 1}) || {z}"
        rule = lambda a,b,c: (b <= a, v % 4 >= 2 or c)
    elif k == 4:
        family, methods = "bounds", [compare, scale]
        expr = f"{receiver}fits(this.tint({tone}), {threshold}) || {x}"
        rule = lambda a,b,c: (True, v % 4 >= 2 or a)
    elif k == 5:
        family, methods = "layer", [mix, invert]
        guard = f"{receiver}clear({z})"
        expr = f"!blend({x}, this.clear({y}))"
        rule = lambda a,b,c: (not c, a + b < 2)
    elif k == 6:
        family, methods, fields = "temperature", [
            "boolean match(boolean p) { return this.warm == p; }"], [switch]
        expr = f"{receiver}match({x}) != {y}"
        rule = lambda a,b,c: (True, (a + b) % 2 == warm)
    elif k == 7:
        family, methods, fields = "depth", [scale,
            "boolean dense(int p) { return tint(p) > this.base * 2; }"], [base]
        guard = f"{receiver}dense({tone - v % 2}) || {y}"
        expr = f"{x} || !{z}"
        rule = lambda a,b,c: (v % 2 == 0 or b, c <= a)
    elif k == 8:
        family, methods = "contrast", [
            "int gap(int p, int q) { return (p - q) * (q - p); }"]
        expr = f"{receiver}gap({tone}, 5) < -3 || {x}"
        rule = lambda a,b,c: (True, abs(v - 3) >= 2 or a)
    elif k == 9:
        family, methods, fields = "batch", [
            "int stock() { return this.base + 3; }", compare], [base]
        guard = f"{receiver}fits(stock(), {tone + 2 + v % 3})"
        expr = f"{x} != {y}"
        rule = lambda a,b,c: (v % 3 > 0, a + b == 1)
    elif k == 10:
        family, methods, fields = "recipe", [
            "boolean ready(boolean p, int q) { return p || q == base; }",
            "int adjust(int p) { return p - 2; }"], [base]
        expr = f"{receiver}ready({x} && {y}, adjust({tone + v % 4}))"
        rule = lambda a,b,c: (True, a + b == 2 or v % 4 == 2)
    else:
        family, methods, fields = "glaze", [invert,
            "boolean dry(boolean p) { return clear(p) || warm; }"], [switch]
        guard = f"{x} && {receiver}dry({y})"
        expr = f"this.clear({z}) || {y}"
        rule = lambda a,b,c: (a and (not b or warm), c <= b)

    def oracle(i):
        bits = i | (v & ~((1 << count) - 1))
        return rule(*(bool(bits & (1 << j)) for j in range(3)))
    return _case(n, family, fields, methods, count, guard, expr, oracle)


def _protections():
    for j in range(16):
        n = 96 + j
        name = f"Palette{n:03d}"
        fields = []
        target = "this." if j % 2 else ""
        methods = ["private boolean mix(boolean p) { return !p; }"]
        kind = j // 2
        if kind == 0:
            methods = ["boolean mix(boolean p) { return !p; }"]
        elif kind == 1:
            fields = [f"final {name} peer;",
                      f"{name}({name} brush) {{ peer = brush; }}"]
            target = "peer."
        elif kind == 2:
            fields = ["boolean wet = true;"]
            methods = ["private boolean mix(boolean p) { return wet && p; }"]
        elif kind == 3:
            fields = ["int uses = 0;"]
            methods = ["private boolean mix(boolean p) { uses++; return p; }"]
        elif kind == 4:
            methods += ["private boolean mix(int p) { return p > 0; }"]
        elif kind == 5:
            methods = ["private boolean mix(boolean p) { return p && mix(!p); }"]
        elif kind == 6:
            methods = ["protected boolean mix(boolean p) { return p; }"]
        else:
            methods = ["private boolean mix(boolean p) { return wash(p); }",
                       "private boolean wash(boolean p) { return p && mix(false); }"]
        call = target + "mix(a)"
        yield _case(n, ("virtual", "peer", "mutable", "effect", "overload",
                        "recursive", "protected", "cycle")[kind],
                    fields, methods, 2, call if j % 2 else "",
                    "b" if j % 2 else call)


def frozen():
    return [_regular(k, v) for k in range(12) for v in range(8)] + list(_protections())


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def registration():
    cases = frozen()
    return dict(generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=_digest([{k: v for k, v in c.items() if k != "truth"}
                                       for c in cases]),
                truth_sha256=_digest([dict(id=c["id"], truth=c["truth"]) for c in cases]),
                total=len(cases), counts={g: sum(c["group"] == g for c in cases)
                                         for g in ("regular", "protection")})


if __name__ == "__main__":
    out = Path(__file__).parent / "results/pigment_cases/registration.json"
    out.write_bytes(json.dumps(registration(), sort_keys=True, ensure_ascii=False,
                               separators=(",", ":")).encode())
