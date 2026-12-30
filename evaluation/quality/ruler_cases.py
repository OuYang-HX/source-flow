"""Deterministic Java arithmetic fixtures. Only Python data is evaluated."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

BITS = {"byte": 8, "int": 32, "long": 64}
DOMAIN = range(-128, 128)


def signed(value, kind):
    half = 1 << (BITS[kind] - 1)
    return (value + half) % (half * 2) - half


def plans():
    # Each step describes destination type, name, source and signed adjustment.
    for i in range(12):
        k = (i + 1) * (-1 if i % 2 else 1)
        edge = (2147483647 - 3 * i) * (1 if i % 2 else -1)
        a = ("int", "a", "x", k)
        b = ("int", "b", "a", -3 * k)
        c = ("long", "c", "b", 0)
        first = ("int", "a", "x", edge)
        second = ("int", "b", "a", -edge - k)
        clip = [("x", "<", -85 + i), ("x", ">", 90 - i)]
        yield "copy", [], [a, ("int", "b", "a", 0)], "b", "x"
        yield "offset", [], [a, b, ("int", "c", "b", i + 3)], "c", "a"
        yield "fork", clip, [a, b, ("int", "c", "a", 7 + i)], "b", "c"
        yield "widen", [], [a, b, c, ("long", "d", "c", edge)], "d", "x"
        yield "edge", [], [first, ("long", "b", "a", 0)], "b", "x"
        yield "recover", clip, [first, second, c], "c", "a"
        yield "promote", clip, [a, ("long", "b", "a", edge)], "b", "x"
        yield "cycle", [], [first, second, ("int", "c", "b", edge),
                            ("long", "d", "c", -k)], "d", "b"


def guards():
    for i in range(4):
        a = ("int", "a", "x", 19 + i)
        chain = [("int", f"p{j+1}", f"p{j}" if j else "a",
                  (-1)**j * (i + j + 1)) for j in range(14)]
        yield "depth", [], [a, *chain], "p14", "x"
        yield "pair", [], [a, ("long", "b", "y", i + 2)], "a", "b"
        yield "rewrite", [], [a, ("int", "a", "a", -i - 4)], "a", "x"
        yield "overlap", [("x", "<", i), ("x", "<", i + 3)], [a], "a", "x"
        yield "narrow", [], [a, ("byte", "b", "a", 0)], "b", "x"


def truth(steps, cuts, left, right, pair, result):
    values = set()
    reached = 0
    for x, y in product(DOMAIN, DOMAIN if pair else (0,)):
        env = {"x": x, "y": y}
        if any(env[v] < n if op == "<" else env[v] > n for v, op, n in cuts):
            continue
        reached += 1
        for kind, name, src, delta in steps:
            # Arithmetic on byte promotes to int. Long adjustments use L literals.
            val = signed(env[src] + delta, "long" if kind == "long" else "int")
            env[name] = signed(val, kind)
        values.add(signed(env[left] - env[right], result))
    return dict(values=sorted(values), reached=reached, inputs=256**(1 + pair))


def build(index, guard, family, cuts, steps, left, right):
    pair = any(src == "y" for _, _, src, _ in steps)
    types = {"x": "byte", "y": "byte"}
    body = [f"    if ({v} {op} {n}) return 0;" for v, op, n in cuts]
    for kind, name, src, delta in steps:
        expr = src
        if delta:
            op = "+" if delta > 0 else "-"
            suffix = "L" if kind == "long" else ""
            expr += f" {op} {abs(delta)}{suffix}"
        if kind == "byte":
            expr = "(byte) " + expr
        decl = "" if name in types else kind + " "
        body.append(f"    {decl}{name} = {expr};")
        types[name] = kind
    result = "long" if "long" in (types[left], types[right]) else "int"
    args = "byte x, byte y" if pair else "byte x"
    header = f"class Paint {{\n  static {result} width({args}) {{\n"
    prefix = header + "\n".join(body) + "\n    return "
    target = f"{left} - {right}"
    source = prefix + target + ";\n  }\n}\n"
    return dict(id=f"ruler-{index:03}", family=family, guard=guard, storage=result, source=source,
                start=len(prefix.encode()), end=len((prefix + target).encode()),
                **truth(steps, cuts, left, right, pair, result))


def cases():
    return [build(i, flag, *plan) for i, (flag, plan) in enumerate(
        [(False, p) for p in plans()] + [(True, p) for p in guards()], 1)]


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def registration(rows):
    public = [{k: row[k] for k in ("id", "source", "start", "end", "storage")} for row in rows]
    return dict(generator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=sha256(canonical(public)).hexdigest(),
                truth_sha256=sha256(canonical(rows)).hexdigest(),
                main=sum(not r["guard"] for r in rows), guards=sum(r["guard"] for r in rows))
