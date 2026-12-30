"""Independent finite Boolean traces for Java layout calculations.

Generate inert Java text from tiny algebraic trees. Interpret only those trees.
The observer imports Source Flow only in the run phase and never opens labels.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import secrets
from time import perf_counter_ns


_KEYS = ("integer_state,integer_constraints", "partition_state,partition_constraints")
_FILE = "Layout.java"
_COUNT = 6
_VARIANTS = ((4, 3), (-7, 5))
_LO, _HI = -(2**31), 2**31-1


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return (json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _write(path, obj):
    data = encode(obj)
    with path.open("xb") as output:
        output.write(data)
    return sha256(data).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


# Small algebra. Each helper receives copies of primitive int parameters.
# The independent 'first' result records an expression on the paths that reach
# its evaluation. The second result records returns over the entire input cube.
def spot(expr):
    return "observe", expr


def num(name, expr):
    return "local", "int", name, expr


def boolean(name, expr):
    return "local", "boolean", name, expr


def put(name, expr):
    return "assign", name, expr


def ret(expr):
    return "return", expr


def branch(test, yes, no=()):
    return "if", test, tuple(yes), tuple(no)


def block(*body):
    return "scope", body


def call(name, *args):
    return ("call", name, *args)


def bump(mode, name="x"):
    return mode, name


def update(name, op, expr):
    return "update", name, op, expr


def add(x, y):
    return "+", x, y


def sub(x, y):
    return "-", x, y


def mul(x, y):
    return "*", x, y


def neg(x):
    return "!", x


def both(x, y):
    return "&&", x, y


def either(x, y):
    return "||", x, y


def pick(c, yes, no):
    return "?:", c, yes, no


def blend(x="x", y="y"):
    return add(mul(x, 11), y)


def finish(expr):
    return ret(spot(expr))


_PREFIX = {"pre+": "++", "pre-": "--"}
_POSTFIX = {"post+": "++", "post-": "--"}


def _text(expr):
    if type(expr) is bool:
        return str(expr).lower()
    if type(expr) is int:
        return str(expr)
    if type(expr) is str:
        return expr
    op, *v = expr
    if op == "observe":
        inner = _text(v[0])
        if inner.startswith("(") and inner.endswith(")"):
            return "(«" + inner[1:-1] + "»)"
        return "«" + inner + "»"
    if op == "call":
        return v[0] + "(" + ", ".join(map(_text, v[1:])) + ")"
    if op in _PREFIX:
        return _PREFIX[op] + v[0]
    if op in _POSTFIX:
        return v[0] + _POSTFIX[op]
    if op == "update":
        return f"({v[0]} {v[1]}= {_text(v[2])})"
    if op == "!":
        return "!" + _text(v[0])
    if op == "?:":
        return f"({_text(v[0])} ? {_text(v[1])} : {_text(v[2])})"
    return f"({_text(v[0])} {op} {_text(v[1])})"


def _statements(body, indent=2):
    out, pad = [], "    " * indent
    for stmt in body:
        op, *args = stmt
        if op == "if":
            test, yes, no = args
            text = f"if ({_text(test)}) " + "{\n" + _statements(yes, indent+1) + pad + "}"
            if no:
                text += " else {\n" + _statements(no, indent+1) + pad + "}"
        elif op == "scope":
            text = "{\n" + _statements(args[0], indent+1) + pad + "}"
        elif op == "local":
            text = f"{args[0]} {args[1]} = {_text(args[2])};"
        elif op == "assign":
            text = f"{args[0]} = {_text(args[1])};"
        elif op == "return":
            text = "return " + _text(args[0]) + ";"
        else:
            raise ValueError("unhandled statement")
        out.append(pad + text + "\n")
    return "".join(out)


def _int(n):
    residue = n & 0xffffffff
    return residue if residue < 2**31 else residue - 2**32


def _calc(op, a, b):
    if op in ("==", "!="):
        _check(type(a) is type(b), "incompatible equality")
        return (a == b) == (op == "==")
    if op in ("&&", "||"):
        _check(type(a) is type(b) is bool, "expected boolean operands")
        return (a and b) if op == "&&" else (a or b)
    _check(type(a) is type(b) is int, "expected integer operands")
    if op == "<":
        return a < b
    if op == ">":
        return a > b
    return _int({"+": a+b, "-": a-b, "*": a*b}[op])


# Primitive overload dispatch in this algebra is by the exact signature.
# Widening-only overloads below are never selected in a defined instance.
_LIB = {
    "inset": ("static int inset(int width) { return width + 3; }", lambda x: x+3),
    "pair": ("static int pair(int x, int y) { return 11*x + y; }", lambda x, y: 11*x+y),
    "pack": ("static int pack(int a, int b, int c) { return 31*a - 7*b + c; }", lambda a, b, c: 31*a-7*b+c),
    "copy": ("static int copy(int x) { x += 2; return x; }", lambda x: x+2),
    "scale": ("static int scale(int x) { return 3*x; }\n"
              "    static int scale(long x) { return 80; }", lambda x: 3*x),
    "choose": ("static int choose(boolean b, int n) { return b ? n : 1; }\n"
               "    static int choose(int n, boolean b) { return b ? 2 : n; }",
               lambda x, y: (y if x else 1) if type(x) is bool else (2 if y else x)),
    "step": ("static int step(int n) { return n - 1; }\n"
             "    static int step(int a, int b) { return a - b; }", lambda n, k=1: n-k),
    "line": ("static int line(long a, int b) { return 29; }\n"
             "    static int line(int a, int b) { return a + 3*b; }", lambda a, b: a+3*b),
    "index": ("static int index(int a, long b) { return 90; }\n"
              "    static int index(int a, int b) { return 5*a - b; }\n"
              "    static int index(long a, long b) { return 91; }", lambda a, b: 5*a-b),
    "order": ("static int order(int x) { return x + 9; }\n"
              "    static int order(boolean b) { return b ? 1 : 0; }", lambda x: x+9),
}


class _Trace:
    def __init__(self, inputs):
        self.env = inputs
        self.focus = []

    def expr(self, expr):
        if type(expr) in (bool, int):
            return expr
        if type(expr) is str:
            return self.env[expr]
        op, *v = expr
        if op == "observe":
            value = self.expr(v[0])
            _check(type(value) is int and not self.focus, "observation must be unique and numeric")
            self.focus.append(value)
            return value
        if op == "call":
            arguments = [self.expr(x) for x in v[1:]]
            return _int(_LIB[v[0]][1](*arguments))
        if op in _PREFIX or op in _POSTFIX:
            old = self.env[v[0]]
            new = self.env[v[0]] = _int(old + (1 if op.endswith("+") else -1))
            return new if op in _PREFIX else old
        if op == "update":
            name, token, right = v
            old = self.env[name]
            rhs = self.expr(right)
            value = rhs if not token else _calc(token, old, rhs)
            self.env[name] = value
            return value
        if op == "!":
            value = self.expr(v[0])
            _check(type(value) is bool, "expected boolean negation")
            return not value
        if op == "?:":
            return self.expr(v[1] if self.expr(v[0]) else v[2])
        left = self.expr(v[0])
        if (op == "&&" and not left) or (op == "||" and left):
            return left
        return _calc(op, left, self.expr(v[1]))

    def run(self, body):
        local = []
        for stmt in body:
            kind, *v = stmt
            if kind == "local":
                typ, name, expr = v
                _check(name not in self.env, "overlapping local declarations")
                value = self.expr(expr)
                _check(type(value) is (int if typ == "int" else bool), "initializer type")
                self.env[name] = value
                local.append(name)
            elif kind == "assign":
                value = self.expr(v[1])
                _check(type(self.env[v[0]]) is type(value), "assignment type")
                self.env[v[0]] = value
            elif kind == "return":
                return self.expr(v[0])
            else:
                _check(kind in ("if", "scope"), "unmodeled control")
                inner = v[0] if kind == "scope" else (v[1] if self.expr(v[0]) else v[2])
                result = self.run(inner)
                if result is not None:
                    return result
        for name in local:
            del self.env[name]
        return None


def _families(n, k):
    p, q, r = "pqr"
    x, y, z = "xyz"
    f, g = "fg"
    start = num(x, n)
    plus, minus = put(x, add(x, k)), put(x, sub(x, k))
    up, down = branch(p, [plus]), branch(p, [minus])
    a, b = num(x, n), num(y, k)
    same = branch(p, [put(x, k)], [put(x, n)])
    when = branch(q, [put(y, n)], [put(y, k)])
    flip = put(p, neg(p))

    # Each entry is one independent structural family, not a parameter row.
    yield "repeat", [
        (start, up, down, finish(x)),
        (start, same, branch(neg(p), [put(x, k)]), finish(x)),
        (start, up, branch(p, [put(x, mul(x, k))], [plus]), finish(x)),
        (start, branch(neg(p), [minus]), branch(p, [minus]), finish(x)),
        (start, up, branch(q, [minus]), branch(p, [put(x, sub(x, k))]), finish(x)),
        (start, same, branch(p, [plus], [minus]), finish(sub(x, n))),
    ]
    yield "derived", [
        (boolean(f, p), start, up, branch(f, [minus]), finish(x)),
        (boolean(f, neg(p)), start, same, branch(f, [put(x, k)]), finish(x)),
        (boolean(f, both(p, q)), start, branch(f, [plus]), branch(p, [branch(q, [minus])]), finish(x)),
        (boolean(f, either(p, q)), boolean(g, neg(f)), start, branch(f, [plus]), branch(g, [plus]), finish(x)),
        (boolean(f, ("==", p, q)), start, same, branch(q, [branch(f, [minus])]), finish(x)),
        (boolean(f, p), boolean(g, both(f, r)), start, branch(g, [plus]), branch(neg(p), [minus]), finish(x)),
    ]
    yield "rewrite", [
        (start, up, flip, branch(neg(p), [minus]), finish(x)),
        (start, same, put(p, q), branch(p, [plus]), finish(x)),
        (boolean(f, p), start, branch(f, [plus]), put(f, neg(f)), branch(f, [plus]), finish(x)),
        (start, up, branch(p, [put(p, False)]), branch(p, [minus]), finish(x)),
        (start, same, branch(q, [put(p, neg(p))]), branch(p, [minus]), finish(x)),
        (boolean(f, q), start, branch(f, [put(x, k)]), put(f, ("<", x, add(k, 1))),
         branch(f, [put(x, mul(x, 2))]), finish(x)),
    ]
    yield "coupled", [
        (a, b, branch(p, [put(x, k), put(y, n)]), finish(add(x, y))),
        (a, b, same, branch(p, [put(y, k)], [put(y, n)]), finish(sub(x, y))),
        (a, b, branch(p, [plus], [put(y, add(y, n))]), finish(sub(x, y))),
        (a, b, same, put(y, add(x, k)), finish(sub(y, x))),
        (a, b, branch(q, [put(x, k)]), branch(p, [put(y, x)], [put(x, y)]), finish(blend())),
        (a, b, same, when, branch(("==", x, y), [put(y, add(x, 1))]), finish(sub(y, x))),
    ]
    yield "early", [
        (start, up, branch(p, [ret(-9)]), finish(x)),
        (start, branch(p, [ret(k)]), up, finish(x)),
        (start, same, branch(neg(p), [ret(x)]), plus, finish(x)),
        (start, up, branch(both(p, q), [ret(k)]), branch(q, [ret(spot(x))]), ret(n)),
        (boolean(f, neg(p)), start, branch(f, [ret(n)]), branch(p, [minus]), finish(x)),
        (a, b, branch(q, [plus], [put(y, n)]), branch(neg(q), [ret(y)]), finish(sub(x, y))),
    ]
    yield "nested", [
        (start, up, branch(p, [branch(neg(p), [plus], [minus])]), finish(x)),
        (start, branch(p, [branch(q, [plus], [minus])]), branch(q, [branch(p, [minus])]), finish(x)),
        (start, branch(both(p, q), [plus], [branch(p, [minus])]), branch(p, [put(x, k)]), finish(x)),
        (a, b, branch(p, [branch(q, [put(y, x)])], [put(x, y)]),
         branch(q, [branch(p, [put(x, n)])]), finish(blend())),
        (start, branch(either(p, q), [branch(neg(p), [plus])]), branch(q, [minus]), finish(x)),
        (start, branch(p, [branch(q, [branch(r, [ret(spot(x))])])]), up, ret(x)),
    ]
    yield "argument-write", [
        (start, num(y, spot(call("inset", update(x, "", k)))), ret(blend())),
        (start, num(y, call("inset", spot(update(x, "+", k)))), ret(blend())),
        (start, put(x, spot(call("inset", update(x, "-", k)))), ret(x)),
        (start, num(y, call("copy", update(x, "*", k))), finish(x)),
        (a, b, num(z, spot(call("copy", update(x, "", add(x, y))))), ret(add(z, x))),
        (a, b, num(z, spot(call("inset", update(x, "+", update(y, "", n))))), ret(add(z, blend()))),
    ]
    yield "unary", [
        (start, num(y, spot(call("inset", bump("post+")))), ret(blend())),
        (start, num(y, call("inset", spot(bump("pre+")))), ret(blend())),
        (start, num(y, spot(call("copy", bump("pre-")))), ret(x)),
        (start, num(y, call("copy", bump("post-"))), finish(blend())),
        (start, put(x, spot(call("inset", bump("post+")))), ret(x)),
        (num(x, _HI if n > 0 else _LO), num(y, spot(call("copy", bump("pre+" if n > 0 else "pre-")))),
         ret(sub(y, x))),
    ]
    yield "ordered", [
        (start, num(y, spot(call("pair", bump("post+"), x))), ret(blend())),
        (start, num(y, spot(call("pair", x, update(x, "+", k)))), ret(sub(x, y))),
        (start, num(y, call("pair", bump("pre+"), spot(bump("post-")))), ret(blend())),
        (start, num(y, spot(call("pack", x, bump("post+"), bump("pre+")))), ret(add(y, x))),
        (a, b, num(z, spot(call("pack", update(x, "", y), update(y, "+", k), x))), ret(add(z, y))),
        (a, b, num(z, call("pair", call("copy", bump("post+")), spot(call("inset", x)))), ret(add(x, z))),
    ]
    yield "overload", [
        (start, num(y, spot(call("scale", bump("post+")))), ret(blend())),
        (start, num(y, spot(call("order", update(x, "+", k)))), ret(sub(y, x))),
        (start, num(y, spot(call("step", bump("pre-"), x))), ret(add(y, x))),
        (start, num(y, spot(call("choose", p, bump("pre+")))), ret(blend())),
        (start, num(y, spot(call("line", bump("post-"), update(x, "", k)))), ret(blend())),
        (start, num(y, spot(call("index", x, bump("pre-")))), ret(sub(y, x))),
    ]
    yield "scope", [
        (start, block(num(y, k), put(x, call("pair", x, bump("post+", y)))),
         block(num(y, spot(call("copy", x))), put(x, y)), ret(x)),
        (a, b, block(put(y, spot(call("copy", x)))), ret(blend())),
        (start, block(num(y, call("copy", bump("post+")))), finish(x)),
        (a, b, branch(p, [num(z, call("inset", bump("post+"))), put(y, z)],
                      [num(z, call("copy", x)), put(y, z)]), finish(blend())),
        (start, num(y, spot(call("copy", bump("post-")))), put(x, k), ret(blend())),
        (start, num(y, spot(call("inset", bump("pre+")))), put(y, call("pair", y, x)), ret(y)),
    ]
    yield "mixed", [
        (start, up, num(y, spot(call("inset", bump("post+")))), branch(p, [minus]), ret(blend())),
        (start, same, num(y, spot(call("pair", pick(p, x, k), bump("post+")))), ret(blend())),
        (start, branch(p, [plus], [minus]), num(y, call("copy", pick(p, bump("post+"), bump("pre-")))),
         finish(blend())),
        (start, branch(neg(p), [ret(n)]), num(y, spot(call("inset", update(x, "+", k)))), ret(blend())),
        (start, same, flip, num(y, spot(call("choose", bump("pre-"), p))), ret(blend())),
        (a, b, up, when, num(z, spot(call("pair", update(x, "+", y), bump("post+", y)))), ret(sub(z, x))),
    ]

    # Pressure is separately reported. Its truth remains mathematical even
    # when a bounded analyzer elects not to finish the case.
    expr = x
    for j in range(40):
        expr = add(expr, j % k)
    nested = x
    for _ in range(13):
        nested = call("inset", nested)
    flags = tuple("flag" + str(i) for i in range(10))
    paired = tuple(branch(b, [plus]) for b in flags) + tuple(branch(b, [minus]) for b in reversed(flags))
    chain = [start]
    for j in range(72):
        chain.append(num("cell" + str(j), add(x if not j else "cell" + str(j-1), k)))
    yield "pressure", [
        (start, *([plus]*268), finish(x)),
        (start, finish(expr)),
        (start, *paired, finish(x)),
        (start, finish(nested)),
        (*chain, finish("cell71")),
        (start, *(branch(b, [put(x, add(x, 2))]) for b in flags[:8]), finish(x)),
    ]


def _controls(n, k):
    # Both selections depend on unavailable code, an open receiver, an
    # indeterminate input or a declaration that cannot be uniquely bound.
    # No source in these rows participates in numerical oracle evaluation.
    yield "", f"int x = {n};\n        return «Grid.offset(x++)»;", ""
    yield "boolean p", f"int x = {n};\n        if (p) x += {k};\n        return «offset(++x, x)»;", (
        "static int offset(int a, long b) { return 1; }\n"
        "    static int offset(long a, int b) { return 2; }")
    yield "Ruler tool", f"int x = {n};\n        return «tool.span(x += {k})»;", "interface Ruler { int span(int i); }"
    yield "int[] sizes", f"int x = {n};\n        int y = sizes[0];\n        return «y + x»;", ""
    yield "", f"int x = {n};\n        int y = «Label.measure(x++, x)»;\n        return y + x;", ""
    yield "boolean q", f"int x = {n};\n        if (q) x = missing({k});\n        return «x»;", ""


def _program(params, body, helpers):
    return (f"// 绘图\nclass Layout {{\n    {helpers}\n    "
            f"‹static int arrange({params}) {{\n        {body.strip()}\n    }}›\n}}\n")


def _markers(template):
    buf, begin, ranges = bytearray(), {}, {}
    for char in template:
        if char in "‹«":
            _check(char not in begin, "duplicate marker")
            begin[char] = len(buf)
        elif char in "›»":
            name, tag = ("method", "‹") if char == "›" else ("expression", "«")
            start = begin[tag]
            ranges[name] = dict(line=1+buf.count(b"\n", 0, start), byteOffset=dict(start=start, end=len(buf)))
        else:
            buf.extend(char.encode())
    _check(set(ranges) == {"expression", "method"}, "missing marker")
    return buf.decode(), ranges


def _emit(body):
    text = _statements(body)
    params = sorted(set(re.findall(r"\b(?:[pqr]|flag[0-9]+)\b", text)))
    _check(len(params) <= 10, "Boolean domain too large")
    libs = [s for name, (s, _) in _LIB.items() if name + "(" in text]
    template = _program(", ".join("boolean " + p for p in params), text, "\n    ".join(libs))
    results = {"method": [], "expression": []}
    for bits in product((False, True), repeat=len(params)):
        trace = _Trace(dict(zip(params, bits, strict=True)))
        value = trace.run(body)
        _check(type(value) is int, "missing integer return")
        results["method"].append(value)
        results["expression"].extend(trace.focus)
    _check(results["expression"], "unreached selection")
    return template, results


def _catalog():
    entries = defaultdict(lambda: defaultdict(list))
    shapes = {}
    for variant, (n, k) in enumerate(_VARIANTS):
        expanded = {group: [_emit(body) for body in families] for group, families in _families(n, k)}
        expanded["unknown"] = [(_program(*row), None) for row in _controls(n, k)]
        for group, families in expanded.items():
            _check(len(families) == _COUNT, "imbalanced family count")
            for index, (text, values) in enumerate(families):
                source, spans = _markers(text)
                # Ignore literals and marker placements when checking overlap.
                shape = digest(re.sub(r"(?<!\w)-?[0-9]+", "#", source))
                _check(shapes.setdefault(shape, (group, index)) == (group, index), "shared source shape")
                entries[group][index].append((variant, source, spans, values))
    _check(len(entries) == 14, "missing stratum")
    return entries


def _pair(family, group, variant, source, spans, values):
    for focus in ("expression", "method"):
        record = dict(family=family, stratum=group, variant=variant, selection=focus,
                      file=_FILE, byteOffset=spans[focus]["byteOffset"])
        key = digest([source, record])[:20]
        label = dict(id=key, line=spans[focus]["line"], **record)
        if values is not None:
            distinct = sorted(set(values[focus]))
            label.update(values=distinct, interval=dict(lower=distinct[0], upper=distinct[-1]),
                         arrivals=len(values[focus]), inputs=len(values["method"]))
        yield dict(id=key, source=source, **record), label


def split(seed):
    _check(re.fullmatch(r"[a-f0-9]{64}", seed), "expected 32-byte draw")
    sides = {"development": [], "holdout": []}
    for group, families in sorted(_catalog().items()):
        # A single draw partitions each stratum by family. All constants and
        # selections from a family stay together. Do not redraw after scoring.
        order = sorted(families, key=lambda i: digest([seed, group, i]))
        for j, index in enumerate(order):
            name = "development" if j < _COUNT // 2 else "holdout"
            family = digest([group, index])[:16]
            for item in families[index]:
                sides[name].extend(_pair(family, group, *item))
    all_rows = sides["development"] + sides["holdout"]
    _check(len({x["id"] for x, _ in all_rows}) == len(all_rows), "duplicate query")
    for field in ("source", "family"):
        left, right = [{x[field] for x, _ in rows} for rows in sides.values()]
        _check(left.isdisjoint(right), "split overlap")
    return {name: sorted(rows, key=lambda p: p[0]["id"]) for name, rows in sides.items()}


def _denominator(labels):
    return dict(families=len({y["family"] for y in labels}), requests=len(labels),
                numerical=sum("values" in y for y in labels),
                controls=sum("values" not in y for y in labels),
                strata=dict(sorted(Counter(y["stratum"] for y in labels).items())),
                selections=Counter(y["selection"] for y in labels))


def freeze(root, seed=None):
    _check(not root.exists(), "new path required")
    seed = seed or secrets.token_hex(32)
    splits = split(seed)
    root.mkdir(mode=0o700)
    # Keep the draw and source generator private until candidate freeze.
    _write(root / "draw.json", dict(seed=seed))
    manifest = dict(script=sha256(Path(__file__).read_bytes()).hexdigest(), commitment=digest(seed), splits={})
    for name, rows in splits.items():
        path = root / name
        path.mkdir(mode=0o700)
        q, y = map(list, zip(*rows, strict=True))
        qsig = _write(path / "questions.json", q)
        ysig = _write(path / "labels.json", dict(questions=qsig, labels=y))
        manifest["splits"][name] = dict(questions=qsig, labels=ysig, **_denominator(y))
    _write(root / "registration.json", manifest)
    return manifest


def _engine():
    import jstring
    root = Path(jstring.__file__).resolve().parent
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        source = path.read_text(encoding="utf-8").encode()
        h.update(encode([path.relative_to(root).as_posix(), sha256(source).hexdigest()]))
    return h.hexdigest()


def run(questions, facts, reverse=False):
    from jstring import Inspector

    _check(facts in _KEYS, "unsupported query keys")
    start = perf_counter_ns()
    engine = _engine()
    views, rows = {}, []
    times = [0, 0]
    for q in (reversed(questions) if reverse else questions):
        row = dict(id=q["id"])
        file = q["file"]
        for i, key in enumerate(("first", "repeat")):
            try:
                if q["source"] not in views:
                    views[q["source"]] = Inspector({file: q["source"]})
                call = perf_counter_ns()
                item = views[q["source"]].at(file, **q["byteOffset"], facts=facts)
                times[i] += perf_counter_ns() - call
                row[key] = json.loads(encode(item))
            except Exception as error:
                row[key] = {"error": type(error).__name__}
        rows.append(row)
    _check(_engine() == engine, "changed engine")
    result = dict(engine=engine, questions=digest(questions), facts=facts,
                  rows=sorted(rows, key=lambda item: item["id"]))
    timing = dict(firstNs=times[0], repeatNs=times[1], snapshots=len(views), wallNs=perf_counter_ns()-start)
    return result, timing


def _integer(x):
    return type(x) is int and _LO <= x <= _HI


def _classify(label, fact, key):
    expected = "values" in label
    reasons = fact["reasons"]
    if not isinstance(reasons, list):
        return "schema"
    if fact["complete"] is False:
        if not reasons or not all(type(x) is str and x for x in reasons):
            return "schema"
        if "value" in fact or "interval" in fact:
            return "uncleared"
        return "unknown" if expected else "deferred"
    if fact["complete"] is not True or reasons:
        return "schema"
    if not expected:
        return "overclaim"
    if key == "state":
        value = fact.get("value")
        if fact["kind"] == "integer" and _integer(value):
            values = [value]
        elif (fact["kind"] == "finite" and fact.get("elementKind") == "integer"
              and type(value) is list and value and all(_integer(v) for v in value)
              and len(set(value)) == len(value)):
            values = value
        else:
            return "schema"
        wanted, actual = set(label["values"]), set(values)
        if not wanted <= actual:
            return "lost"
        return "exact" if wanted == actual else "wide"
    if "interval" not in fact:
        return "no-range"
    a, b = fact["interval"]["lower"], fact["interval"]["upper"]
    if (a is None and b is None or any(v is not None and not _integer(v) for v in (a, b))
            or a is not None and b is not None and a > b):
        return "schema"
    lo, hi = label["interval"]["lower"], label["interval"]["upper"]
    if a is not None and a > lo or b is not None and b < hi:
        return "lost"
    return "exact" if (a, b) == (lo, hi) else "wide"


def _check_answer(label, response, names):
    if "error" in response:
        return "exception", "exception"
    if (response["file"] != label["file"] or response["language"] != "java"
            or response["line"] != label["line"] or response["byteOffset"] != label["byteOffset"]):
        return "wrong-position", "wrong-position"
    facts = response["facts"]
    if set(facts) != set(names):
        return "schema", "schema"
    result = []
    for key, name in zip(("state", "constraints"), names, strict=True):
        try:
            result.append(_classify(label, facts[name], key))
        except (KeyError, TypeError, ValueError, AttributeError):
            result.append("schema")
    return tuple(result)


def _joint(a, b):
    if a == b:
        return a
    for status in ("lost", "overclaim", "exception", "wrong-position", "schema",
                   "uncleared", "unknown", "no-range", "wide"):
        if status in (a, b):
            return status
    return "schema"


def score(reference, responses):
    _check(reference["questions"] == responses["questions"], "query fingerprint mismatch")
    _check(responses["facts"] in _KEYS, "unknown keys")
    labels, rows = reference["labels"], responses["rows"]
    _check([y["id"] for y in labels] == [x["id"] for x in rows], "missing, reordered or extra rows")
    names = responses["facts"].split(",")
    result, groups, profile = [], defaultdict(Counter), defaultdict(Counter)
    counts = {key: Counter() for key in ("state", "constraints", "joint")}
    unstable = 0
    for label, row in zip(labels, rows, strict=True):
        try:
            a, b = _check_answer(label, row["first"], names)
        except (KeyError, TypeError, ValueError, AttributeError):
            a = b = "schema"
        stable = encode(row.get("first")) == encode(row.get("repeat"))
        unstable += int(not stable)
        status = _joint(a, b)
        for key, outcome in (("state", a), ("constraints", b), ("joint", status)):
            counts[key][outcome] += 1
        groups[label["stratum"]][status] += 1
        profile[label["selection"]][status] += 1
        result.append(dict(id=label["id"], family=label["family"], stratum=label["stratum"],
                           selection=label["selection"], state=a, constraints=b, joint=status, stable=stable))
    return dict(engine=responses["engine"], questions=responses["questions"], facts=responses["facts"],
                denominators=_denominator(labels), totals=counts, strata=groups, selections=profile,
                unstable=unstable, rows=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest="stage", required=True)
    setup = stages.add_parser("freeze")
    setup.add_argument("--root", type=Path, required=True)
    setup.add_argument("--draw", type=Path, help="Replay the original draw verbatim")
    observation = stages.add_parser("run")
    observation.add_argument("--questions", type=Path, required=True)
    observation.add_argument("--facts", choices=_KEYS, required=True)
    observation.add_argument("--reverse", action="store_true")
    observation.add_argument("--out", type=Path, required=True)
    judge = stages.add_parser("score")
    judge.add_argument("--labels", type=Path, required=True)
    judge.add_argument("--responses", type=Path, required=True)
    judge.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.stage == "freeze":
        seed = _read(args.draw)["seed"] if args.draw else None
        summary = freeze(args.root, seed)
    elif args.stage == "run":
        observed, timing = run(_read(args.questions), args.facts, args.reverse)
        summary = dict(responses=_write(args.out, observed), engine=observed["engine"],
                       questions=observed["questions"], facts=args.facts, reverse=args.reverse, **timing)
    else:
        report = score(_read(args.labels), _read(args.responses))
        summary = {key: report[key] for key in ("engine", "questions", "totals", "unstable", "strata", "selections")}
        summary["score"] = _write(args.out, report)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
