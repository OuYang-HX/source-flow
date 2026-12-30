"""Finite classroom transcripts. Java is emitted as text only."""
import hashlib
import operator
from collections import Counter

_OP = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
       ">=": operator.ge, "+": operator.add, "-": operator.sub,
       "*": operator.mul}


def _expr(x):
    if isinstance(x, str):
        return x
    if isinstance(x, (int, bool)):
        return str(x).lower()
    op, *args = x
    if op == "!":
        return "!" + _expr(args[0])
    if op.isalpha():
        return op + "(" + ", ".join(map(_expr, args)) + ")"
    return f"({_expr(args[0])} {op} {_expr(args[1])})"


def _value(x, env, constants, functions):
    if isinstance(x, str):
        if x.startswith('"'):
            return x  # All strings are interned literals.
        return env[x] if x in env else constants[x]
    if isinstance(x, (int, bool)):
        return x
    op, *args = x
    first = _value(args[0], env, constants, functions)
    if op == "!":
        return not first
    if op == "&&" and not first:
        return False
    if op == "||" and first:
        return True
    if op in functions:
        _, params, body = functions[op]
        values = [first] + [_value(a, env, constants, functions) for a in args[1:]]
        local = dict(zip((p for _, p in params), values, strict=True))
        return _value(body, local, constants, functions)
    second = _value(args[1], env, constants, functions)
    return second if op in ("&&", "||") else _OP[op](first, second)


def _run(block, env, constants, functions, enabled):
    def val(x):
        return _value(x, env, constants, functions)

    for kind, *a in block:
        if kind == "return":
            return "return"
        if kind == "target":
            if not enabled:
                return "skip"
            return "pass" if val(a[0]) else "fail"
        if kind == "assert":
            if enabled and not val(a[0]):
                return "prior"
        elif kind in ("set", "boolean", "int", "String"):
            env[a[0]] = val(a[1])
        elif kind == "if":
            result = _run(a[1] if val(a[0]) else a[2], env, constants, functions, enabled)
            if result:
                return result
        elif kind == "switch":
            key = val(a[0])
            body = next((b for k, b in a[1] if k == key), a[2])
            result = _run(body, env, constants, functions, enabled)
            if result:
                return result
        elif kind in ("while", "for"):
            for i in range(a[0]):
                env["step"] = i
                result = _run(a[1], env, constants, functions, enabled)
                if result:
                    return result
        else:
            raise ValueError(kind)
    return None


def _lines(block, indent="        "):
    deeper = indent + "    "
    for kind, *a in block:
        if kind == "return":
            yield indent + "return;"
        elif kind in ("assert", "target"):
            yield indent + ("@" if kind == "target" else "") + "assert " + _expr(a[0]) + ";"
        elif kind in ("set", "boolean", "int", "String"):
            prefix = "" if kind == "set" else kind + " "
            yield indent + prefix + a[0] + " = " + _expr(a[1]) + ";"
        elif kind == "if":
            yield indent + "if (" + _expr(a[0]) + ") {"
            yield from _lines(a[1], deeper)
            if a[2]:
                yield indent + "} else {"
                yield from _lines(a[2], deeper)
            yield indent + "}"
        elif kind == "switch":
            yield indent + "switch (" + _expr(a[0]) + ") {"
            for key, body in a[1] + [(None, a[2])]:
                yield deeper + ("default:" if key is None else f"case {key}:")
                yield from _lines(body, deeper + "    ")
                yield deeper + "    break;"
            yield indent + "}"
        elif kind in ("while", "for"):
            if kind == "for":
                yield indent + f"for (int step = 0; step < {a[0]}; step++) {{"
            else:
                yield indent + "int step = 0;"
                yield indent + f"while (step < {a[0]}) {{"
            yield from _lines(a[1], deeper)
            if kind == "while":
                yield deeper + "step++;"
            yield indent + "}"
        else:
            raise ValueError(kind)


def _params(pairs):
    return ", ".join(t + " " + n for t, n in pairs)


def _case(group, j, arity, block, constants=None, functions=None, extra=(), guard=False):
    constants, functions = constants or {}, functions or {}
    tag = hashlib.sha256(f"paper-43/{group}/{j}".encode()).hexdigest()[:12]
    name = "Page" + tag
    names = ("red", "blue", "gold")[:arity]
    lines = ["class " + name + " {", "    // 色卡 · étude", *extra]
    for key, value in constants.items():
        t = "boolean" if type(value) is bool else "int"
        lines.append(f"    private static final {t} {key} = {_expr(value)};")
    for key, (t, params, body) in functions.items():
        lines += [f"    private static {t} {key}({_params(params)}) {{",
                  "        return " + _expr(body) + ";", "    }"]
    params = _params(("boolean", n) for n in names)
    lines += ["    static void draw(" + params + ") {", *_lines(block), "    }", "}", ""]
    prefix, suffix = "\n".join(lines).split("@")
    start = len(prefix.encode())
    end = start + len(suffix.split(";", 1)[0].encode()) + 1
    outcomes = []
    if not guard:
        for bits in range(1 << arity):
            row = {"bits": bits}
            for mode in ("enabled", "disabled"):
                env = {n: bool(bits & (1 << i)) for i, n in enumerate(names)}
                row[mode] = _run(block, env, constants, functions, mode == "enabled") or "bypass"
            outcomes.append(row)
    return dict(id=tag, language="java", file=name + ".java", source=prefix + suffix,
                start=start, end=end, group=group, arity=arity,
                outcomes=None if guard else outcomes)


