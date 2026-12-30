"""Independent lexical labels for argument routes. The classroom text is never executed."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from time import perf_counter_ns


EXTENSIONS = ("java", "py", "js", "ts", "tsx", "ets")


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _location(files, file, token, within=None, occurrence=0):
    """Read coordinates from the handwritten template, independent of any parser."""
    buf = files[file].encode()
    phrase = (within or token).encode()
    start = -1
    for _ in range(occurrence + 1):
        start = buf.index(phrase, start + 1)
    start += phrase.index(token.encode())
    return dict(file=file, line=1 + buf[:start].count(b"\n"),
                byteOffset=dict(start=start, end=start + len(token.encode())))


def _path(steps, site, kind="literal", closed=None):
    return dict(steps=steps, terminal=dict(kind=kind, site=site),
                complete=kind == "literal" if closed is None else closed)


def _panel(ext):
    java, python = ext == "java", ext == "py"
    typed = ext in {"ts", "tsx", "ets"}
    panel, page = "Panel." + ext, "Page." + ext
    name = "Panel.place" if java else "place"
    flag = "True" if python else "true"

    def fn(name, args, expr, lines=()):
        def param(s):
            word = ("boolean" if s == "compact" else "String" if java else "string")
            return word + " " + s if java else s + ": " + word if typed else s

        params = ", ".join(map(param, args))
        body = "\n    ".join([*lines, "return " + expr])
        if python:
            return f"def {name}({params}):\n    {body}\n"
        start = "static String " if java else "export function "
        hint = ": string" if typed else ""
        return f"{start}{name}({params}){hint} {{\n    {body};\n}}\n"

    def module(label, source):
        if java:
            return f"// 绘图\nclass {label} {{\n{source}}}\n"
        if python:
            return "# 绘图\n" + ("from Panel import place\n" if label == "Page" else "") + source
        return "// 绘图\n" + ('import { place } from "./Panel";\n' if label == "Page" else "") + source

    target = module("Panel", fn("place", ["inset", "caption"], "caption"))
    formal = _location({panel: target}, panel, "caption")

    def build(body):
        return {panel: target, page: module("Page", body)}

    def case(family, files, paths, *, query=formal, truncated=False, closed=None):
        if closed is None:
            closed = all(p["complete"] for p in paths)
        return dict(id=ext + "/" + family, files=files, query=query, expected=paths,
                    complete=closed, truncated=truncated)

    def pos(token, within=None, occurrence=0):
        return _location(files, page, token, within, occurrence)

    def call(arg, pad='"margin"'):
        return f"{name}({pad}, {arg})"

    def step(arg, pad='"margin"'):
        text = call(arg, pad)
        return dict(kind="parameter-argument", call=pos(text), formal=formal, index=1,
                    argument=pos(arg, text))

    def branch(relation, text, index):
        return dict(kind=relation, expression=pos(text), index=index)

    def draw(arg, args=(), lines=()):
        return fn("draw", args, call(arg), lines)

    for family, arg in (("direct", '"绘制"'), ("wrapped", '(("绘制"))')):
        files = build(draw(arg))
        yield case(family, files, [_path([step(arg)], pos('"绘制"'))])

    files = build(fn("sky", [], call('"tint"', '"upper"')) + fn("sea", [], call('"tint"', '"lower"')))
    yield case("equal-text", files, [
        _path([step('"tint"', pad)], pos('"tint"', call('"tint"', pad)))
        for pad in ('"upper"', '"lower"')])

    expr = '"top" + "edge"'
    files = build(draw(expr))
    yield case("concat", files, [_path([step(expr), branch("concat", expr, i)], pos(token))
                                  for i, token in enumerate(('"top"', '"edge"'))])

    expr = '"wide" if compact else "tall"' if python else 'compact ? "wide" : "tall"'
    files = build(draw(expr, ["compact"]))
    yield case("conditional", files, [_path([step(expr), branch("alternative", expr, i)], pos(token))
                                       for i, token in enumerate(('"wide"', '"tall"'))])

    prefix, end = ("String ", ";") if java else ("", "") if python else ("let ", ";")
    initial, replace = 'shade = "warm"', 'shade = "cool"'
    condition = ('if compact: ' + replace if python else 'if (compact) { ' + replace + '; }')
    for family, extra, origins in (
        ("copy", [], [initial]),
        ("overwrite", [replace + end], [replace]),
        ("join", [condition], [initial, replace]),
    ):
        files = build(draw("shade", ["compact"], [prefix + initial + end, *extra]))
        read = pos("shade", call("shade"))
        labels = []
        for origin in origins:
            value = origin.split(" = ")[1]
            copy = dict(kind="copy", read=read, definition=pos("shade", origin), expression=pos(value))
            labels.append(_path([step("shade"), copy], pos(value)))
        yield case(family, files, labels)
        if family == "overwrite":
            yield case("local-only", files, [_path(labels[0]["steps"][1:], pos('"cool"'))], query=read)

    files = build(draw("swatch", ["swatch"]))
    yield case("open", files, [_path([step("swatch")], pos("swatch"), "open-parameter")])

    expr = 'swatch + "suffix"'
    files = build(draw(expr, ["swatch"]))
    yield case("operand", files, [
        _path([step(expr), branch("operand", expr, 0)], pos("swatch"), "open-parameter"),
        _path([step(expr), branch("operand", expr, 1)], pos('"suffix"'), closed=False)])

    expr = 'pick("paint")'
    files = build(fn("pick", ["tone"], "tone") + draw(expr))
    yield case("call-result", files, [_path([step(expr)], pos(expr), "opaque-call")])

    files = build(draw('palette("tone")'))
    expr = 'palette("tone")'
    yield case("unresolved-result", files, [_path([step(expr)], pos(expr), "opaque-call")])

    expr = '"box" + "line"'
    files = build(draw('"title"') + fn("relay", ["swatch"], call("swatch"))
                  + fn("frame", [], call(expr)) + fn("style", [], call("palette()")))
    yield case("mixed", files, [
        _path([step('"title"')], pos('"title"')),
        _path([step("swatch")], pos("swatch"), "open-parameter"),
        *[_path([step(expr), branch("concat", expr, i)], pos(token))
          for i, token in enumerate(('"box"', '"line"'))],
        _path([step("palette()")], pos("palette()"), "opaque-call")])

    # Both incoming positions are traced at both sites. Neither a feasibility
    # test on compact nor a union of the four edges recovers these four routes.
    arms = [call("swatch", '"high"'), call("swatch", '"low"')]
    line = ("if compact: return " + arms[0] if python else "if (compact) { return " + arms[0] + "; }")
    labels = ['"north"', '"south"']
    roots = [f'relay({value}, {flag})' for value in labels]
    files = build(fn("relay", ["swatch", "compact"], arms[1], [line])
                  + fn("one", [], roots[0]) + fn("two", [], roots[1]))
    paths = []
    for pad in ('"high"', '"low"'):
        for root, value in zip(roots, labels, strict=True):
            transfer = dict(kind="parameter-argument", call=pos(root), formal=pos("swatch"), index=0,
                            argument=pos(value))
            paths.append(_path([step("swatch", pad), transfer], pos(value)))
    yield case("diamond", files, paths)

    rec = "relay(swatch, " + flag + ")"
    root = 'relay("light", ' + flag + ')'
    line = ("if compact: return " + call("swatch") if python
            else "if (compact) { return " + call("swatch") + "; }")
    files = build(fn("relay", ["swatch", "compact"], rec, [line]) + fn("one", [], root))
    paths = []
    for origin, arg, kind in [(rec, "swatch", "cycle"), (root, '"light"', "literal")]:
        transfer = dict(kind="parameter-argument", call=pos(origin), formal=pos("swatch"), index=0,
                        argument=pos(arg, origin))
        paths.append(_path([step("swatch"), transfer], pos(arg), kind))
    yield case("recursion", files, paths)

    files = build(draw('"ink"') + fn("extra", [], 'palette("ink")'))
    yield case("unresolved-elsewhere", files, [_path([step('"ink"')], pos('"ink"'))], closed=False)

    palette = ('static class Palette { static final String tint = "rose"; }\n' if java else
               'class Palette:\n    tint = "rose"\n' if python else
               'const Palette = {tint: "rose"};\n')
    files = build(palette + draw("Palette.tint"))
    yield case("field", files, [_path([step("Palette.tint")], pos("Palette.tint"), "unknown")])

    # 33 distinct callers plus the callee exceed the agreed default limit of 32
    # entered units. Every emitted route must be one of the original 33.
    values = [f'"tile{i:02d}"' for i in range(33)]
    files = build("".join(fn(f"box{i:02d}", [], call(value)) for i, value in enumerate(values)))
    yield case("pressure", files, [_path([step(v)], pos(v)) for v in values], truncated=True, closed=False)


def cases():
    return [case for ext in EXTENSIONS for case in _panel(ext)]


def digest(panel):
    return hashlib.sha256(_json(panel).encode()).hexdigest()


def _edges(paths):
    return {_json([s["formal"]["file"], s["formal"]["byteOffset"], s["index"], s["call"]["file"],
                   s["call"]["byteOffset"], s["argument"]["byteOffset"]])
            for p in paths for s in p["steps"] if s["kind"] == "parameter-argument"}


def _project(path):
    terminal = path["terminal"]
    return dict(steps=path["steps"], complete=path["complete"],
                terminal={k: terminal[k] for k in ("kind", "site")})


def score(item, fact, legacy=False):
    truth = item["expected"]
    expected = Counter(map(_json, truth))
    goal = _edges(truth)
    if legacy:
        observed = {_json([s["calleeFile"], s["parameterByteOffset"], s["parameterIndex"], s["callerFile"],
                           s["callByteOffset"], s["argumentByteOffset"]]) for s in fact.get("edges", [])}
        paths = []
    else:
        paths = fact.get("paths", [])
        observed = _edges(paths)
    returned = Counter(_json(_project(p)) for p in paths)
    hit, extra = sum((returned & expected).values()), sum((returned - expected).values())
    exact = returned == expected
    complete = fact["complete"] is item["complete"]
    limits = fact.get("truncated") is item["truncated"]
    guarded = all(p["complete"] is (not p["reasons"]) for p in paths)
    consistent = (fact["complete"] is (not fact["reasons"]) and guarded and limits and complete)
    pressure = item["truncated"]
    return dict(edgeHit=len(goal & observed), edgeExtra=len(observed - goal), edgeMissing=len(goal - observed),
                paths=len(truth), hit=hit, extra=extra, missing=len(truth) - hit,
                exact=exact, pressure=pressure, overclaim=fact["complete"] and not item["complete"],
                # A bounded prefix is scored separately. Its missing paths remain in the denominator.
                passCase=not legacy and consistent and (0 < hit < len(truth) and extra == 0 if pressure else exact))


def _query(item, facts):
    from jstring import Inspector
    view = Inspector(item["files"])
    q = item["query"]
    file, span = q["file"], q["byteOffset"]
    start, end = span["start"], span["end"]
    if facts != "standalone":
        return lambda: view.at(file, start, end, facts=facts)["facts"][facts]
    from jstring.argument_sources import ArgumentSources
    from jstring.callers import Callers
    from jstring.structure import enclosing
    view._ensure_resolver()
    engine = ArgumentSources(Callers(view.evaluator, view._resolver, view._unit))
    node = view.evaluator.exact_node(file, start, end)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return lambda: engine.describe(file, node, unit)


def run(facts="standalone", *, reverse=False, details=False, timings=False):
    panel = cases()
    totals = Counter()
    rows = {}
    for item in reversed(panel) if reverse else panel:
        begin = perf_counter_ns() if timings else 0
        query = _query(item, facts)
        first = query()
        middle = perf_counter_ns() if timings else 0
        again = query()
        if first != again:
            raise AssertionError("unstable repeat query " + item["id"])
        if timings:
            end = perf_counter_ns()
        points = score(item, first, facts == "callers")
        totals.update(points)
        if details or timings:
            rows[item["id"]] = dict(score=points, fact=first)
            if timings:
                rows[item["id"]].update(firstNs=middle - begin, repeatNs=end - middle)
    report = dict(facts=facts, snapshots=len(panel), digest=digest(panel), totals=dict(totals))
    if rows:
        report["rows"] = rows
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--facts", choices=("standalone", "argument_sources", "callers"), default="standalone")
    cli.add_argument("--manifest", action="store_true")
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--details", action="store_true")
    cli.add_argument("--timings", action="store_true")
    args = cli.parse_args()
    print(_json(cases() if args.manifest else run(args.facts, reverse=args.reverse, details=args.details,
                                                 timings=args.timings)))


if __name__ == "__main__":
    main()
