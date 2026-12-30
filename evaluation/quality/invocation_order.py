"""Java invocation-order development regressions, independent of the blind panels.

Only run() imports the public analyzer. Java sources are inert UTF-8 strings.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

_FACT = "allocation_contexts"
_SITE = re.compile(r"@([a-z]+)\[(.*?)\]@", re.S)
_READ = "a * 7 - b"
_TARGET = "ink/Dot.java"
_PAGE = "ink/Page.java"
_HEADER = "package ink;\n// 纸上练习\n"
_PEER = "package dye;\npublic class Dot { public int mark(int a, int b) { return b; } }\n"
_OTHER = "class Dot { int mark(int a, int b) { return b; } }"
_CALL = "@in[new Dot().mark(4, 2)]@"


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _bytes(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(_bytes(obj)).hexdigest()


def _int(n):
    return (n + 2**31) % 2**32 - 2**31


def _span(file, data, start, end):
    return dict(file=file, line=data[:start].count(b"\n") + 1, byteOffset=dict(start=start, end=end))


def _erase(file, marked, anchors):
    data = bytearray()
    offset = 0
    for m in _SITE.finditer(marked):
        key, body = m.groups()
        _check(key not in anchors and body, "duplicate or empty marker")
        data.extend(marked[offset:m.start()].encode())
        start = len(data)
        data.extend(body.encode())
        anchors[key] = _span(file, data, start, len(data))
        offset = m.end()
    data.extend(marked[offset:].encode())
    _check(b"@" not in data, "unmatched marker")
    return data.decode()


def _exercise(group, name, body, pair=(4, 2), *, mode="hit", helper="", target="",
              header="", peer=False, bridge="", final=False, static=False, paths=None):
    """Inputs carry only the sources. The author supplies pairs and call directions."""
    modifier = "static " if static else ""
    title = "final " if final else ""
    leaf = (_HEADER + f"public {title}class Dot {{\n"
            f"    public {modifier}int mark(int a, int b) {{ return @read[{_READ}]@; }}\n"
            f"    {target}\n}}\n")
    root = (_HEADER + header + "class Page {\n"
            f"    {helper}\n    static int draw() {{ {body} }}\n}}\n")
    program = {_TARGET: leaf, _PAGE: root}
    if peer:
        program["dye/Dot.java"] = _PEER
    if bridge:
        program["ink/Guide.java"] = _HEADER + "class Guide {\n    " + bridge + "\n}\n"
    if paths is None:
        paths = [] if mode in {"open", "absent"} else [(("in",), None if mode == "stop" else pair)]
    return dict(group=group, name=name, mode=mode, program=program, paths=paths)


def _cases():
    # Each tuple is recorded at the instant the corresponding argument is
    # evaluated. The same object origin is expressed in three different ways.
    for key, init, args, pair in (
        ("post-read", "int x = 4;", "x++, x", (4, 5)),
        ("pre-post", "int x = 4;", "++x, x--", (5, 5)),
        ("read-pre", "int x = 4;", "x, --x", (4, 3)),
        ("compound", "int x = 4;", "x += 3, x *= 2", (7, 14)),
        ("nested", "int x = 4;", "x = x++ + 2, ++x", (6, 7)),
        ("wrap", "int x = 2147483647;", "x++, x", (2147483647, -2147483648)),
    ):
        for form, pre, recv in (("fresh", "", "new Dot()"), ("alias", "Dot d = new Dot(); ", "d"),
                                ("class", "", "Dot")):
            yield _exercise("actual-" + form, key, f"{init} {pre}return @in[{recv}.mark({args})]@;",
                            pair, static=form == "class")

    factory = "static Dot make() { return null; }"
    yield _exercise("receiver", "null-factory", "Dot d = make(); return @in[d.mark(4, 2)]@;",
                    mode="stop", helper=factory, final=True)
    yield _exercise("receiver", "null-copy", "Dot d = make(); Dot e = d; return @in[e.mark(4, 2)]@;",
                    mode="stop", helper=factory, final=True)
    yield _exercise("receiver", "null-literal", "Dot d = null; return @in[d.mark(4, 2)]@;",
                    mode="stop", final=True)
    yield _exercise("receiver", "fresh-factory", "Dot d = make(); return @in[d.mark(4, 2)]@;",
                    helper="static Dot make() { return new Dot(); }", final=True)
    yield _exercise("receiver", "static-null", "Dot d = null; return @in[d.mark(4, 2)]@;", static=True)
    yield _exercise("receiver", "fresh-copy", "Dot d = new Dot(); Dot e = d; return @in[e.mark(4, 2)]@;")

    zero = "static int width() { return 0; }"
    for key, body, helper, mode in (
        ("quotient", f"return 3 / width() + {_CALL};", zero, "stop"),
        ("residue", f"return 3 % width() + {_CALL};", zero, "stop"),
        ("computed-argument", "return 3 / width() + @in[new Dot().mark(2 + 2, 2)]@;", zero, "stop"),
        ("prior-statement", f"int x = 3 / width(); return {_CALL};", zero, "stop"),
        ("nonzero", f"return 3 / width() + {_CALL};", "static int width() { return 1; }", "hit"),
        ("following", f"return {_CALL} + 3 / width();", zero, "hit"),
    ):
        yield _exercise("order", key, body, helper=helper, mode=mode)

    for key, guard, helper, mode in (
        ("positive", "shown()", "static boolean shown() { return true; }", "hit"),
        ("negative", "shown()", "static boolean shown() { return false; }", "stop"),
        ("nested-negative", "new Panel().shown()",
         "static class Panel { boolean shown() { return false; } }", "stop"),
        ("mutable-input", "visible", "static boolean visible;", "open"),
        ("open-method", "shown()", "static boolean shown() { return visible; } static boolean visible;", "open"),
        ("short-circuit", "false && visible", "static boolean visible;", "stop"),
    ):
        yield _exercise("guard", key, f"if ({guard}) return {_CALL}; return 0;", helper=helper, mode=mode)

    # Integer promotion is applied before selecting between int and long.
    alternative = "public int mark(long a, int b) { return b; }"
    for key, init, args, pair in (
        ("byte", "byte z = 120;", "z, z + 10", (120, 130)),
        ("char", "char z = 'A';", "z, z - 70", (65, -5)),
        ("short", "short z = 32000;", "z * 2, z", (64000, 32000)),
        ("negative", "byte z = (byte)255;", "-z, z", (1, -1)),
        ("shift", "int z = 1;", "z << 33L, z", (2, 1)),
        ("cast", "long z = 4294967298L;", "(int)z, (int)(z - 5)", (2, -3)),
    ):
        yield _exercise("promotion", key, f"{init} return @in[new Dot().mark({args})]@;", pair,
                        target=alternative)

    for key, header, peer, mode in (
        ("none", "", False, "hit"),
        ("same-package", "import ink.*;\n", False, "hit"),
        ("two-wildcards", "import ink.*;\nimport dye.*;\n", True, "hit"),
        ("peer-wildcard", "import dye.*;\n", True, "hit"),
        ("explicit-local", "import ink.Dot;\nimport dye.*;\n", True, "hit"),
        ("explicit-peer", "import dye.Dot;\n", True, "absent"),
    ):
        yield _exercise("imports", key, f"return {_CALL};", header=header, peer=peer, mode=mode)

    yield _exercise("shadow", "local-type", f"{_OTHER} return {_CALL};", mode="absent")
    yield _exercise("shadow", "member-type", f"return {_CALL};", helper="static " + _OTHER, mode="absent")
    yield _exercise("shadow", "value", "Dot pen = new Dot(); return @in[pen.mark(4, 2)]@;",
                    helper="static Dot pen;")
    yield _exercise("shadow", "sibling", "{ int pen = 5; } { Dot pen = new Dot(); return @in[pen.mark(4, 2)]@; }")
    yield _exercise("shadow", "alias", "final Dot pen = new Dot(); var d = pen; return @in[((d)).mark(4, 2)]@;")
    yield _exercise("shadow", "rebound", "Dot pen = new Dot(); pen = new Mask(); return @in[pen.mark(4, 2)]@;",
                    helper="static class Mask extends Dot { public int mark(int a, int b) { return a; } }",
                    mode="absent")

    for key, arg, other, mode in (
        ("widened", "4", alternative, "hit"),
        ("other-width", "4L", alternative, "absent"),
        ("other-kind", "true", "public int mark(boolean a, int b) { return b; }", "absent"),
        ("arity", "4", "public int mark(int a) { return a; }", "hit"),
        ("literal", "4", "public int mark(byte a, int b) { return b; }", "hit"),
        ("byte", "(byte)4", "public int mark(byte a, int b) { return b; }", "absent"),
    ):
        yield _exercise("selection", key, f"return @in[new Dot().mark({arg}, 2)]@;", target=other, mode=mode)

    for key, outer, inner, routes, leaf_static in (
        ("static-in", "new Guide()", "Dot", False, True),
        ("static-out", "Guide", "new Dot()", True, False),
        ("static-both", "Guide", "Dot", True, True),
        ("fresh-both", "new Guide()", "new Dot()", False, False),
        ("grouped", "((new Guide()))", "(new Dot())", False, False),
        ("alias-outer", "pen", "new Dot()", False, False),
    ):
        pre = "Guide pen = new Guide(); " if outer == "pen" else ""
        bridge = (("static " if routes else "") + "int transfer(int u, int v) { "
                  + f"return @in[{inner}.mark(v + 1, u - 1)]@; }}")
        yield _exercise("relay", key, pre + f"return @out[{outer}.transfer(5, 9)]@;",
                        paths=[(("in", "out"), (10, 4))], static=leaf_static, bridge=bridge)

    another = "@next[new Dot().mark(1, 3)]@"
    yield _exercise("incoming", "multiple", f"return {_CALL} + {another};",
                    paths=[(("in",), (4, 2)), (("next",), (1, 3))])
    yield _exercise("incoming", "identical", f"return {_CALL} + {_CALL.replace('@in', '@next')};",
                    paths=[(("in",), (4, 2)), (("next",), (4, 2))])
    yield _exercise("incoming", "branch", f"return false ? {another} : {_CALL};",
                    paths=[(("in",), (4, 2)), (("next",), None)])
    yield _exercise("incoming", "open-parameter", f"return {_CALL};", mode="mixed",
                    helper="static int paint(int n) { return new Dot().mark(n, 2); }")
    yield _exercise("incoming", "open-receiver", f"return {_CALL};", mode="mixed",
                    helper="static int paint(Dot t, int n) { return t.mark(n, 2); }")
    yield _exercise("incoming", "unrelated-subclass", f"return {_CALL};",
                    helper="static class Mask extends Dot { public int mark(int a, int b) { return b; } }")


def freeze():
    """Expose independent inputs and reference answers without touching an analyzer."""
    queries, labels, snapshots = [], [], set()
    for case in _cases():
        anchors = {}
        sources = {file: _erase(file, body, anchors) for file, body in case["program"].items()}
        snap = digest(sources)
        _check(snap not in snapshots, "duplicate input")
        snapshots.add(snap)
        text = sources[_TARGET].encode()
        base = anchors["read"]["byteOffset"]["start"]
        _check(text[base:base+len(_READ)] == _READ.encode(), "wrong target")
        for slot, start, end in (("first", 0, 1), ("second", len(_READ)-1, len(_READ)),
                                 ("expression", 0, len(_READ))):
            chains = []
            for path, pair in case["paths"]:
                row = dict(calls=[anchors[key] for key in path], mayReach=pair is not None)
                if pair is not None:
                    a, b = pair
                    row["value"] = dict(first=a, second=b, expression=_int(7*a - b))[slot]
                chains.append(row)
            key = "/".join([case["group"], case["name"], slot])
            site = _span(_TARGET, text, base + start, base + end)
            queries.append(dict(key=key, snapshot=snap, sources=sources, **site))
            labels.append(dict(key=key, group=case["group"], mode=case["mode"], contexts=chains))
    _check(len(queries) == len({q["key"] for q in queries}) == 216, "incomplete exercise inventory")
    return queries, labels


def inventory(queries, labels):
    return dict(inputs=digest(queries), labels=digest(labels), requests=len(queries),
                snapshots=len({q["snapshot"] for q in queries}),
                groups=Counter(label["group"] for label in labels),
                modes=Counter(label["mode"] for label in labels))


def _position(q, site, default=None):
    path, line, span = site.get("file", default), site["line"], site["byteOffset"]
    start, end = span["start"], span["end"]
    data = q["sources"][path].encode()
    _check(type(line) is type(start) is type(end) is int and 0 <= start < end <= len(data)
           and data[:start].count(b"\n") + 1 == line, "invalid location")
    data[start:end].decode()
    return path, line, start, end


def _key(q, row):
    sites = row["calls"]
    _check(type(sites) is list and sites, "expected a call chain")
    return tuple(_position(q, site) for site in sites)


def _complete(item):
    complete = item["complete"]
    reasons = item["reasons"]
    _check(type(complete) is bool and type(reasons) is list and complete != bool(reasons)
           and all(type(r) is str and r.strip() for r in reasons), "inconsistent status")
    return complete


def _classify(q, y, answer):
    if "error" in answer:
        return "exception"
    fact = answer["facts"][_FACT]
    if (answer["language"] != "java" or _position(q, answer) != _position(q, q)
            or _position(q, fact, q["file"]) != _position(q, q)):
        return "position"
    closed = _complete(fact)
    _check(isinstance(fact["contexts"], list), "contexts")
    for site in fact.get("evidence", []):
        _position(q, site)
    wanted = {_key(q, r): r for r in y["contexts"]}
    observed, seen = set(), set()
    for row in fact["contexts"]:
        path = _key(q, row)
        if path in seen:
            return "duplicate"
        seen.add(path)
        if not _complete(row):
            if closed or row.get("mayReach", 0) is not None or "value" in row:
                return "uncleared"
            continue
        if y["mode"] == "open":
            return "overclaim"
        if path not in wanted:
            return "wrong-chain"
        target = wanted[path]
        if row["mayReach"] is not target["mayReach"]:
            return "wrong-reach"
        if target["mayReach"]:
            if type(row.get("value")) is not int or row["value"] != target["value"]:
                return "wrong-value"
        elif "value" in row:
            return "uncleared"
        observed.add(path)
    if y["mode"] in {"open", "absent"}:
        return "overclaim" if closed else "protected"
    if y["mode"] == "mixed":
        if closed:
            return "overclaim"
        return "known-subset" if observed == wanted.keys() else "unknown"
    if closed:
        if observed != wanted.keys():
            return "missing"
        return "skipped" if y["mode"] == "stop" else "exact"
    if y["mode"] == "stop" and not observed:
        return "protected"
    return "partial" if observed else "unknown"


def grade(q, label, answer):
    _check(q["key"] == label["key"], "question and label differ")
    try:
        return _classify(q, label, answer)
    except (KeyError, TypeError, ValueError, AttributeError):
        return "schema"


def _observe(view, q):
    try:
        reply = view.at(q["file"], **q["byteOffset"], facts=_FACT)
        return json.loads(_bytes(reply))
    except Exception as error:
        return {"error": type(error).__name__}


def run(*, reverse=False):
    """Report stable semantic observations. No durations, timestamps or host paths."""
    from jstring import Inspector

    queries, labels = freeze()
    rows, totals = [], Counter()
    by_group, by_mode = defaultdict(Counter), defaultdict(Counter)
    last, view, unstable = None, None, 0
    order = range(len(queries))
    for index in reversed(order) if reverse else order:
        q, y = queries[index], labels[index]
        if q["snapshot"] != last:
            sources = q["sources"]
            if reverse:
                sources = dict(reversed(list(sources.items())))
            view = Inspector(sources)
            last = q["snapshot"]
        answer, repeat = _observe(view, q), _observe(view, q)
        outcome = grade(q, y, answer)
        stable = _bytes(answer) == _bytes(repeat)
        unstable += int(not stable)
        totals[outcome] += 1
        by_group[y["group"]][outcome] += 1
        by_mode[y["mode"]][outcome] += 1
        row = dict(key=q["key"], mode=y["mode"], grade=outcome, stable=stable, first=answer)
        if not stable:
            row["repeat"] = repeat
        rows.append(row)
    if reverse:
        rows.reverse()
    return dict(inventory=inventory(queries, labels), totals=totals, byGroup=by_group,
                byMode=by_mode, unstable=unstable, rows=rows, rowsSha256=digest(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "run"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        q, y = freeze()
        result = dict(inputs=q, labels=y, inventory=inventory(q, y))
    else:
        result = run(reverse=args.reverse)
    data = _bytes(result)
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "labels", "inputs"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != data:
        raise ValueError("different reports")


if __name__ == "__main__":
    main()
