"""Frozen, inert Python declaration-binding examples and UTF-8 site comparisons."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple


class Shape(NamedTuple):
    """Manual witnesses. Each entry in slots is (expression, parameter index)."""
    header: str
    actuals: str
    bindings: str
    slots: tuple
    issues: str = ""
    stage: str = "binding"


_PLAIN = (
    Shape("x, /, *, ink", "11, ink=22", "bound bound", (("11", 0), ("22", 1))),
    Shape("x, /, *, ink", "x=11", "missing missing", (("11", None),),
          "missingRequired positionalOnlyKeyword"),
    Shape("x, y=22, *tail, **notes", "*(11, 23, 34), **{'ink':45}", "bound bound collected collected",
          (("11", 0), ("23", 1), ("34", 2), ("45", 3))),
    Shape("x, *, ink=33", "11, x=22", "duplicate default", (("11", 0), ("22", 0)), "duplicateBinding"),
    Shape("x, *, ink", "ink=11, **{'ink':22}", "unbound unbound",
          (("11", None), ("22", None)), "duplicateKeyword", "expansion"),
    Shape("色, 列=1", "**{'色':11}", "bound default", (("11", 0),)),
)
_STATIC = (
    Shape("width, height=2", "31", "bound default", (("31", 0),)),
    Shape("width, /", "31, 42", "bound", (("31", 0), ("42", None)), "tooManyPositional"),
    Shape("*, width", "height=31", "missing", (("31", None),), "missingRequired unexpectedKeyword"),
)
_CLASS = (
    Shape("owner, /, width, *, height=4", "*(31,)", "bound bound default", (("@", 0), ("31", 1))),
    Shape("owner, width", "width=31, owner=42", "duplicate bound",
          (("@", 0), ("31", 1), ("42", 0)), "duplicateBinding"),
    Shape("owner, /, *tail, **notes", "owner=31", "bound empty collected", (("@", 0), ("31", 2))),
)


def _position(file, source, spelling, start=0):
    raw = source.encode()
    token = spelling.encode()
    pos = raw.index(token, start)
    return dict(file=file, line=1 + raw[:pos].count(b"\n"), byteOffset=dict(start=pos, end=pos + len(token)))


def _case(tag, caller, selection, modules, expected=None, history=None):
    site = _position("sheet.py", caller, selection)
    return dict(tag=tag, history=history, sources={"sheet.py": caller, **modules}, site=site,
                direction=expected["contract"] if expected else "protected", expected=expected)


def _known(tag, statement, access, shape, kind="function", *, module="brush", inner=False,
           preface="", imports="", more=None, history=None):
    method = kind != "function"
    mark = {"function": "", "class-method": "@classmethod", "static-method": "@staticmethod"}[kind]
    owner = "class Grid:\n    " + mark + "\n    " if method else ""
    target = imports + owner + f"def sketch({shape.header}): return 0\n"
    file = module + ".py"
    selected = f"{access}({shape.actuals})"
    caller = preface + statement + "\n" + ("def sample():\n    return " if inner else "") + selected + "\n"
    row = _case(tag, caller, selected, {file: target, **(more or {})}, history=history)
    evidence = {"call": row["site"], "import": _position("sheet.py", caller, statement),
                "declaration": _position(file, target, "sketch", len((imports + owner).encode()))}
    if method:
        evidence.update(owner=_position(file, target, "Grid"), decorator=_position(file, target, mark))
    # Header fields in this ledger only contain simple names with optional literal defaults.
    start = evidence["declaration"]["byteOffset"]["end"]
    params = []
    for field in shape.header.split(", "):
        key = field.lstrip("*").split("=")[0]
        if key and key != "/":
            site = _position(file, target, key, start)
            params.append(site)
            start = site["byteOffset"]["end"]
    states = shape.bindings.split()
    assert len(params) == len(states)
    arguments = []
    for value, slot in shape.slots:
        spelling = access.rsplit(".", 1)[0] if value == "@" else value
        arguments.append(dict(parameter=slot, **_position("sheet.py", caller, spelling,
                                                          row["site"]["byteOffset"]["start"])))
    issues = shape.issues.split()
    row["direction"] = "incompatible" if issues else "compatible"
    row["expected"] = dict(contract=row["direction"], targetKind=kind, stage=shape.stage, issues=issues,
                           implicit=int(kind == "class-method"), bindings=states,
                           parameters=params, arguments=arguments, evidence=evidence)
    return row


def _decisions():
    for label, statement, access in (
            ("direct", "from brush import sketch", "sketch"),
            ("alias", "from brush import sketch as fill", "fill"),
            ("qualified", "import brush", "brush.sketch"),
            ("module-alias", "import brush as pen", "pen.sketch")):
        for i, witness in enumerate(_PLAIN):
            yield _known(f"{label}-{i}", statement, access, witness, inner=i % 2 == 1)
    for label, statement, access in (
            ("class-alias", "from brush import Grid as Board", "Board.sketch"),
            ("module-class", "import brush as pen", "pen.Grid.sketch")):
        for kind, group in (("static-method", _STATIC), ("class-method", _CLASS)):
            for i, witness in enumerate(group):
                yield _known(f"{label}-{kind}-{i}", statement, access, witness, kind, inner=i != 1)
    # Unavailable imports here are outside the selected declaration edge.
    for i, other in enumerate(({"notes.py": "def outline("}, {"notes.py": "palette.sketch = 1\n"},
                               {"notes.py": "from ink import *\n"}, {"notes.py": "pass\n" * 8300})):
        yield _known(f"isolated-{i}", "from brush import sketch", "sketch", _PLAIN[i],
                     inner=True, preface="import labels\n", imports="from shades import Tint\n", more=other)


def _guards():
    imp, use = "from brush import sketch\n", "sketch(11)"
    caller = imp + use + "\n"
    target = "def sketch(x): return 0\n"
    base = {"brush.py": target}
    for label, files in (
            ("absent", {}), ("short-name", {"tools/brush.py": target}),
            ("ambiguous-root", {**base, "tools/brush.py": target}),
            ("package", {**base, "brush/__init__.py": ""}),
            ("stub", {**base, "brush.pyi": target}),
            ("path-duplicate", {**base, "./brush.py": target}),
            ("case-duplicate", {**base, "Brush.py": target}),
            ("invalid", {"brush.py": "def sketch("}),
            ("missing-member", {"brush.py": "def sweep(x): return 0\n"}),
            ("star-target", {"brush.py": target + "from labels import *\n"}),
            ("reexport", {"brush.py": "from shapes import sketch\n", "shapes.py": target}),
            ("cycle", {"brush.py": "import sheet\n" + target}),
            ("later-rebind", {"brush.py": target + "sketch = 1\n"}),
            ("duplicate", {"brush.py": target * 2}),
            ("dynamic", {"brush.py": "@arrange\n" + target}),
            ("conditional", {"brush.py": "if grid:\n    " + target}),
            ("signature", {"brush.py": target + "sketch.__defaults__ = (11,)\n"}),
            ("source-budget", {"brush.py": target + "pass\n" * 8300})):
        yield _case(label, caller, use, files)
    for label, script in (
            ("late-import", use + "\n" + imp),
            ("other-import", imp + "from gallery import sketch\n" + use),
            ("conditional-import", "if grid:\n    " + imp + use),
            ("shadow", imp + "def show(sketch): return " + use),
            ("late-shadow", imp + "def show():\n    " + use + "\n    sketch = 0"),
            ("relative", "from .brush import sketch\n" + use),
            ("wildcard", imp + "from shades import *\n" + use),
            ("caller-delete", imp + "del sketch\n" + use),
            ("local-declaration", imp + "def sketch(x): return x\n" + use),
            ("write-alias", imp + "sketch.__code__ = other\n" + use)):
        yield _case(label, script + "\n", use, base)
    for label, expr in (
            ("parameter-budget", "sketch(" + ", ".join(["11"] * 65) + ")"),
            ("unknown-iterable", "sketch(*columns)"),
            ("unknown-mapping", "sketch(**labels)")):
        yield _case(label, imp + expr + "\n", expr, base)
    cl = "class Grid:\n    @classmethod\n    def sketch(owner, x): return x\n"
    prefix, use = "import brush\n", "brush.Grid.sketch(11)"
    for label, declaration in (
            ("base", cl.replace("Grid:", "Grid(Paper):")),
            ("metaclass", cl.replace("Grid:", "Grid(metaclass=Desk):")),
            ("private", cl.replace("owner", "__owner")),
            ("decorator-shadow", "from ink import mark as classmethod\n" + cl),
            ("class-shadow", cl.replace("    @", "    classmethod = 2\n    @")),
            ("double-decoration", cl.replace("    @", "    @staticmethod\n    @")),
            ("owner-rewrite", cl + "Grid = 1\n"),
            ("method-rewrite", cl + "Grid.sketch = 1\n"),
            ("class-decoration", "@arrange\n" + cl)):
        yield _case(label, prefix + use + "\n", use, {"brush.py": declaration})
    yield _case("caller-rewrite", prefix + "brush.Grid.sketch = 1\n" + use, use, {"brush.py": cl})


def _history():
    def revise(tag, shape, more=None):
        return _known(tag, "from brush import sketch as draw", "draw", shape,
                      history="revision", inner=True, more=more)

    supplied = Shape("length", "21", "bound", (("21", 0),))
    change = Shape("*, length", "21", "missing", (("21", None),), "missingRequired tooManyPositional")
    first = revise("start", supplied)
    caller = first["sources"]["sheet.py"]
    yield first
    yield revise("different-keyword", change)
    yield _case("removed", caller, "draw(21)", {}, history="revision")
    yield revise("add-other", supplied, {"margin.py": "def edge("})
    yield _case("stub-added", caller, "draw(21)", {"brush.pyi": "", "brush.py": first["sources"]["brush.py"]},
                history="revision")
    yield revise("restored", supplied)
    for label, module, kind, witness in (
            ("class", "shades", "class-method", Shape("box, y", "52", "bound bound", (("@", 0), ("52", 1)))),
            ("static", "shades", "static-method", Shape("box, y", "52", "bound missing",
                                                        (("52", 0),), "missingRequired")),
            ("retargeted", "papers", "static-method", Shape("box", "52", "bound", (("52", 0),)))):
        yield _known(label, "import " + module + " as pen", "pen.Grid.sketch", witness, kind, module=module,
                     history="descriptors")


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def examples():
    rows = [*_decisions(), *_guards(), *_history()]
    unique = {sha256(encode([r["site"], r["sources"]])).digest() for r in rows}
    # One deliberately restored snapshot. Every other input is distinct.
    if len(unique) + 1 != len(rows) or len({r["tag"] for r in rows}) != len(rows):
        raise ValueError("unexpected duplicate")
    return rows


def _site(entry):
    return {key: entry.get(key) for key in ("file", "line", "byteOffset")}


def grade(case, answer):
    if case["direction"] == "protected":
        if (answer.get("contract") == "unknown" and answer.get("complete") is False
                and answer.get("reasons") and not any(answer.get(k) for k in ("parameters", "arguments", "evidence"))):
            return "protected"
        return "overclaim"
    if answer.get("complete") is not True:
        return "unknown"
    expected = case["expected"]
    if answer.get("contract") != expected["contract"]:
        return "wrong-direction"
    if any(answer.get(k) != expected[k] for k in ("issues", "stage", "targetKind", "implicit")):
        return "wrong-shape"
    params, args = answer.get("parameters", []), answer.get("arguments", [])
    if ([p.get("binding") for p in params] != expected["bindings"]
            or [a.get("parameter") for a in args] != [a["parameter"] for a in expected["arguments"]]
            or any(p.get("arguments") != [j for j, a in enumerate(args) if a["parameter"] == i]
                   for i, p in enumerate(params))):
        return "wrong-slots"
    evidence = {e.get("role"): _site(e) for e in answer.get("evidence", [])}
    if ([*map(_site, params)] != expected["parameters"]
            or [dict(_site(a), parameter=a.get("parameter")) for a in args] != expected["arguments"]
            or any(evidence.get(role) != site for role, site in expected["evidence"].items())):
        return "wrong-sites"
    return "conditional" if answer.get("assumptions") else "missing-premise"


def public(view, file, start, end, key):
    return view.at(file, start, end, facts=key)["facts"][key]


def assess(key, query=public):
    from jstring import Inspector

    previous, rows = {}, []
    for case in examples():
        series = case["history"]
        snapshot = Inspector(case["sources"])
        site = case["site"]
        params = (site["file"], site["byteOffset"]["start"], site["byteOffset"]["end"], key)
        answer = query(snapshot, *params)
        row = dict(tag=case["tag"], history=series, expected=case["direction"], answer=answer,
                   grade=grade(case, answer))
        if series:
            current = previous[series].updated(case["sources"]) if series in previous else snapshot
            row["incremental"] = query(current, *params)
            row["consistent"] = answer == row["incremental"]
            previous[series] = current
        rows.append(row)
    return rows


def summary(rows, key):
    return {"panel": dict(Counter(r[key] for r in rows if not r["history"])),
            "history": dict(Counter(r[key] for r in rows if r["history"])),
            "different": [r["tag"] for r in rows if r.get("consistent") is False]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "call_binding", "declaration_binding"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        rows, key = examples(), "direction"
    else:
        rows, key = assess(args.mode), "grade"
    raw = encode(rows)
    with args.output.open("xb") as out:
        out.write(raw)
    print(json.dumps(dict(sha256=sha256(raw).hexdigest(), **summary(rows, key)), sort_keys=True))
    if args.compare and rows != json.loads(args.compare.read_bytes()):
        raise ValueError("full answer mismatch")


if __name__ == "__main__":
    main()
