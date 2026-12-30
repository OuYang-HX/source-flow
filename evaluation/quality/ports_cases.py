"""Paired drawing exercises. Answers use input truth tables, never source execution."""

from hashlib import sha256
import json


_BOUNDARY = {
    "platform": "仅考察平台兼容性。要求甲乙两个平台都能画图。下列每个第三方组件均仅在甲平台支持该画图功能。",
    "support": "仅考察维护状态。下列每个第三方画图组件的原作者和可信代管方均已终止维护。",
}
_PORTS = ("dot", "arc", "line", "ring")
# Each row gives the forwarded expressions, then the independent four-bit
# acceptance mask in local (a,b) order. The low bit denotes (False,False).
_GATES = (
    ("x or y", (
        ("a and b", "not a or not b", 15),
        ("a and b", "not a and b", 12),
        ("a and not a", "not (b or not b)", 0),
    )),
    ("not x or y", (
        ("a or b", "a and b", 9),
        ("a or not a", "b and not b", 0),
        ("a and b", "a or b", 15),
    )),
    ("(x and not y) or (not x and y)", (
        ("a or b", "b or a", 0),
        ("a and not b", "not a or b", 15),
        ("a", "b", 6),
    )),
)
# Forwarding paths transform the four inputs. Tables of local (a,b) and
# (c,d) are indexed by entry row, each digit encoding a pair, low bit first.
_PATHS = (
    ("platform", "calibration", "0123012301230123", "0000111122223333"),
    ("platform", "heldout", "1010232310102323", "0011001122332233"),
    ("support", "calibration", "0022113300221133", "1010101032323232"),
    ("support", "heldout", "1111000033332222", "0213021302130213"),
)


def _branch(test, yes, no=()):
    return (test, yes, no)


def _entry(path):
    if path == 0:
        return [("draw", "abcd", ["mix(a, b, c, d)"])]
    if path == 1:
        return [
            ("draw", "abcd", [_branch("a", ["passOn(false, c, b, d)", "return"]),
                              "passOn(true, c, b, d)"]),
            ("passOn", "abcd", ["mix(a, b, c, d)"]),
        ]
    if path == 2:
        return [
            ("draw", "abcd", ["shift(d, b, a, c)"]),
            ("shift", "abcd", [_branch("c", ["mix(d, b, false, a)"],
                                        ["mix(d, b, true, a)"])]),
        ]
    return [
        ("draw", "abcd", ["stage(b, d, c, a)"]),
        ("stage", "abcd", [_branch("not c", ["mix(true, b, a, d)", "return"]),
                            "relay(a, d, b)"]),
        ("relay", "abc", ["mix(false, c, a, b)"]),
    ]


# Output bit sets for (c,d) = 00,10,01,11. Two calls to a port on one
# path still produce just one bit.
_OUTPUTS = (
    (1, 2, 1, 3),
    (4, 1, 2, 1),
    (1, 2, 4, 8),
    (3, 6, 5, 6),
)


def _fan(style):
    if style == 0:
        return [_branch("c", ["arc(d)"]),
                _branch("not c or d", ["dot(c)"])]
    if style == 1:
        return [_branch("c", ["dot(d)", "return"]),
                _branch("d", ["arc(c)"], ["line(d)"])]
    if style == 2:
        return [_branch("d", [_branch("c", ["ring(c)"], ["line(c)"])],
                        [_branch("c", ["arc(d)"], ["dot(d)"])])]
    return [_branch("not c", ["dot(c)", "dot(d)"]),
            _branch("c or not d", ["arc(c)"]),
            _branch("c or d", ["line(d)"])]


def _regular(path, gate, variant):
    test, options = _GATES[gate]
    x, y, accepted = options[variant]
    style = (path + gate + 2 * variant) % 4
    methods = _entry(path)
    methods.append(("mix", "abcd", [f"choose({x}, {y}, c, d)"]))
    body = _fan(style)
    if gate == 0:
        body = [_branch(test, body)]
    elif gate == 1:
        body = [_branch(f"not ({test})", ["return"]), *body]
    else:
        body = [_branch(test, ["paint(d, c)"], ["return"])]
        methods.append(("paint", "dc", _fan(style)))
    methods.append(("choose", "xycd", body))
    _, _, ab, cd = _PATHS[path]
    outputs = _OUTPUTS[style]
    rows = [[] for _ in range(max(outputs).bit_length())]
    for i, (pair, selector) in enumerate(zip(ab, cd)):
        if accepted & (1 << int(pair)):
            for j, target in enumerate(rows):
                if outputs[int(selector)] & (1 << j):
                    target.append(i)
    return methods, rows


