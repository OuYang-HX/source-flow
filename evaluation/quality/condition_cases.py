"""Render classroom exercises and enumerate their finite Boolean semantics."""
import json
from pathlib import Path

PARAMS = ("ink", "wash", "line", "dot")
a, b, c, d = PARAMS
x, y = "shade", "tint"


def neg(e):
    return ("not", e)


def both(e, f):
    return ("and", e, f)


def either(e, f):
    return ("or", e, f)


def branch(e, yes, no=()):
    return ("if", e, yes, no)


def declare(name, e):
    return ("let", name, e)


def assign(name, e):
    return ("set", name, e)


def prior(e):
    return ("assert", e)


def target(e):
    return ("target", e)


stop = ("return",)

# Each row declares its expected group independently of enumeration.
DEMOS = (
    (1, "fails", (target(a),)),
    (0, "safe", (target(True),)),
    (1, "unreachable", (branch(a, (stop,)), branch(a, (target(False),)))),
)

CASES = (
    (0, "fails", (declare(x, True), assign(x, neg(x)), target(x))),
    (2, "safe", (branch(both(a, b), (stop,)), target(either(neg(a), neg(b))))),
    (2, "unreachable", (prior(a), prior(neg(a)), target(b))),
    (2, "fails", (prior(either(a, b)), target(both(a, b)))),
    (1, "unreachable", (branch(both(a, neg(a)), (target(a),)),)),
    (2, "safe", (declare(x, a), branch(b, (assign(x, True),)), target(either(x, neg(b))))),
    (3, "fails", (branch(a, (branch(b, (stop,)), target(c)), (prior(b),)),)),
    (3, "safe", (prior(either(a, b)), branch(c, (prior(neg(b)), target(a))),)),
    (3, "unreachable", (declare(x, either(a, b)), branch(x, (stop,)),
                        branch(c, (branch(b, (target(c),)),)))),
    (4, "safe", (declare(x, both(a, b)), declare(y, either(c, d)),
                 branch(neg(y), (stop,)), target(either(x, y)))),
    (4, "fails", (declare(x, both(a, b)), declare(y, either(c, d)),
                  branch(neg(y), (stop,)), target(both(x, y)))),
    (2, "unreachable", (declare(x, a), branch(b, (assign(x, neg(a)),)),
                        prior(b), branch(both(a, x), (target(False),)))),
    (2, "safe", (declare(x, a), declare(y, b),
                 branch(x, (assign(y, neg(y)),), (assign(y, True),)),
                 branch(b, (stop,)), target(y))),
    (3, "fails", (branch(a, (prior(c),), (branch(b, (stop,)),)),
                  branch(neg(c), (target(a),)))),
    (4, "unreachable", (prior(either(a, b)), branch(c, (stop,)),
                        branch(d, (prior(neg(a)), branch(neg(b), (target(c),)))))),
    (1, "safe", (branch(a, (prior(False),), (target(neg(a)),)),)),
    (2, "fails", (declare(x, a), branch(b, (assign(x, neg(x)),)),
                  target(either(x, neg(a))), prior(False))),
    (0, "unreachable", (prior(False), target(True))),
    (3, "unreachable", (branch(neg(a), (stop,)), branch(b, (stop,)),
                        branch(either(neg(a), b), (target(c),)))),
    (4, "fails", (prior(a), branch(b, (stop,)), branch(c, (prior(False),)),
                  branch(neg(c), (target(d),)))),
    (3, "safe", (declare(x, neg(c)), branch(a, (assign(x, b),)),
                 branch(x, (target(either(b, neg(a))),)), prior(False))),
)


def value(e, env):
    if isinstance(e, bool):
        return e
    if isinstance(e, str):
        return env[e]
    left = value(e[1], env)
    if e[0] == "not":
        return not left
    if e[0] == "and":
        return left and value(e[2], env)
    if e[0] == "or":
        return left or value(e[2], env)
    raise ValueError(e)


def walk(block, env, enabled):
    for op, *args in block:
        if op == "return":
            return "return"
        if op == "if":
            result = walk(args[1] if value(args[0], env) else args[2], env, enabled)
            if result is not None:
                return result
        elif op in ("let", "set"):
            name, e = args
            assert (name in env) == (op == "set")
            env[name] = value(e, env)
        elif op == "assert":
            if enabled and not value(args[0], env):
                return "prior"
        elif op == "target":
            if not enabled:
                return "skip"
            return "pass" if value(args[0], env) else "fail"
        else:
            raise ValueError(op)
    return None


def outcomes(n, block):
    rows = []
    for bits in range(1 << n):
        env = {name: bool(bits & (1 << i)) for i, name in enumerate(PARAMS[:n])}
        row = {"bits": bits}
        for mode in ("enabled", "disabled"):
            row[mode] = walk(block, env.copy(), mode == "enabled") or "bypass"
        rows.append(row)
    return rows


def render(java, name, n, block):
    lines, marks = [], []
    suffix = ";" if java else ""

    def expr(e):
        if isinstance(e, bool):
            return str(e).lower() if java else str(e)
        if isinstance(e, str):
            return e
        op = e[0]
        if op == "not":
            return "(" + ("!" if java else "not ") + expr(e[1]) + ")"
        symbol = {"and": "&&", "or": "||"}[op] if java else op
        return f"({expr(e[1])} {symbol} {expr(e[2])})"

    def emit(body, level):
        pad = "    " * level
        for op, *args in body:
            if op == "if":
                cond, yes, no = args
                test = expr(cond)
                lines.append(pad + (f"if ({test}) {{" if java else f"if {test}:"))
                emit(yes, level + 1)
                if no:
                    lines.append(pad + ("} else {" if java else "else:"))
                    emit(no, level + 1)
                if java:
                    lines.append(pad + "}")
                continue
            if op == "return":
                statement = "return"
            elif op in ("let", "set"):
                prefix = "boolean " if java and op == "let" else ""
                statement = prefix + args[0] + " = " + expr(args[1])
            elif op in ("assert", "target"):
                statement = "assert " + expr(args[0])
            else:
                raise ValueError(op)
            if op == "target":
                start = len(("\n".join(lines) + "\n" + pad).encode())
                marks.append((start, start + len((statement + suffix).encode())))
            lines.append(pad + statement + suffix)

    if java:
        params = ", ".join("boolean " + p for p in PARAMS[:n])
        lines.extend(["// 绘画", f"class {name} {{", f"    static void draw({params}) {{"])
        emit(block, 2)
        lines.extend(["    }", "}"])
    else:
        params = ", ".join(p + ": bool" for p in PARAMS[:n])
        lines.extend(["# 绘画", f"def draw({params}):"])
        emit(block, 1)
    (span,) = marks
    return ("\n".join(lines) + "\n", *span)


def generate(prefix, cases):
    items = []
    for number, (n, group, block) in enumerate(cases, 1):
        name = f"{prefix}{number:02d}"
        for language, ext in (("java", ".java"), ("python", ".py")):
            source, start, end = render(language == "java", name, n, block)
            items.append(dict(id=name + "_" + language, file=name + ext,
                              language=language, source=source, start=start, end=end,
                              group=group, arity=n, outcomes=outcomes(n, block)))
    return items


def frozen():
    return generate("Canvas", CASES)


def fixtures():
    return generate("Demo", DEMOS)


if __name__ == "__main__":
    path = Path(__file__).parent / "results/condition_cases/registration.json"
    path.write_text(json.dumps(frozen(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