def _pages():
    for j in range(8):
        x = ("!", "red") if j & 1 else "red"
        y = ("!", "blue") if j & 2 else "blue"
        z = ("!", "gold") if j & 4 else "gold"
        join = "&&" if j & 4 else "||"
        op = "!=" if j & 4 else "=="
        count = j % 5
        leave = [("return",)]
        flip = ("set", "ink", ("!", "ink"))
        add = ("set", "dots", ("+", "dots", 1))
        sub = ("set", "dots", ("-", "dots", 1))

        yield _case("paper", j, 0, [
            ("int", "dots", j),
            ("boolean", "ink", ("<", "dots", "EDGE")),
            ("target", (op, "ink", "DARK"))],
            {"EDGE": 4, "DARK": bool(j & 1)})
        yield _case("fold", j, 3, [
            ("if", (join, x, y), [("if", z, leave, [])],
             [("target", ("==", x, ("||", y, z)))])])
        yield _case("border", j, 3, [
            ("assert", ("||", x, y)),
            ("if", y, [("assert", z)], [("if", z, leave, [])]),
            ("target", ("!=", x, z))])
        yield _case("wash", j, 2, [
            ("String", "paint", '"rose"'),
            ("if", x, [("set", "paint", '"jade"')], []),
            ("if", y, [("set", "paint", '"rose"')], []),
            ("target", (op, "paint", '"jade"'))])
        yield _case("tile", j, 2, [
            ("boolean", "ink", x),
            ("if", y, [flip], [("set", "ink", (join, "ink", y))]),
            ("target", (op, "ink", x))])
        yield _case("line", j, 1, [
            ("int", "dots", j),
            ("if", x, [add], [sub]),
            ("target", ("<", "dots", "EDGE"))], {"EDGE": j + j % 3 - 1})
        paths = [("int", "dots", 0),
                 ("if", x, [add], []), ("if", y, [("set", "dots", ("+", "dots", 2))], [])]
        yield _case("palette", j, 3, paths + [
            ("switch", "dots", [(0, [add]), (1, [sub]), (2, [("if", z, leave, [])])],
             [("set", "dots", j)]),
            ("target", (op, "dots", j % 3))])
        yield _case("panel", j, 3, paths + [
            ("switch", "dots", [(j % 4, [("target", (op, x, z))]),
                                ((j + 1) % 4, [("assert", y)])], [sub])])

        for kind in ("for", "while"):
            n = count if kind == "for" else (j + 2) % 5
            yield _case("trace_" + kind, j, 2, [
                ("int", "dots", j % 2),
                (kind, n, [("if", ("&&", x, ("==", "step", j % 3)), leave, []),
                           ("if", y, [add], [sub])]),
                ("target", (">=", "dots", j % 3))])
            yield _case("shade_" + kind, j, 2, [
                ("boolean", "ink", x),
                (kind, n, [flip, ("if", ("==", "step", j % 2),
                                  [("target", (op, "ink", y))], [])])])

        funcs = {"mix": ("int", [("int", "amount")], ("+", "amount", "BASE")),
                 "light": ("boolean", [("int", "amount"), ("boolean", "warm")],
                           (op, ("<", ("mix", "amount"), 4), "warm")),
                 "tint": ("boolean", [("boolean", "warm"), ("int", "amount")],
                          ("!", ("light", "amount", "warm")))}
        constants = {"BASE": j % 3}
        calls = [("<", ("mix", "dots"), 3), ("light", "dots", z), ("tint", z, "dots")]
        for depth, call in enumerate(calls, 1):
            yield _case("brush_" + str(depth), j, 3, paths + [
                ("target", (op, call, x))], constants, dict(list(funcs.items())[:depth]))
        yield _case("canvas", j, 3, paths + [
            ("assert", ("||", x, z)),
            ("for" if j & 1 else "while", 1 + j % 4, [
                ("switch", "dots", [(0, [add]), (1, [("if", z, leave, [add])])],
                 [("if", calls[1], [sub], [add])])]),
            ("if", (join, y, z), [("target", calls[2])], [])], constants, funcs)

    # Intentionally unscored. No sample is compiled or executed.
    for j in range(4):
        yield _case("guard_limit", j, 1, [
            ("int", "dots", 0),
            ("while" if j % 2 else "for", 5 + j, [add]),
            ("target", ("==", "red", ("==", "dots", 6)))], guard=True)
    for j in range(4):
        yield _case("guard_state", j, 1, [
            ("if", "red", [("set", "shade", j)], []),
            ("target", ("==", "shade", j + 1))],
            extra=["    private static int shade;"], guard=True)


def frozen():
    return sorted(_pages(), key=lambda row: row["id"])


def registration():
    import json

    def digest(value):
        data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode()).hexdigest()

    rows = frozen()
    outcomes = [r for c in rows for r in c["outcomes"] or ()]
    return {
        "version": 1,
        "sha256": digest(rows),
        "total": len(rows),
        "protected": sum(c["outcomes"] is None for c in rows),
        "groups": dict(Counter(c["group"] for c in rows)),
        "arities": dict(Counter(str(c["arity"]) for c in rows)),
        "vectors": len(outcomes),
        "enabled": dict(Counter(r["enabled"] for r in outcomes)),
        "disabled": dict(Counter(r["disabled"] for r in outcomes)),
        "members": {c["id"]: digest(c) for c in rows},
    }