def _protection(path, variant):
    methods = _entry(path)
    hazard = (
        [_branch("a", ["mix(a, b, c, d)"])],
        ["dot(a)", _branch("b", ["missing(c)"])],
        [_branch("c", ["again(d)"]), "dot(a)"],
        [_branch("not a", ["return"]), "missing(b, c)"],
        [_branch("a and b", ["missing(a)"], ["dot(c)"])],
        ["arc(d)", _branch("d", ["mix(a, b, c, d)", "return"])],
        [_branch("b or c", ["again(a)"], ["return"])],
        [_branch("d", ["dot(c)", "return"]), "missing(a, b, c)"],
    )[2 * path + variant]
    methods.append(("mix", "abcd", [*hazard, "arc(b)", "dot(d)"]))
    if path in (1, 3) and variant == 0:
        methods.append(("again", "a", ["again(a)"]))
    return methods, None


def _expr(s, java):
    if java:
        return s.replace(" and ", " && ").replace(" or ", " || ").replace("not ", "!")
    return s.replace("true", "True").replace("false", "False")


def _lines(body, java, level):
    pad = "    " * level
    for stmt in body:
        if isinstance(stmt, str):
            yield pad + _expr(stmt, java) + (";" if java else "")
            continue
        condition, yes, no = stmt
        condition = _expr(condition, java)
        yield pad + (f"if ({condition}) {{" if java else f"if {condition}:")
        yield from _lines(yes, java, level + 1)
        if no:
            yield pad + ("} else {" if java else "else:")
            yield from _lines(no, java, level + 1)
        if java:
            yield pad + "}"


def _render(model, java, methods, ports):
    prefix = "// " if java else "# "
    source = prefix + _BOUNDARY[model] + "\n"
    source += prefix + "入口为 draw。第三方组件仅有 " + "、".join(ports) + "。\n"
    source += prefix + "哪些输入行能从入口调用任一组件？分别列出每个组件可达的输入行。\n"
    if java:
        source += "class Sketch {\n"
    spans = {}
    for name, params, body in methods + [(p, "v", ["return"]) for p in ports]:
        source += "\n    " if java else "\n"
        start = len(source.encode())
        args = ", ".join(("boolean " if java else "") + p for p in params)
        source += (f"static void {name}({args}) {{" if java else f"def {name}({args}):") + "\n"
        source += "\n".join(_lines(body, java, 2 if java else 1))
        if java:
            source += "\n    }"
        spans[name] = [start, len(source.encode())]
        source += "\n"
    if java:
        source += "}\n"
    return source, spans["draw"], [spans[p] for p in ports]


def cases():
    result = []
    for path, (model, split, _, _) in enumerate(_PATHS):
        for n in range(11):
            family = f"{model}-{split}-{n:02d}"
            if n < 9:
                methods, rows = _regular(path, *divmod(n, 3))
                count = len(set().union(*rows))
                expected = "all" if count == 16 else "some" if count else "none"
            else:
                methods, rows = _protection(path, n - 9)
                expected = "unknown"
            ports = _PORTS[:len(rows) if rows is not None else 2]
            for language in ("java", "python"):
                java = language == "java"
                source, entry, components = _render(model, java, methods, ports)
                result.append(dict(
                    id=f"{family}-{language}", family=family, model=model,
                    language=language, file="Sketch.java" if java else "sketch.py",
                    source=source, entry=entry, components=components, inputs=4,
                    split=split, group="regular" if rows is not None else "protection",
                    expected=expected, rows=None if rows is None else [r[:] for r in rows],
                ))
    return sorted(result, key=lambda item: item["id"])


def _digest(items):
    data = json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256((data + "\n").encode()).hexdigest()


def registration():
    items = cases()
    inputs = [{k: v for k, v in item.items() if k not in ("expected", "rows")}
              for item in items]
    labels = [{k: item[k] for k in ("id", "expected", "rows")} for item in items]
    return dict(cases=_digest(items), inputs=_digest(inputs), labels=_digest(labels))
