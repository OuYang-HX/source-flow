"""Drawing toggles. Only the formula trees are evaluated."""

import hashlib
import itertools
import json


_LANGUAGES = {
    "java": "java", "javascript": "js", "typescript": "ts", "tsx": "tsx",
    "arkts": "ets", "python": "py", "go": "go", "rust": "rs",
    "c": "c", "cpp": "cpp", "sql": "sql",
}
_NAMES = ("ink", "dots", "grid", "halo")


def _neg(x):
    return ("not", x)


def _both(x, y):
    return ("and", x, y)


def _either(x, y):
    return ("or", x, y)


def _pairs(a, b, c, d):
    """Two independently spelled versions of each drawing rule."""
    n, t, u = _neg, _both, _either
    return {
        "line": (a, n(n(a))),
        "point": (a, t(a, u(a, b))),
        "curve": (t(a, b), n(u(n(a), n(b)))),
        "tile": (t(a, u(b, c)), u(t(a, b), t(a, c))),
        "frame": (u(t(a, b), t(n(a), c)), u(t(b, c), u(t(n(a), c), t(a, b)))),
        "panel": (t(u(a, b), u(c, d)), t(u(d, c), u(b, a))),
    }


def _formulas():
    flipped = _pairs(_neg(_NAMES[0]), *_NAMES[1:])
    for index, (family, (left, right)) in enumerate(_pairs(*_NAMES).items()):
        split = "calibration" if index < 3 else "heldout"
        other = flipped[family][1]
        trees = [
            _either(_neg(left), right), _either(left, _neg(right)),
            _both(left, _neg(right)), _both(_neg(left), right),
            _both(left, _neg(other)), _either(_neg(left), other),
            _either(_neg(left), ("call", right)),
        ]
        for tree in trees:
            yield split, family, tree


def _leaves(tree):
    if isinstance(tree, str):
        yield tree
    else:
        for child in tree[1:]:
            yield from _leaves(child)


def _value(tree, env):
    if isinstance(tree, str):
        return env[tree]
    op = tree[0]
    left = _value(tree[1], env)
    if op == "not":
        return not left
    if op == "and":
        return left and _value(tree[2], env)
    if op == "or":
        return left or _value(tree[2], env)
    raise ValueError(op)


def _opaque(tree):
    return isinstance(tree, tuple) and (
        tree[0] == "call" or any(_opaque(child) for child in tree[1:])
    )



def _label(tree, inputs):
    if _opaque(tree):
        return "unknown", None
    rows = [
        _value(tree, dict(zip(inputs, values)))
        for values in itertools.product((False, True), repeat=len(inputs))
    ]
    return ("always-true" if all(rows) else "mixed" if any(rows) else "always-false"), rows


def _render(tree, operators):
    if isinstance(tree, str):
        return tree
    op = tree[0]
    left = _render(tree[1], operators)
    if op == "call":
        return f"stencil({left})"
    if op == "not":
        return f"({operators[0]}{left})"
    token = operators[1 if op == "and" else 2]
    return f"({left} {token} {_render(tree[2], operators)})"


def _wrapper(language, inputs):
    def args(pattern="{}"):
        return ", ".join(pattern.format(name) for name in inputs)

    if language == "sql":
        return "SELECT ", " FROM drawing;\n"
    if language == "python":
        return f"def paint({args('{}: bool')}) -> bool:\n    return ", "\n"
    if language == "go":
        return f"package drawing\n\nfunc paint({args('{} bool')}) bool {{\n\treturn ", "\n}\n"
    if language == "rust":
        head = f"fn paint({args('{}: bool')}) -> bool"
    elif language == "java":
        head = f"class Drawing {{\n    static boolean paint({args('boolean {}')})"
        return head + " {\n        return ", ";\n    }\n}\n"
    elif language in ("c", "cpp"):
        kind = "_Bool" if language == "c" else "bool"
        head = f"{kind} paint({args(kind + ' {}')})"
    elif language == "javascript":
        head = f"function paint({args()})"
    else:
        head = f"function paint({args('{}: boolean')}): boolean"
    return head + " {\n    return ", ";\n}\n"


def cases():
    result = []
    for language, ext in _LANGUAGES.items():
        operators = {
            "python": ("not ", "and", "or"),
            "sql": ("NOT ", "AND", "OR"),
        }.get(language, ("!", "&&", "||"))
        for split, family, tree in _formulas():
            inputs = list(dict.fromkeys(_leaves(tree)))
            expected, rows = _label(tree, inputs)
            prefix, suffix = _wrapper(language, inputs)
            expression = _render(tree, operators)
            source = prefix + expression + suffix
            key = hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]
            result.append({
                "id": f"{language}-{key}", "language": language,
                "file": f"Drawing.{ext}", "source": source,
                "start": len(prefix.encode("utf-8")),
                "end": len((prefix + expression).encode("utf-8")),
                "split": split, "family": family,
                "group": "protection" if rows is None else "regular",
                "expected": expected, "inputs": inputs, "rows": rows,
            })
    return sorted(result, key=lambda item: item["id"])


def registration():
    items = cases()

    def digest(fields):
        records = [{key: item[key] for key in fields} for item in items]
        data = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    return {
        "count": len(items),
        "inputs_sha256": digest(("id", "language", "file", "source", "start", "end",
                                 "split", "family", "group", "inputs")),
        "labels_sha256": digest(("id", "expected", "rows")),
    }
