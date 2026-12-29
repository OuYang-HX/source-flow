"""Independent documents, expected decisions and byte spans for teaching modules."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


_SIZES = {"layer-count": 5, "dependencies": 5, "manager": 5, "resource-sites": 5,
          "single-layer": 5, "adapter-placement": 5, "boundary": 8}
_EXPECTED = {"deviation": 13, "conforms": 13, "unknown": 12}
_DEF = re.compile(r"§(\w+)\|([^§]+)§")


def _fingerprint(sources):
    digest = sha256()
    for file, source in sorted(sources.items()):
        for part in (file, "python" if file.endswith(".py") else "java", source):
            data = part.encode()
            digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


def _case(group, marked, document, status, observed=None, sites=()):
    """§key|declaration§ defines a byte span, $key references it in a document."""
    sources, refs = {}, {}
    for file, text in marked.items():
        plain = ""
        last = 0
        for match in _DEF.finditer(text):
            plain += text[last:match.start()]
            key, declaration = match.groups()
            if key in refs:
                raise ValueError("duplicate marker")
            start = len(plain.encode())
            plain += declaration
            refs[key] = file, start, len(plain.encode())
            last = match.end()
        sources[file] = plain + text[last:]
        if "§" in sources[file]:
            raise ValueError("invalid marker")

    def expand(value):
        if type(value) is str and value.startswith("$"):
            return refs[value[1:]]
        return [expand(v) for v in value] if isinstance(value, list) else value

    if document is not None:
        document = {"version": 1, "snapshot": _fingerprint(sources), "kind": group, **document}
        document = {key: expand(value) for key, value in document.items()}

    edges = []
    for owner, target, expr, role in sites:
        file, start, end = refs[owner]
        source, needle = sources[file].encode(), expr.encode()
        if source.count(needle, start, end) != 1:
            raise ValueError("expected an unambiguous site in this function")
        at = source.index(needle, start, end)
        edges.append(((file, at, at + len(needle)), refs[owner], refs.get(target), role))
        if (target is None) != (role == "unresolved") or (target is not None and target not in refs):
            raise ValueError("invalid call evidence")
    complete = status != "unknown" and all(target is not None for _, _, target, _ in edges)
    return dict(group=group, sources=sources, contract=document, status=status,
                complete=complete, observed=observed, sites=edges)


def fixtures():
    group = "layer-count"
    yield _case(group, {"tone.py": "def shade(): return 7\n", "pad.py": "def margin(): return 2\n"},
                dict(layers={"tone.py": 0, "pad.py": 0}, minimum=2, maximum=3), "deviation", 1)
    yield _case(group, {"A.java": "class A { static int a(){return 1;} }",
                        "B.java": "class B { static int b(){return 2;} }",
                        "C.java": "class C { static int c(){return 3;} }"},
                dict(layers={"A.java": 0, "B.java": 4, "C.java": 5}, minimum=1, maximum=2), "deviation", 3)
    yield _case(group, {"hue.py": "def hue(): return 4\n", "font.py": "def em(): return 6\n",
                        "line.py": "def line(): return 9\n"},
                dict(layers={"hue.py": "utility", "font.py": 0, "line.py": 8}, minimum=2, maximum=2),
                "conforms", 2)
    yield _case(group, {"Row.java": "class Row { static int gap(){return 4;} }",
                        "Col.java": "class Col { static int gap(){return 4;} }"},
                dict(layers={"Row.java": 2, "Col.java": 2}, minimum=1, maximum=2), "conforms", 1)
    yield _case(group, {"dots.py": "def dots(): return 2\n", "size.py": "def size(): return 6\n"},
                dict(layers={"size.py": 1}, minimum=1, maximum=1), "unknown")

    group = "dependencies"
    yield _case(group, {"face.py": "from box import width as w\n§a|def span(n): return w(n)§\n",
                        "box.py": "§b|def width(n): return n+1§\n"},
                dict(source="face.py", allowed=[]), "deviation", 1, [("a", "b", "w(n)", "outside")])
    yield _case(group, {"Sheet.java": "class Sheet { §a|static int size(){return Dot.w(1)+Dot.w(2);}§ }",
                        "Dot.java": "class Dot { §b|static int w(int n){return n;}§ }"},
                dict(source="Sheet.java", allowed=[]), "deviation", 1,
                [("a", "b", "Dot.w(1)", "outside"), ("a", "b", "Dot.w(2)", "outside")])
    yield _case(group, {"page.py": "import grid\n§a|def page(n): return grid.area(n)§\n",
                        "grid.py": "from line import pad\n§b|def area(n): return pad(n)§\n",
                        "line.py": "def pad(n): return n+1\n"},
                dict(source="page.py", allowed=["grid.py"]), "conforms", 0,
                [("a", "b", "grid.area(n)", "allowed")])
    yield _case(group, {"Label.java": "class Label { static int x(){return 2;} "
                                      "§a|static int y(){return x()+Glyph.h();}§ }",
                        "Glyph.java": "class Glyph { §b|static int h(){return 8;}§ }"},
                dict(source="Label.java", allowed=["Glyph.java"]), "conforms", 0,
                [("a", "b", "Glyph.h()", "allowed")])
    yield _case(group, {"text.py": "§a|def height(measure,n): return measure(n)§\n",
                        "dot.py": "def size(n): return n\n"},
                dict(source="text.py", allowed=[]), "unknown", sites=[("a", None, "measure(n)", "unresolved")])

    group = "manager"
    yield _case(group, {"tab.py": "from cells import raw\n§m|def entry(i): return raw(i)§\n",
                        "cells.py": "§b|def raw(i): return i+4§\n",
                        "card.py": "from cells import raw\nfrom tab import entry\n"
                                   "§v|def draw(i): return entry(i)+raw(i+1)§\n"},
                dict(manager="tab.py", operations=["$b"]), "deviation", 1,
                [("m", "b", "raw(i)", "allowed"), ("v", "b", "raw(i+1)", "outside")])
    yield _case(group, {"Grid.java": "class Grid { §m|static int entry(){return Values.first();}§ }",
                        "Values.java": "class Values { §a|static int first(){return 1;}§ "
                                       "§b|static int last(){return 3;}§ }",
                        "Line.java": "class Line { §c|static int edge(){return Values.last();}§ }"},
                dict(manager="Grid.java", operations=["$a", "$b"]), "deviation", 1,
                [("m", "a", "Values.first()", "allowed"), ("c", "b", "Values.last()", "outside")])
    yield _case(group, {"model.py": "from table import at as element\n§m|def get(x): return element(x)§\n",
                        "table.py": "§b|def at(x): return x*2§\n",
                        "bar.py": "from model import get\ndef draw(i): return get(i)\n"},
                dict(manager="model.py", operations=["$b"]), "conforms", 0,
                [("m", "b", "element(x)", "allowed")])
    yield _case(group, {"Book.java": "class Book { §m|static int row(){return Cells.get();}§ }",
                        "Cells.java": "class Cells { §b|static int get(){return 4;}§ }",
                        "Size.java": "class Size { static int get(){return 8;} }",
                        "Row.java": "class Row { static int height(){return Size.get();} }"},
                dict(manager="Book.java", operations=["$b"]), "conforms", 0,
                [("m", "b", "Cells.get()", "allowed")])
    yield _case(group, {"matrix.py": "from dots import read\n§m|def column(n): return read(n)§\n",
                        "dots.py": "§b|def read(i): return i§\n",
                        "plot.py": "§p|def plot(pick): return pick(2)§\n"},
                dict(manager="matrix.py", operations=["$b"]), "unknown",
                sites=[("m", "b", "read(n)", "allowed"), ("p", None, "pick(2)", "unresolved")])

    group = "resource-sites"
    yield _case(group, {"tile.py": "import coords\n§a|def draw(): return coords.x(1)+coords.x(2)+coords.y(3)§\n",
                        "coords.py": "§x|def x(n): return n§\n§y|def y(n): return n+1§\n"},
                dict(resource="coords.py", caller="$a", operations=["$x", "$y"], maximum=2), "deviation", 3,
                [("a", "x", "coords.x(1)", "counted"), ("a", "x", "coords.x(2)", "counted"),
                 ("a", "y", "coords.y(3)", "counted")])
    yield _case(group, {"Cell.java": "class Cell { §a|static int edge(){return Entries.at(Entries.at(1));}§ }",
                        "Entries.java": "class Entries { §b|static int at(int n){return n+1;}§ }"},
                dict(resource="Entries.java", caller="$a", operations=["$b"], maximum=1), "deviation", 2,
                [("a", "b", "Entries.at(Entries.at(1))", "counted"), ("a", "b", "Entries.at(1)", "counted")])
    yield _case(group, {"strips.py": "from heights import get\n§a|def total(rows):\n    size=0\n"
                                     "    for n in rows: size+=get(n)\n    return size§\n",
                        "heights.py": "§b|def get(i): return i+2§\n"},
                dict(resource="heights.py", caller="$a", operations=["$b"], maximum=1), "conforms", 1,
                [("a", "b", "get(n)", "counted")])
    yield _case(group, {"Matrix.java": "class Matrix { §b|static int point(int i){return i;}§ "
                                      "§a|static int start(){return point(0);}§ "
                                      "static int end(){return point(2)+point(3);} }"},
                dict(resource="Matrix.java", caller="$a", operations=["$b"], maximum=1), "conforms", 1,
                [("a", "b", "point(0)", "counted")])
    yield _case(group, {"table.py": "§b|def value(n): return n+2§\n",
                        "view.py": "§a|def cell(fetch): return fetch(3)§\n"},
                dict(resource="table.py", caller="$a", operations=["$b"], maximum=0), "unknown",
                sites=[("a", None, "fetch(3)", "unresolved")])

    group = "single-layer"
    yield _case(group, {"type.py": "§b|def advance(n): return n+1§\n",
                        "row.py": "from type import advance as adv\n§a|def x(): return adv(1)§\n",
                        "col.py": "import type\n§c|def y(): return type.advance(2)§\n"},
                dict(target="$b", layers={"type.py": 3, "row.py": 0, "col.py": 1}), "deviation", 2,
                [("a", "b", "adv(1)", "counted"), ("c", "b", "type.advance(2)", "counted")])
    yield _case(group, {"Brush.java": "class Brush { §b|static int w(){return 7;}§ "
                                     "§a|static int inner(){return w();}§ }",
                        "Canvas.java": "class Canvas { §c|static int outer(){return Brush.w();}§ }"},
                dict(target="$b", layers={"Brush.java": 2, "Canvas.java": 0}), "deviation", 2,
                [("a", "b", "w()", "counted"), ("c", "b", "Brush.w()", "counted")])
    yield _case(group, {"scale.py": "§b|def dim(n): return n*2§\n",
                        "side.py": "from scale import dim\n§a|def left(): return dim(2)§\n",
                        "axis.py": "from scale import dim\n§c|def right(): return dim(5)§\n"},
                dict(target="$b", layers={"side.py": 1, "axis.py": 1, "scale.py": "utility"}), "conforms", 1,
                [("a", "b", "dim(2)", "counted"), ("c", "b", "dim(5)", "counted")])
    yield _case(group, {"Paper.java": "class Paper { §b|static int step(){return 3;}§ }",
                        "Rule.java": "class Rule { static int step(){return 4;} }",
                        "Head.java": "class Head { §a|static int line(){return Paper.step();}§ }",
                        "Foot.java": "class Foot { static int row(){return Rule.step();} }"},
                dict(target="$b", layers={"Paper.java": 3, "Rule.java": 2, "Head.java": 1, "Foot.java": 0}),
                "conforms", 1, [("a", "b", "Paper.step()", "counted")])
    yield _case(group, {"space.py": "§b|def gap(): return 3§\n",
                        "palette.py": "§a|def size(span): return span()§\n"},
                dict(target="$b", layers={"space.py": 1, "palette.py": 0}), "unknown",
                sites=[("a", None, "span()", "unresolved")])

    group = "adapter-placement"
    yield _case(group, {"display.py": "§x|def factor(): return 2§\n",
                        "heading.py": "§y|def unit(): return 5§\n§a|def top(n): return n+1§\n"},
                dict(modules=["display.py"], adapters=["$x", "$y"], ordinary=["$a"]), "deviation", 1)
    yield _case(group, {"Scale.java": "class Scale { §b|static int pixel(){return 2;}§ "
                                     "§a|static int ordinary(){return 1;}§ }",
                        "Text.java": "class Text { §c|static int left(){return 0;}§ }"},
                dict(modules=["Scale.java"], adapters=["$b"], ordinary=["$a", "$c"]), "deviation", 1)
    yield _case(group, {"screen.py": "§x|def base(): return 1§\n§y|def unit(): return 2§\n",
                        "panel.py": "# 页面\n§a|def pad(n): return n+4§\n"},
                dict(modules=["screen.py"], adapters=["$x", "$y"], ordinary=["$a"]), "conforms", 0)
    yield _case(group, {"Outer.java": "class Outer { §a|static int left(){return 2;}§ }",
                        "Wide.java": "class Wide { §b|static int scale(){return 4;}§ }",
                        "Soft.java": "class Soft { §c|static int scale(){return 6;}§ }"},
                dict(modules=["Wide.java", "Soft.java"], adapters=["$b", "$c"], ordinary=["$a"]), "conforms", 0)
    yield _case(group, {"port.py": "§b|def unit(): return 3§\n",
                        "body.py": "§a|def span(): return 4§\ndef extra(): return 5\n"},
                dict(modules=["port.py"], adapters=["$b"], ordinary=["$a"]), "unknown")

    group = "boundary"
    yield _case(group, {"banner.py": "def banner(): return 3\n"}, None, "unknown")
    yield _case(group, {"print.py": "def line(): return 1\n"},
                dict(kind="dependencies", source="print.py", allowed=[], snapshot="0"*64), "unknown")
    yield _case(group, {"Mark.java": "class Mark { static int value(){return 0;} }"},
                dict(kind="layer-count", version=2, layers={"Mark.java": 0}, minimum=1, maximum=1), "unknown")
    yield _case(group, {"margin.py": "def plus(): return 4\n",
                        "Base.java": "class Base { static int zero(){return 0;} }"},
                dict(kind="dependencies", source="margin.py", allowed=["Base.java"]), "unknown")
    yield _case(group, {"Card.java": "class Card { int height(){return 6;} }"},
                dict(kind="dependencies", source="Card.java", allowed=[]), "unknown")
    yield _case(group, {"dot.py": "def §b|gap§(): return 8\n"},
                dict(kind="single-layer", target="$b", layers={"dot.py": 0}), "unknown")
    yield _case(group, {"box.py": "§b|def row(i): return i§\n",
                        "pane.py": "from box import row\n§a|def pane(width): return row(2)+width(4)§\n"},
                dict(kind="dependencies", source="pane.py", allowed=[]), "deviation", 1,
                [("a", "b", "row(2)", "outside"), ("a", None, "width(4)", "unresolved")])
    yield _case(group, {"slots.py": "§b|def get(i): return i+1§\n",
                        "grid.py": "from slots import get\n§a|def first(): return get(0)§\n"
                                   "def unknown(step): return step(2)\n"},
                dict(kind="resource-sites", caller="$a", resource="slots.py", operations=["$b"], maximum=1),
                "conforms", 1, [("a", "b", "get(0)", "counted")])


def freeze():
    digest, groups, expected, seen = sha256(), Counter(), Counter(), set()
    for item in fixtures():
        key = _fingerprint(item["sources"])
        if key in seen:
            raise ValueError("a source snapshot was counted twice")
        seen.add(key)
        groups[item["group"]] += 1
        expected[item["status"]] += 1
        digest.update((json.dumps(item, sort_keys=True) + "\n").encode())
    if groups != _SIZES or expected != _EXPECTED:
        raise ValueError("fixture denominators changed")
    return dict(schema=1, cases=len(seen), groups=groups, expected=expected,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _position(sources, span):
    if span is None:
        return None
    file, start, end = span
    return dict(file=file, line=sources[file].encode().count(b"\n", 0, start) + 1,
                byteOffset=dict(start=start, end=end))


def _definitions(sources, document):
    result = []
    for key, role in (("operations", "operation"), ("caller", "caller"), ("target", "target"),
                      ("adapters", "adapter"), ("ordinary", "ordinary")):
        if key not in document:
            continue
        values = [document[key]] if key in {"caller", "target"} else document[key]
        for ref in values:
            entry = dict(_position(sources, ref), role=role)
            if role in {"adapter", "ordinary"}:
                entry["outside"] = (ref[0] in document["modules"]) != (role == "adapter")
            result.append(entry)
    return result


def _check(case, result, repeat):
    if result != repeat:
        return "unstable"
    fields = {"kind", "check", "status", "complete", "reasons", "observed", "modules", "definitions", "sites"}
    if set(result) != fields or result["kind"] != "architecture":
        return "shape"
    if result["status"] != case["status"]:
        return "decision"
    if (result["complete"] is not case["complete"] or bool(result["reasons"]) == case["complete"]
            or result["observed"] != case["observed"] or type(result["observed"]) is bool):
        return "measurement"
    if case["status"] == "unknown" and not case["sites"]:
        return "unexpected-evidence" if any(result[k] for k in ("modules", "definitions", "sites")) else None
    sources, document = case["sources"], case["contract"]
    if result["check"] != document["kind"]:
        return "contract"
    expected_modules = [_position(sources, (file, 0, len(code.encode()))) for file, code in sources.items()]
    expected_sites = [dict(_position(sources, at), caller=_position(sources, caller),
                           target=_position(sources, target), role=role)
                      for at, caller, target, role in case["sites"]]
    for key, expected in (("modules", expected_modules), ("definitions", _definitions(sources, document)),
                          ("sites", expected_sites)):
        order = lambda row: json.dumps(row, sort_keys=True)
        if sorted(expected, key=order) != sorted(result[key], key=order):
            return key
    return None


def run():
    from jstring import Inspector
    from jstring.architecture import Architecture

    report, errors, results = freeze(), [], Counter()
    cold = warm = size = 0
    for i, case in enumerate(fixtures()):
        try:
            view = Inspector(case["sources"])
            start = perf_counter_ns()
            policy = Architecture(view)
            first = policy.describe(case["contract"])
            middle = perf_counter_ns()
            repeat = policy.describe(case["contract"])
            stop = perf_counter_ns()
            cold += middle - start
            warm += stop - middle
            size += len(json.dumps(first, sort_keys=True, separators=(",", ":")).encode())
            failure = _check(case, first, repeat)
            if failure is None:
                results[first["status"]] += 1
        except Exception as exc:
            failure = type(exc).__name__
        if failure:
            errors.append(dict(index=i, check=failure))
    return dict(report, matched=results, failures=errors, coldMs=cold / 1e6, warmMs=warm / 1e6, factBytes=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true", help="hash independent inputs without loading the engine")
    result = freeze() if parser.parse_args().freeze else run()
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
