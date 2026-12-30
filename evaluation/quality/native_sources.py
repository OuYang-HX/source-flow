"""Source route exercises for four native grammars. Text only, no execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


BASELINE = "4a3c64a7d323eeed47547900c58809b18fda587cbcd720a7ec2655539b8811ee"
DIGESTS = {
    "dev": "e5762895df607880805c573b8b850428176be1e1459bbcb6f990ff57deb393c1",
    "holdout": "33865463f18479e4a16824d31c5d314b5dfe47e23175f289834107471a461f01",
}
LANG = {"c": "c", "cpp": "cpp", "go": "go", "rust": "rs"}
FACTS = ("callers", "argument_sources")
_MARK = re.compile(r"«([a-z][a-z0-9_]*):|»")


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(obj):
    return sha256(_json(obj).encode()).hexdigest()


def _fn(lang, name, args, body):
    """'?' denotes a flag and '!' a mutable argument. Marks never affect syntax."""
    params = []
    for arg in args:
        flag, mutable = arg.startswith("?"), arg.startswith("!")
        arg = arg.lstrip("?!")
        if lang == "go":
            params.append(arg + (" bool" if flag else " int"))
        elif lang == "rust":
            params.append(("mut " if mutable else "") + arg + (": bool" if flag else ": i32"))
        else:
            params.append(("bool " if flag and lang == "cpp" else "int ") + arg)
    joined = ", ".join(params) or ("void" if lang == "c" else "")
    kind = {"go": "func", "rust": "fn"}.get(lang, "int")
    result = {"go": " int", "rust": " -> i32"}.get(lang, "")
    return f"{kind} {name}({joined}){result} {{ {body} }}"


def _local(lang, name, expr, *, mutable=False):
    if lang == "go":
        return f"var {name} int = {expr}; "
    if lang == "rust":
        return f"let {'mut ' if mutable else ''}{name}: i32 = {expr}; "
    return f"int {name} = {expr}; "


def _branch(lang, condition, yes, no=None):
    tag = f"({condition})" if lang in ("c", "cpp") else condition
    other = f" else {{ {no} }}" if no else ""
    return f"if {tag} {{ {yes} }}{other}" + ("; " if lang == "go" else " ")


def _spans(lang, marked):
    file = "Canvas." + LANG[lang]
    start, source, stack, spans = 0, bytearray(), [], {}
    for m in _MARK.finditer(marked):
        source.extend(marked[start:m.start()].encode())
        if m[1]:
            stack.append((m[1], len(source), source.count(b"\n")+1))
        else:
            ident, at, line = stack.pop()
            if ident in spans or len(source) <= at:
                raise ValueError("reused or empty anchor")
            spans[ident] = dict(file=file, line=line, byteOffset=dict(start=at, end=len(source)))
        start = m.end()
    source.extend(marked[start:].encode())
    if stack or "«" in source.decode():
        raise ValueError("unclosed anchor")
    return {file: source.decode()}, spans


def _edge(formal, call, argument, index=0):
    return "parameter-argument", formal, call, argument, index


def _copy(read, definition, expression):
    return "copy", read, definition, expression


def _part(expression, index, kind="operand"):
    return kind, expression, index


def _path(terminal, *steps, kind="literal", target=None, literal="integer"):
    return terminal, steps, kind, target, literal


def _materialize(path, at):
    terminal, route, kind, target, literal = path
    steps = []
    for action, *args in route:
        if action == "parameter-argument":
            formal, call, arg, index = args
            step = dict(kind=action, formal=at[formal], call=at[call], argument=at[arg], index=index)
        elif action == "copy":
            read, name, expr = args
            step = dict(kind=action, read=at[read], definition=at[name], expression=at[expr])
        else:
            expr, index = args
            step = dict(kind=action, expression=at[expr], index=index)
        steps.append(step)
    end = dict(kind=kind, site=at[terminal])
    if kind == "literal":
        end["literalKind"] = literal
    if kind == "opaque-call":
        end["resolution"] = "bound" if target else "unresolved"
        if target:
            end["target"] = at[target]
    closed = kind == "literal" and all(s["kind"] != "operand" for s in steps)
    return dict(steps=steps, terminal=end, complete=closed)


def _item(lang, family, source, *routes, pick="f", indexed=True, unresolved=0, pressure=False):
    prefix = "// 画板计数\n" + ("package paper\n" if lang == "go" else "")
    files, at = _spans(lang, prefix + "\n".join(source) + "\n")
    paths = [_materialize(r, at) for r in routes]
    closed = bool(paths) and all(p["complete"] for p in paths) and not (unresolved or pressure)
    if not indexed and unresolved:
        raise ValueError("unresolved count without an index")
    return dict(lang=lang, family=family, sources=files, selection=at[pick], paths=paths,
                complete=closed, indexUsed=indexed, unresolvedSites=unresolved if indexed else None,
                truncated=pressure)


def _dev(lang):
    def fn(name, body, *args):
        return _fn(lang, name, args, body)
    def row(family, functions, *paths, **options):
        return _item(lang, family, functions, *paths, **options)
    ink = fn("ink", "return level;", "«f:level»")
    first = _edge("f", "k", "a")
    direct = _path("a", first)
    yield row("single", [ink, fn("tile", "return «k:ink(«a:12»)»;")], direct)
    yield row("repeated-site-values", [ink,
              fn("tile", "return «k:ink(«a:12»)» + «l:ink(«b:12»)»;"),
              fn("band", "return «m:ink(«d:((«v:7»))»)»;")],
              direct, _path("b", _edge("f", "l", "b")), _path("v", _edge("f", "m", "d")))
    yield row("second-slot-read", [fn("ink", "return «r:level»;", "base", "«f:level»"),
              fn("tile", "return «k:ink(13, «a:7»)»;")],
              _path("a", _edge("f", "k", "a", 1)), pick="r")
    yield row("local-origin", [ink, fn("tile", _local(lang, "«x:shade»", "«v:9»") +
              "return «k:ink(«a:shade»)»;")], _path("v", first, _copy("a", "x", "v")))
    yield row("last-write", [fn("tile", _local(lang, "shade", "18", mutable=True) +
              "«d:shade» = «v:5»; return «r:shade»;")],
              _path("v", _copy("r", "d", "v")), pick="r", indexed=False)
    yield row("maybe-replaced", [ink, fn("tile", _local(lang, "«x:shade»", "«v:7»", mutable=True) +
              _branch(lang, "light", "«y:shade» = «w:10»;") + "return «k:ink(«a:shade»)»;", "?light")],
              _path("v", first, _copy("a", "x", "v")), _path("w", first, _copy("a", "y", "w")))
    yield row("positional-transfer", [ink, fn("mix", _local(lang, "«x:shade»", "«v:right»") +
              "return «k:ink(«a:shade»)»;", "left", "«p:right»"),
              fn("tile", "return «l:mix(2, «b:6»)»;")],
              _path("b", first, _copy("a", "x", "v"), _edge("p", "l", "b", 1)))
    yield row("nested-sum", [ink, fn("tile", "return «k:ink(«a:«x:1» + («s:«y:2» + «z:6»»)»)»;")],
              _path("x", first, _part("a", 0)),
              _path("y", first, _part("a", 1), _part("s", 0)),
              _path("z", first, _part("a", 1), _part("s", 1)))
    yield row("no-caller", [ink], _path("f", kind="open-parameter"))
    yield row("opaque-bound", [ink, "«g:" + fn("shade", "return z;", "z") + "»",
              fn("tile", "return «k:ink(«a:shade(4)»)»;")],
              _path("a", first, kind="opaque-call", target="g"))
    yield row("opaque-missing", [ink, fn("tile", "return «k:ink(«a:shade(4)»)»;")],
              _path("a", first, kind="opaque-call"), unresolved=1)
    stop = "1" if lang == "c" else "true"
    yield row("recursion", [fn("ink", _branch(lang, "done", "return level;") +
              f"return «k:ink(«a:level», {stop})»;", "«f:level»", "?done")],
              _path("f", first, kind="cycle"))
    yield row("product", [ink, fn("tile", "return «k:ink(«a:3 * 4»)»;")],
              _path("a", first, kind="unknown"))
    yield row("parameter-kill", [fn("ink", "«d:level» = «v:9»; return «r:level»;", "!level"),
              fn("tile", "return ink(3);")], _path("v", _copy("r", "d", "v")), pick="r", indexed=False)
    yield row("not-a-read", [ink, fn("tile", "return «s:ink(8)»;")], pick="s", indexed=False)
    if lang in {"c", "cpp"}:
        yield row("choice", [ink, fn("tile", "return «k:ink(«a:bright ? «x:3» : «y:5»»)»;", "?bright")],
                  _path("x", first, _part("a", 0, "alternative")),
                  _path("y", first, _part("a", 1, "alternative")))
    functions = [ink, fn("tile", "return «k:ink(«a:8»)»;")]
    steps, name, param = [], "ink", "f"
    for i in range(7):
        call, actual = f"k{i}", f"v{i}"
        tail = i == 6
        value = "3" if tail else "n"
        link = f"return «{call}:{name}(«{actual}:{value}»)»;"
        steps.append(_edge(param, call, actual))
        name, param = f"step{i}", f"p{i}"
        functions.append(fn(name, link, *(() if tail else (f"«{param}:n»",))))
    yield row("seven-calls", functions, direct, _path("v6", *steps), pressure=True)


def _development():
    return [case for lang in LANG for case in _dev(lang)]


def inventory(holdout=None):
    if holdout is None:
        group, rows = "dev", _development()
    else:
        group, rows = "holdout", json.loads(Path(holdout).read_text(encoding="utf-8"))
    if _digest(rows) != DIGESTS[group]:
        raise ValueError("unexpected native route inventory")
    return dict(group=group, digest=DIGESTS[group], cases=len(rows), rows=rows,
                closed=sum(r["complete"] for r in rows), pressure=sum(r["truncated"] for r in rows),
                languages=dict(Counter(r["lang"] for r in rows)))


def _edge_token(caller, call, callee, formal, argument, index):
    return _json([caller, call, callee, formal, argument, index])


def _measurements(paths, edges=None):
    """Distinct reverse prefixes and edges, but leaf and route multiplicity matters."""
    data = {k: Counter() for k in ("routes", "leaves", "prefixes", "edges")}
    if edges is not None:
        for e in edges:
            token = _edge_token(e["callerFile"], e["callByteOffset"], e["calleeFile"],
                                e["parameterByteOffset"], e["argumentByteOffset"], e["parameterIndex"])
            data["edges"][token] = 1
    for p in paths:
        row = dict(steps=p["steps"], terminal=p["terminal"], complete=p["complete"])
        data["routes"][_json(row)] += 1
        data["leaves"][_json(p["terminal"])] += 1
        for i, s in enumerate(p["steps"]):
            data["prefixes"][_json(p["steps"][:i+1])] = 1
            if s["kind"] == "parameter-argument":
                call, formal, arg = s["call"], s["formal"], s["argument"]
                if arg["file"] != call["file"]:
                    raise ValueError("call and argument files disagree")
                token = _edge_token(call["file"], call["byteOffset"], formal["file"], formal["byteOffset"],
                                    arg["byteOffset"], s["index"])
                data["edges"][token] = 1
    return data


def _consistent(answer):
    reasons = answer.get("reasons")
    return (type(answer.get("complete")) is bool and type(reasons) is list
            and all(type(r) is str and r for r in reasons) and bool(reasons) != answer["complete"])


def _compare(expected, observed):
    return {name: dict(total=sum(truth.values()), hit=sum((truth & observed[name]).values()),
                       missed=sum((truth - observed[name]).values()), extra=sum((observed[name] - truth).values()))
            for name, truth in expected.items()}


def score(row, fact, *, legacy=False):
    """No inference from human-facing reason text. Incomplete leaves have their own labels."""
    expected = _measurements(row["paths"])
    if legacy:
        expected = {"edges": expected["edges"]}
    raw = fact if type(fact) is dict else {}
    correct_kind = ("parameter-callers", "snapshot-direct") if legacy else (
        "argument-sources", "snapshot-resolved-positional")
    shape = (raw.get("kind"), raw.get("scope")) == correct_kind and _consistent(raw)
    try:
        if legacy and type(raw.get("edges")) is list:
            observed = _measurements([], edges=raw["edges"])
        elif not legacy and type(raw.get("paths")) is list:
            paths = raw["paths"]
            shape = shape and all(type(p) is dict and _consistent(p) and type(p["steps"]) is list for p in paths)
            observed = _measurements(paths)
        else:
            raise ValueError("missing answer list")
    except (KeyError, TypeError, ValueError, AttributeError):
        observed, shape = _measurements([]), False
    stats = _compare(expected, observed)
    if fact is None:
        mark = "unaligned"
    elif not shape:
        mark = "malformed"
    elif legacy:
        mark = "edge-agreement" if observed["edges"] == expected["edges"] else "edge-difference"
    elif raw["complete"] and not row["complete"]:
        mark = "overclaim"
    elif raw["complete"] != row["complete"]:
        mark = "unresolved" if not raw["paths"] else "incomplete"
    elif (raw.get("indexUsed") is not row["indexUsed"] or "unresolvedSites" not in raw
          or _json(raw["unresolvedSites"]) != _json(row["unresolvedSites"])
          or raw.get("truncated") is not row["truncated"]):
        mark = "boundary"
    elif row["truncated"]:
        counts = stats["routes"]
        mark = "bounded" if counts["hit"] and counts["missed"] and not counts["extra"] else "wrong-limit"
    elif observed["routes"] != expected["routes"]:
        mark = "different" if raw["paths"] else "unresolved"
    else:
        mark = "closed" if row["complete"] else "open" if row["paths"] else "unsupported"
    return dict(mark=mark, **stats)


def _timing(values):
    data = sorted(values)
    n = len(data)
    return (dict(n=n, total=sum(data), p50=data[(n-1)//2], p95=data[(95*n-1)//100]) if n else dict(n=0))


def _ask(view, row, key):
    at = row["selection"]
    output = view.at(at["file"], **at["byteOffset"], facts=key)
    if any(output.get(k) != v for k, v in at.items()):
        return None
    return output["facts"][key]


def measure(data, key, *, baseline=False, reverse=False):
    import jstring
    from .public_python_bindings import engine_digest
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    if baseline and digest != BASELINE:
        raise ValueError("original snapshot required for the baseline")
    if (key not in FACTS or _digest(data["rows"]) != DIGESTS[data["group"]]
            or data["cases"] != len(data["rows"]) or data["digest"] != DIGESTS[data["group"]]):
        raise ValueError("unexpected query or input panel")
    counts, output, cold, warm, totals = Counter(), {}, [], [], {}
    for i in (reversed(range(data["cases"])) if reverse else range(data["cases"])):
        row, answer = data["rows"][i], None
        try:
            start = perf_counter_ns()
            view = jstring.Inspector(row["sources"])
            answer = _ask(view, row, key)
            cold.append(perf_counter_ns()-start)
            before = _digest(answer)
            start = perf_counter_ns()
            repeat = _ask(view, row, key)
            warm.append(perf_counter_ns()-start)
            marks = score(row, answer, legacy=key == "callers")
            if _digest(repeat) != before or _digest(answer) != before:
                marks["mark"] = "unstable"
        except Exception as exc:
            marks = score(row, None, legacy=key == "callers")
            marks["mark"] = "error-" + type(exc).__name__
        counts[marks["mark"]] += 1
        for metric, result in marks.items():
            if metric != "mark":
                totals.setdefault(metric, Counter()).update(result)
        output[i] = dict(index=i, lang=row["lang"], family=row["family"], scores=marks, answer=answer)
    if digest != engine_digest(root):
        raise ValueError("engine changed during measurement")
    ordered = [output[i] for i in range(data["cases"])]
    answers = [item["answer"] for item in ordered if isinstance(item["answer"], dict)]
    support = dict(aligned=len(answers), complete=sum(r.get("complete") is True for r in answers),
                   nonempty=sum(bool(r.get("edges" if key == "callers" else "paths")) for r in answers))
    return dict(group=data["group"], inventory=data["digest"], cases=len(ordered), engine=digest, facts=key,
                support=support,
                counts=dict(counts), totals=totals, digest=_digest(ordered), reverse=reverse,
                coldNs=_timing(cold), repeatNs=_timing(warm), responses=ordered)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", *FACTS))
    parser.add_argument("--holdout", type=Path, help="explicitly released inventory only")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inventory(args.holdout)
    if args.mode != "freeze":
        result = measure(result, args.mode, baseline=args.baseline, reverse=args.reverse)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(_json({k: v for k, v in result.items() if k not in {"rows", "responses"}}))


if __name__ == "__main__":
    main()
