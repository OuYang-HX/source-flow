"""Gouache classroom exercises. Build source and interpret the lesson plan separately."""
import hashlib
import json
from itertools import product
from pathlib import Path


def _truth(expr, a, b):
    if isinstance(expr, str):
        return {"a": a, "b": b}[expr]
    op, left, *right = expr
    x = _truth(left, a, b)
    if op == "!":
        return not x
    y = _truth(right[0], a, b)
    return x and y if op == "&&" else x or y


def _syntax(expr):
    if isinstance(expr, str):
        return expr
    op, x, *y = expr
    if op == "!":
        return "!" + _syntax(x)
    return f"({_syntax(x)} {op} {_syntax(y[0])})"


def _branch(test, yes, no=()):
    return test, yes, no


def _lesson(i, test):
    a, b = "a", "b"
    either, both = ("||", a, b), ("&&", a, b)
    na, nb = ("!", a), ("!", b)
    xor = ("||", ("&&", a, nb), ("&&", na, b))
    # Reset, mark, advance, and swap act on the brush's current layer.
    n = 2 + (i // 4) % 2
    initial = i % n
    moves = {
        "wash": [0] * n, "dab": [1] * n,
        "layer": [(s + 1) % n for s in range(n)],
        "flip": [1, 0] + list(range(2, n)),
    }
    target = _branch(test, ("layer",), ("wash",) if i % 3 else ())
    B = _branch
    plans = [
        ((B(a, ("dab",)), target), a),
        ((B(nb, ("wash",), ("dab",)), target), b),
        (("wash", B(a, (B(b, ("dab",)),)), target), both),
        (("dab", B(na, ("wash",)), B(b, ("dab",)), target), either),
        (("wash", B(a, ("layer",)), B(b, ("layer",)), target), xor),
        (("layer", B(either, ("dab",), ("wash",)), target), either),
        (("wash", B(a, ("flip",)), B(b, ("flip",)), target), xor),
        ((B(a, ("wash",), ("dab",)), B(b, ("flip",)), target), ("!", xor)),
        ((B(a, (B(b, ("dab",), ("wash",)), target), ("flip",)),), b),
        ((B(b, ("layer",), (B(na, ("dab",), ("wash",)), target)),), na),
        (("wash", B(a, ("dab",)), B(either, (target,))), a),
        ((B(b, ("dab",), ("wash",)), B(both, ("flip",), (target,))), b),
        (("wash", B(na, (B(b, ("layer",)), target, "wash"))), b),
        ((B(nb, ("dab",), ("wash",)), B(a, ("layer",), (target, "flip"))), nb),
        (("wash", B(b, ("flip",)), B(a, ("flip",)), B(both, ("wash",), (target,))), xor),
        ((B(a, ("dab",), ("wash",)), B(b, (B(a, (target,), ("flip",)),))), a),
    ]
    body, expected = plans[i]
    return body, target, initial, moves, expected


def _observe(body, target, moves, initial, a, b):
    state = initial
    def visit(nodes):
        nonlocal state
        for node in nodes:
            if isinstance(node, str):
                state = moves[node][state]
                continue
            test, yes, no = node
            value = _truth(test, a, b)
            if node is target:
                return dict(state=state, condition=value)
            row = visit(yes if value else no)
            if row is not None:
                return row
        return None
    return visit(body)


def _case(k):
    protected = k >= 32
    i = (k % 16) if not protected else (k - 32) * 2
    expected = _lesson(i, "a")[-1]
    test = expected if (i + k // 16) % 2 == 0 else ("!", expected)
    if not protected and (i + k // 16) % 2 and i < 8:
        test = ("b" if i == 0 else "a")
    if protected and k % 2:
        test = ("&&", "wet()", expected)
    body, target, initial, moves, _ = _lesson(i, test)
    name = f"gouache_{k+1:02}"
    buf = bytearray()
    events = []
    def emit(line):
        buf.extend(line.encode("utf-8"))
    emit("package gouache\n\n// 水粉画练习\n")
    for marker in moves:
        emit(f"func {marker}() {{}}\n")
    if protected and k % 2:
        emit("\nvar wet func() bool\n")
    emit("\nfunc paint(a bool, b bool) {\n")
    if protected and not k % 2:
        emit("\ta = !a\n" if k % 4 else "\tb = a\n")
    start = end = None
    def render(nodes, pad):
        nonlocal start, end
        for node in nodes:
            emit(pad)
            pos = len(buf)
            if isinstance(node, str):
                emit(node + "()")
                events.append(dict(start=pos, end=len(buf), next=moves[node][:]))
            else:
                expr, yes, no = node
                emit("if " + _syntax(expr) + " {\n")
                render(yes, pad + "\t")
                emit(pad + "}")
                if no:
                    emit(" else {\n")
                    render(no, pad + "\t")
                    emit(pad + "}")
                if node is target:
                    start, end = pos, len(buf)
            emit("\n")
    render(body, "\t")
    emit("}\n")
    rows = None if protected else [
        _observe(body, target, moves, initial, a, b)
        for a, b in product((False, True), repeat=2)
    ]
    return dict(id=name, language="go", group="protection" if protected else "regular",
                file=name + ".go", source=buf.decode(), start=start, end=end,
                contract=dict(initial=initial, allowed=[1], phase="before", events=events),
                rows=rows)


def frozen():
    return [_case(k) for k in range(40)]


def _bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def registration():
    cases = frozen()
    labels = [dict(id=c["id"], rows=c.pop("rows")) for c in cases]
    return dict(input_sha256=hashlib.sha256(_bytes(cases)).hexdigest(),
                labels_sha256=hashlib.sha256(_bytes(labels)).hexdigest())


if __name__ == "__main__":
    path = Path(__file__).parent / "results/gouache_go_cases/registration.json"
    with path.open("xb") as f:
        f.write(_bytes(registration()))
