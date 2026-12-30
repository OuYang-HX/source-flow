"""Finite Java arithmetic exercises. No Java runtime or source evaluation."""
import hashlib
import json
import operator
from itertools import product

_OP = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_BITS = {"byte": 8, "char": 16, "short": 16, "int": 32, "long": 64}
_DOMAIN = range(-128, 128)


def _wrap(n, kind):
    modulus = 1 << _BITS[kind]
    offset = 0 if kind == "char" else modulus // 2
    return (n + offset) % modulus - offset


def _exercise(family, i, group, split):
    pair = family in ("roots", "mixed")
    params = "byte x, byte y" if pair else "byte x"
    lines = ["class Paper {", f"    static long draw({params}) {{"]
    env = {"x": ("byte", list(_DOMAIN))}
    if pair:
        xs, ys = zip(*product(_DOMAIN, repeat=2))
        env = {"x": ("byte", xs), "y": ("byte", ys)}

    def put(name, base, op="", arg=None, kind="int", wide=False, cast=False):
        src, data = env[base]
        expr = base
        if op:
            if isinstance(arg, str):
                other, column = env[arg]
            else:
                other = "long" if wide else "int"
                column = [arg] * len(data)
            expr += f" {op} {arg}" + ("L" if wide else "")
            width = "long" if "long" in (src, other) else "int"
            data = [_wrap(_OP[op](a, b), width) for a, b in zip(data, column)]
        if cast:
            expr = f"({kind})({expr})"
            data = [_wrap(a, kind) for a in data]
        decl = "" if name in env else kind + " "
        lines.append(f"        {decl}{name} = {expr};")
        env[name] = kind, data
        return name

    def steps(prefix, root, count):
        for j in range(count):
            root = put(prefix + str(j), root, "+-"[(i + j) % 2], k + j * j)
        return root

    k = 7 + 9 * i
    edge = (2147483647 - k) if i % 2 == 0 else (-2147483648 + k)
    if family == "chain":
        left = steps("a", "x", 5 + i % 4)
        right = put("b", "x", "-", k + 2)
    elif family == "fork":
        shared = steps("s", "x", 2)
        left = steps("a", shared, 3 + i % 4)
        right = steps("b", shared, 2 + i % 4)
    elif family == "promotion":
        left = put("a", "x", "+", edge, "long", wide=i % 3 != 0)
        right = put("b", "x", "+", edge - 2, "long", wide=i % 3 == 0)
    elif family == "boundary":
        a = put("a", "x", "+", edge)
        left = put("b", a, "+-"[i % 2], k + 5)
        right = put("c", "x", "-+"[i % 2], k, "long" if i % 4 < 2 else "int")
    elif family == "narrow":
        kind = ("byte", "short", "char")[i % 3]
        delta = {"byte": k, "short": 32767 - k, "char": -k}[kind]
        left = put("a", "x", "+", delta, kind, cast=True)
        right = put("b", "x", "-", k + 1)
    elif family == "copy":
        a = put("a", "x", kind="byte")
        b = put("b", a, "-", k)
        left = put("c", b, kind="long" if i % 2 else "int")
        right = put("d", b) if i % 3 == 0 else put("d", "x", "+", -k + i % 3)
    elif family == "roots":
        left = put("a", "x", "+", k)
        right = put("b", "y", "-", k)
    elif family == "mixed":
        a = put("a", "x", "+", "y")
        left = put("b", a, "-", k)
        right = put("c", "x", "+", k)
    elif family == "rewrite":
        a = put("a", "x", "+", k)
        right = put("b", a)
        left = put("a", a, "-", k + 1, "int", cast=False)
    elif family == "deep":
        left = steps("a", "x", 9 + i)
        right = put("b", "x", "+", k)
    elif family == "square":
        a = put("a", "x", "-", k)
        left = put("b", a, "*", a)
        right = put("c", "x", "+", k)
    else:
        raise ValueError(family)

    if i % 2:
        left, right = right, left
    prefix = "\n".join(lines) + "\n        return "
    expr = f"{left} - {right}"
    start = len(prefix.encode())
    lt, lv = env[left]
    rt, rv = env[right]
    width = "long" if "long" in (lt, rt) else "int"
    return dict(id=f"{family}_{i:02d}", group=group, split=split, family=family,
                source=prefix + expr + ";\n    }\n}\n",
                target=[start, start + len(expr.encode())],
                values=sorted({_wrap(a - b, width) for a, b in zip(lv, rv)}),
                storage=width, inputs=len(lv))


def frozen():
    out = []
    for family in ("chain", "fork", "promotion", "boundary", "narrow", "copy"):
        for i in range(12):
            split = "holdout" if i in (2, 4, 9, 11) else "calibration"
            out.append(_exercise(family, i, "regular", split))
    for family in ("roots", "mixed", "rewrite", "deep", "square"):
        for i in range(6 if family in ("roots", "square") else 4):
            split = "holdout" if i % 4 in (1, 2) else "calibration"
            out.append(_exercise(family, i, "protection", split))
    return out


def registration():
    rows = frozen()

    def digest(records):
        raw = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    return dict(count=len(rows),
                input_sha256=digest([{k: v for k, v in row.items() if k != "values"}
                                     for row in rows]),
                labels_sha256=digest([dict(id=r["id"], values=r["values"]) for r in rows]))
