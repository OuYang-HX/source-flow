"""Independent expression pairs for a three-layer drawing predicate."""

import hashlib
import json
from itertools import product


def _and(x, y):
    return ("and", x, y)


def _or(x, y):
    return ("or", x, y)


def _not(x):
    return ("not", x)


def _probe(x):
    return ("probe", x)


def _reverse(tree):
    if tree[0] == "not":
        return _not(_reverse(tree[1]))
    op, x, y = tree
    return (op, y, x)


def _pairs():
    a, b, c = "abc"
    A, O, N, P = _and, _or, _not, _probe
    # Each row specifies two distinct edits to the same underlying design.
    # Truth tables, including nulls, determine the actual verdicts.
    calibration = [
        ("join", A(a, O(b, c)), A(O(c, b), a), A(b, O(c, a))),
        ("union", O(b, A(c, a)), O(A(a, c), b), O(c, A(a, b))),
        ("chain", A(A(c, N(a)), b), A(c, A(N(a), b)), A(c, A(a, N(b)))),
        ("stack", O(N(b), O(a, c)), O(O(N(b), a), c), O(O(b, N(a)), c)),
        ("flip", O(A(a, b), N(c)), O(A(a, b), N(N(N(c)))), O(A(a, b), c)),
        ("repeat", A(O(c, a), b), A(O(c, a), A(b, b)), A(O(c, a), A(b, c))),
    ]
    heldout = [
        ("spread", O(A(c, a), A(c, b)), A(c, O(a, b)), A(a, O(c, b))),
        ("factor", A(O(b, c), O(a, c)), O(A(b, a), c), O(A(b, c), a)),
        ("outside", N(A(O(a, b), c)), O(A(N(a), N(b)), N(c)), O(A(N(a), N(c)), N(b))),
        ("inside", N(O(c, A(b, a))), A(N(c), O(N(b), N(a))), A(N(b), O(N(c), N(a)))),
        ("mask", O(b, A(b, O(c, a))), A(b, O(b, A(a, c))), A(c, O(c, A(a, b)))),
        ("clip", A(a, O(a, A(b, c))), O(a, A(a, O(c, b))), O(a, A(b, O(c, b)))),
    ]
    for split, designs in (("calibration", calibration), ("heldout", heldout)):
        for index, (family, left, same, changed) in enumerate(designs):
            # Vary the starting order so paired examples have distinct sources.
            yield split, family, 1 + index % 2, left, same
            yield split, family, 2 - index % 2, _reverse(left), changed
    yield "calibration", "read", 1, A(P(a), O(b, c)), A(O(c, b), P(a))
    yield "calibration", "insert", 1, O(c, A(b, a)), O(c, A(P(b), a))
    yield "calibration", "remove", 1, A(b, A(P(c), a)), A(b, A(c, a))
    yield "heldout", "duplicate", 1, A(P(b), O(a, c)), O(A(P(b), a), A(P(b), c))
    yield "heldout", "negate", 1, N(O(a, A(c, P(b)))), A(N(a), O(N(c), N(P(b))))
    yield "heldout", "hide", 1, O(c, A(c, O(P(a), b))), A(c, O(c, A(a, b)))


def _leaves(tree):
    if isinstance(tree, str):
        yield tree
    else:
        for child in tree[1:]:
            yield from _leaves(child)


def _has_call(tree):
    return not isinstance(tree, str) and (
        tree[0] == "probe" or any(_has_call(child) for child in tree[1:])
    )


def _value(tree, bindings):
    if isinstance(tree, str):
        return bindings[tree]
    op, *children = tree
    values = [_value(child, bindings) for child in children]
    if op == "not":
        return None if values[0] is None else not values[0]
    if op == "and":
        return False if False in values else None if None in values else True
    if op == "or":
        return True if True in values else None if None in values else False
    raise ValueError(op)


def _render(tree, language):
    if isinstance(tree, str):
        return tree
    op, *children = tree
    parts = [_render(child, language) for child in children]
    if op == "probe":
        return f"probe({parts[0]})"
    if language == "sql":
        token = op.upper()
    elif language == "python":
        token = op
    else:
        token = {"not": "!", "and": "&&", "or": "||"}[op]
    if op == "not":
        gap = "" if token == "!" else " "
        return f"({token}{gap}{parts[0]})"
    return f"({parts[0]} {token} {parts[1]})"


_TYPED = "function paint(a: boolean, b: boolean, c: boolean): boolean {\n  return "
_NATIVE = "bool paint(bool a, bool b, bool c) {\n  return "
_END = ";\n}\n"
_FRAMES = {
    "java": ("Paint.java", "class Paint {\n  static boolean paint(boolean a, boolean b, boolean c) {\n    return ", ";\n  }\n}\n"),
    "javascript": ("paint.js", "function paint(a, b, c) {\n  return ", _END),
    "typescript": ("paint.ts", _TYPED, _END),
    "tsx": ("paint.tsx", _TYPED, _END),
    "arkts": ("paint.ets", _TYPED, _END),
    "python": ("paint.py", "def paint(a: bool, b: bool, c: bool) -> bool:\n    return ", "\n"),
    "go": ("paint.go", "package paint\n\nfunc paint(a, b, c bool) bool {\n  return ", "\n}\n"),
    "rust": ("paint.rs", "fn paint(a: bool, b: bool, c: bool) -> bool {\n  return ", _END),
    "c": ("paint.c", "_Bool paint(_Bool a, _Bool b, _Bool c) {\n  return ", _END),
    "cpp": ("paint.cpp", _NATIVE, _END),
    "sql": ("paint.sql", "SELECT shade FROM dots WHERE ", ";\n"),
}


def _side(language, tree, inputs):
    _, prefix, suffix = _FRAMES[language]
    expr = _render(tree, language)
    start = len(prefix.encode())
    return {
        "source": prefix + expr + suffix,
        "start": start,
        "end": start + len(expr.encode()),
        "rows": None if inputs is None else [_value(tree, env) for env in inputs],
    }


def cases():
    result = []
    for language, (filename, _, _) in _FRAMES.items():
        for split, family, variant, left, right in _pairs():
            sql = language == "sql"
            names = list(dict.fromkeys(_leaves(left))) if sql else list("abc")
            domain = [False, True, None] if sql else [False, True]
            protected = _has_call(left) or _has_call(right)
            inputs = None if protected else [
                dict(zip(names, row)) for row in product(domain, repeat=3)
            ]
            before = _side(language, left, inputs)
            after = _side(language, right, inputs)
            verdict = "unknown" if protected else (
                "equal" if before["rows"] == after["rows"] else "different"
            )
            result.append({
                "id": f"{language}-{split}-{family}-{variant}",
                "language": language,
                "file": filename,
                "split": split,
                "family": family,
                "group": "protection" if protected else "regular",
                "expected": verdict,
                "before": before,
                "after": after,
            })
    return sorted(result, key=lambda case: case["id"])


def _digest(records):
    payload = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def registration():
    records = cases()
    inputs = [
        dict(id=r["id"], language=r["language"], file=r["file"],
             before=r["before"]["source"], after=r["after"]["source"])
        for r in records
    ]
    labels = [
        dict(id=r["id"], expected=r["expected"],
             before=r["before"]["rows"], after=r["after"]["rows"])
        for r in records
    ]
    return {"count": len(records), "inputs_sha256": _digest(inputs), "labels_sha256": _digest(labels)}
