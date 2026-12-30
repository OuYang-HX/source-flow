"""Hand-labelled drawing calls. Parse only. Do not execute any of the source."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns

from .public_python_bindings import engine_digest


BASELINE = "f4c55f744bb40656fd6e886ff854e8114518b01a63727bf8a10fbc10b3bf6f38"
FROZEN = "4e04b6be18a0930ac531b4237a3b61b6edb9861bb3c184901a1c6e20d43fb380"
FACT = "named_inputs"
_DEFAULT = (("width", True), ("height", True), ("ink", False))
_PAIR = ("width", "height")
_MARK = re.compile(r"«([^«»]+)»|‹([^‹›]+)›")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _span(start, end):
    return dict(start=start, end=end)


def _expected(names, keys, closed, unique, stage, sites, collapsed):
    """The author supplies each name after normalization and inner overwrites."""
    if names is None:
        return None
    if len(sites) != len(names):
        raise ValueError("wrong number of key marks")
    lookup = [s for s, _ in keys]
    indices = [lookup.index(s) if s in lookup else None for s in names]
    missing = [i for i, (s, required) in enumerate(keys) if required and s not in names]
    unsupported = [i for i, name in enumerate(names) if closed and name not in lookup]
    duplicates = [[i for i, name in enumerate(names) if name == key]
                  for key in dict.fromkeys(names) if names.count(key) > 1]
    blocked = stage in {"syntax", "expansion"}
    if stage != "object" and bool(duplicates) != blocked:
        raise ValueError("inconsistent Python keyword stage")
    effective = None if blocked else [i for i, name in enumerate(names) if name not in names[i+1:]]
    repeated = duplicates if unique else []
    status = "violated" if missing or unsupported or repeated else "satisfied"
    policy = dict(status=status, missing=missing, unsupported=unsupported,
                  duplicates=repeated, closed=closed, unique=unique)
    return dict(stage=stage, indices=indices, sites=sites, collapsed=collapsed, duplicates=duplicates,
                effective=effective, comparison=policy)


def _case(ext, family, arguments, names=None, *, keys=_DEFAULT, closed=True, unique=True, stage=None,
          formals=None, caller=None, function="frame", before="", bad_anchor=None):
    """Marks refer to exact key tokens. Single angle marks denote inner overwrites."""
    py = ext == "py"
    formals = formals or ("**paint" if py else "paint" if ext == "js" else "paint: object")
    caller = caller or ("width,height,extras" if py or ext == "js" else "width:number,height:number,extras:object")
    if py:
        header = f"# 画布\ndef frame({formals}):\n    pass\n{before}def sample({caller}):\n    return "
    else:
        header = f"// 画布\nfunction frame({formals}) {{}}\n{before}function sample({caller}) {{ return "
    base = header.encode()
    target = base.index(b"frame")
    param = base.index(b"paint")
    selection = len(base)
    sites, collapsed = [], []
    argtext, offset = "", 0
    for mark in _MARK.finditer(arguments):
        argtext += arguments[offset:mark.start()]
        start = len((header + function + "(" + argtext).encode())
        name = mark[1] or mark[2]
        (sites if mark[1] else collapsed).append(_span(start, start + len(name.encode())))
        argtext += name
        offset = mark.end()
    argtext += arguments[offset:]
    if any(c in argtext for c in "«»‹›"):
        raise ValueError("invalid mark")
    code = f"{header}{function}({argtext})"
    selected = _span(selection, len(code.encode()))
    if bad_anchor == "target":
        target = selection
    if bad_anchor == "parameter":
        param = base.index(b"width")
    contract = dict(target=_span(target, target+5), parameter=_span(param, param+5),
                    keys=[dict(name=s, required=r) for s, r in keys], closed=closed, unique=unique)
    stage = stage or ("binding" if py else "object")
    expected = _expected(names, keys, closed, unique, stage, sites, collapsed)
    return dict(file="canvas."+ext, family=family, source=code+("\n" if py else "; }\n"),
                selection=selected, contract=contract, expected=expected)


def _cases():
    def py(*args, **kwargs):
        return _case("py", *args, **kwargs)
    yield py("required", "«width»=1, «height»=2,", _PAIR)
    yield py("optional", "«ink»=None, «height»=0, «width»=False", ("ink", "height", "width"))
    yield py("empty", "", ())
    yield py("one-missing", "«width»=3", ("width",))
    yield py("closed-name", "«width»=3, «height»=2, «border»=0", (*_PAIR, "border"))
    yield py("open-name", "«width»=3, «height»=2, «border»=0", (*_PAIR, "border"), closed=False)
    yield py("keyword-repeat", "«width»=1, «height»=2, «width»=3", (*_PAIR, "width"), stage="syntax")
    yield py("mapping", "**{«'height'»: 1, «'width'»: 2}", ("height", "width"))
    yield py("inside-only", "**{‹'width'›: 2, «'height'»: 1, «'width'»: 4}", ("height", "width"))
    yield py("mixed", "«width»=1, **{«'height'»: 2}", _PAIR)
    yield py("across", "**{«'width'»: 2}, «width»=3, «height»=1", ("width", *_PAIR), stage="expansion")
    yield py("across-two", "**{‹'height'›: 0, «'height'»: 2}, **{«'height'»: 3, «'tone'»: 1}",
             ("height", "height", "tone"), stage="expansion")
    yield py("priority", "«width»=1, **{«'height'»: 3}, «width»=2, «height»=1",
             _PAIR*2, stage="syntax")
    yield py("policy-independent", "«height»=3, **{«'height'»: 0}, «width»=1",
             ("height", "height", "width"), stage="expansion", unique=False)
    yield py("literal-key", "**{«'pen-size'»: 1, «''»: None}", ("pen-size", ""),
             keys=(("pen-size", True), ("", False)))
    yield py("nfkc", "«Ｋ»=1, **{«'Ｋ'»: 2}", ("K", "Ｋ"), keys=(("K", True),))
    yield py("nfkc-repeat", "«Ｋ»=1, «K»=2", ("K", "K"), keys=(("K", True),), stage="syntax")
    yield py("typed", "«width»=width, **({«'height'»: height})", _PAIR, formals="**paint: int")
    yield py("comments", "«height»=2, # 边\n        «width»=1", ("height", "width"))
    yield py("empty-contract", "«ink»=1", ("ink",), keys=())
    yield py("cap", ", ".join(f"«line{i}»={i}" for i in range(64)),
             tuple(f"line{i}" for i in range(64)), keys=tuple((f"line{i}", True) for i in range(32)))
    for family, args in (
        ("open-mapping", "width=2, **extras"), ("dynamic-key", "**{width: 2}"),
        ("escaped-key", r"**{'\x77idth': 3}"), ("non-string", "**{1: 2}"),
        ("inner-unpack", "**{**{'width': 3}}"), ("positional", "3, height=2"),
        ("dynamic-iterable", "*extras"), ("over-cap", ", ".join(f"line{i}={i}" for i in range(65))),
    ):
        yield py(family, args)
    yield py("ordinary-formals", "width=1,height=2", formals="width, **paint")
    yield py("shadow", "width=1", caller="frame, height")
    yield py("duplicate-declaration", "width=1", before="def frame(**paint):\n    pass\n")
    yield py("anchor-target", "width=1", bad_anchor="target")
    yield py("anchor-param", "width=1", bad_anchor="parameter")
    yield py("foreign", "width=1", function="render")
    yield py("method", "width=1", function="extras.frame")

    for ext in ("js", "ts", "tsx"):
        def web(*args, **kwargs):
            return _case(ext, *args, **kwargs)
        yield web("required", "{«width»: 4, «height»: 7,}", _PAIR)
        yield web("shorthand", "{«height», «width», «ink»: null}", ("height", "width", "ink"))
        yield web("empty", "{}", ())
        yield web("one-missing", "{«height»: 4}", ("height",))
        yield web("closed-name", "{«width»: 3, «height»: 2, «edge»: 1}", (*_PAIR, "edge"))
        yield web("open-name", "{«width»: 3, «height»: 2, «edge»: 1}", (*_PAIR, "edge"), closed=False)
        yield web("repeat", "{«width»: 2, «'width'»: 3, «height»: 1}", ("width", *_PAIR))
        yield web("repeat-allowed", "{«width»: 2, «'width'»: 3, «height»: 1}", ("width", *_PAIR), unique=False)
        yield web("combined", "{«height»: 1, «tone»: 3, «'tone'»: 4}", ("height", "tone", "tone"))
        yield web("undefined-present", "{«width»: undefined, «height»: null}", _PAIR)
        yield web("nested", "{«ink»: {width: 1, height: 3}, «width»: 2}", ("ink", "width"))
        yield web("computed-text", "{[«'width'»]: 4, «height»: 2}", _PAIR)
        yield web("numeric", "{«2»: 4, [«'2'»]: 3, «'02'»: 0}", ("2", "2", "02"), keys=(("2", True),))
        yield web("literal-key", "{«'pen-size'»: 1, «''»: 2}", ("pen-size", ""),
                  keys=(("pen-size", True), ("", False)))
        yield web("no-fold", "{«Ｋ»: 1, «K»: 2}", ("Ｋ", "K"), keys=(("K", True),))
        yield web("unicode", "({«高度»: 7, /*笔*/ «'宽度'»: 8})", ("高度", "宽度"),
                  keys=(("宽度", True), ("高度", False)))
        yield web("spread", "{...{«height»: 3}, «width»: 1}", ("height", "width"))
        yield web("inside-only", "{...{‹width›: 2, «height»: 1, «width»: 4}}", ("height", "width"))
        yield web("across", "{...{«height»: 1}, ...{«width»: 2, «height»: 3}}", ("height", *_PAIR))
        yield web("two-layers", "{...{...{‹height›: 2}, «height»: 3}, «height»: 4, «width»: 5}",
                  ("height", "height", "width"))
        yield web("empty-spread", "{...{}, «width», «height»}", _PAIR)
        yield web("index", "{height: 2}, {«width»: 1}", ("width",),
                  formals="base, paint" if ext == "js" else "base: object, paint: object")
        yield web("two-groups", "{«height»: 1, «width»: 2, «height»: 3, «width»: 4}",
                  ("height", "width")*2)
        yield web("cap", "{" + ", ".join(f"«line{i}»: {i}" for i in range(64)) + "}",
                  tuple(f"line{i}" for i in range(64)), keys=tuple((f"line{i}", True) for i in range(32)))
        for family, args in (
            ("absent", ""), ("identifier", "extras"), ("computed", "{[width]: 1}"),
            ("open-spread", "{width: 3, ...extras}"), ("positional-spread", "...[{}]"),
            ("method", "{ink() {}}"), ("getter", "{get ink() {return 3;}}"),
            ("special", "{'__proto__': null}"), ("escaped-key", r"{'\x77idth': 2}"),
            ("decimal", "{1.5: 2}"), ("array", "[{width: 1}]"),
            ("depth", "{..."*7 + "{}" + "}"*7),
            ("over-cap", "{" + ", ".join(f"line{i}: {i}" for i in range(65)) + "}"),
        ):
            yield web(family, args)
        yield web("optional-call", "{}", function="frame?.")
        yield web("foreign", "{}", function="render")
        yield web("anchor-target", "{}", bad_anchor="target")
        yield web("anchor-param", "{}", bad_anchor="parameter")
        yield web("shadow", "{}", caller="frame" if ext == "js" else "frame: object")
        yield web("rest", "{}", formals="...paint" if ext == "js" else "...paint: object[]")
        yield web("default", "{}", formals="paint={}" if ext == "js" else "paint: object={}")


def inventory():
    rows = list(_cases())
    digest = _digest(rows)
    if digest != FROZEN:
        raise ValueError("changed drawing exercise inventory")
    buckets = Counter()
    for row in rows:
        label = row["expected"]
        ext = row["file"].split(".")[-1]
        buckets[ext + "-" + (label["comparison"]["status"] if label else "unknown")] += 1
    return dict(cases=len(rows), labels=dict(buckets), digest=digest, rows=rows)


def _request(view, row):
    from jstring.named_inputs import NamedInputContract
    file, spec = row["file"], row["contract"]
    ev = view.evaluator
    return NamedInputContract(file, ev.exact_node(file, **row["selection"]),
                              ev.exact_node(file, **spec["target"]), ev.exact_node(file, **spec["parameter"]),
                              tuple((k["name"], k["required"]) for k in spec["keys"]), spec["closed"], spec["unique"])


def _ask(view, row, mode):
    file, selection = row["file"], row["selection"]
    if mode == "module":
        from jstring.named_inputs import describe
        from jstring.structure import enclosing
        request = _request(view, row)
        if not request.node:
            return None
        unit = view._unit(enclosing(request.node), view.evaluator.language_of(file))
        return describe(view._ensure_flow(), file, request.node, unit, contract=request)
    if mode == "baseline":
        key = "call_binding" if file.endswith(".py") else "argument_slots"
        answer = view.at(file, **selection, facts=key)
    else:
        key = FACT
        answer = view.assess(file, **selection, fact=key, contract=row["contract"])
    if answer.get("byteOffset") != selection or answer.get("file") != file:
        return None
    return answer["facts"][key]


def _base(row, answer):
    if not isinstance(answer, dict):
        return "unaligned"
    if not answer.get("complete"):
        return "unresolved"
    expected = row["expected"]
    if not expected:
        return "other-scope"
    if row["file"].endswith(".py"):
        sites = sorted((a["key"]["byteOffset"] for a in answer["arguments"]), key=lambda p: p["start"])
        return ("same-stage-and-sites" if answer.get("stage") == expected["stage"]
                and answer.get("replaced") == len(expected["collapsed"]) and sites == expected["sites"]
                else "different-stage-or-sites")
    return "positional-only"


def _grade(row, answer):
    label = row["expected"]
    if not isinstance(answer, dict):
        return "unaligned"
    if (answer.get("kind") != "named-inputs" or type(answer.get("complete")) is not bool
            or type(answer.get("reasons")) is not list or bool(answer["reasons"]) == answer["complete"]):
        return "shape"
    if not answer["complete"]:
        if (answer.get("comparison") is not None or answer.get("effective") is not None
                or answer.get("stage") != "unknown" or any(answer.get(k) for k in ("entries", "collapsed", "duplicates"))):
            return "residual"
        return "withheld" if label is None else "missed"
    if label is None:
        return "overclaim"
    def exact(site, where):
        return (isinstance(site, dict) and site.get("file") == row["file"] and site.get("byteOffset") == where
                and site.get("line") == row["source"].encode()[:where["start"]].count(b"\n") + 1)
    spec = row["contract"]
    if (not answer.get("assumptions") or not exact(answer.get("call"), row["selection"])
            or any(not exact(answer.get(k), spec[k]) for k in ("target", "parameter"))):
        return "evidence"
    for key in ("stage", "duplicates", "effective", "comparison"):
        if key not in answer or _digest(answer[key]) != _digest(label[key]):
            return "wrong-" + key
    collapsed = answer.get("collapsed")
    if (not isinstance(collapsed, list) or len(collapsed) != len(label["collapsed"])
            or any(not exact(a, b) for a, b in zip(collapsed, label["collapsed"]))):
        return "collapsed"
    entries = answer.get("entries")
    if not isinstance(entries, list) or len(entries) != len(label["sites"]):
        return "count"
    for i, (entry, site) in enumerate(zip(entries, label["sites"])):
        value = entry.get("value", {}).get("byteOffset", {})
        if (entry.get("index") != i or _digest(entry.get("keyIndex", -1)) != _digest(label["indices"][i])
                or not exact(entry.get("key"), site) or not value
                or not row["selection"]["start"] < value["start"] < value["end"] < row["selection"]["end"]
                or not exact(entry["value"], value)):
            return "entry"
    return label["comparison"]["status"]


def _time(ns):
    values = sorted(ns)
    n = len(values)
    return (dict(n=n, total=sum(values), p50=values[(n-1)//2], p95=values[(95*n-1)//100])
            if n else dict(n=0))


def run(rows, mode, reverse=False):
    import jstring
    engine = Path(jstring.__file__).parent
    digest = engine_digest(engine)
    if mode == "baseline" and digest != BASELINE:
        raise ValueError("expected the original positional and keyword baseline")
    results, cold, warm, grades = {}, [], [], Counter()
    for i in (reversed(range(len(rows))) if reverse else range(len(rows))):
        row, answer = rows[i], None
        try:
            start = perf_counter_ns()
            view = jstring.Inspector({row["file"]: row["source"]})
            answer = _ask(view, row, mode)
            cold.append(perf_counter_ns()-start)
            before = _digest(answer)
            start = perf_counter_ns()
            again = _ask(view, row, mode)
            warm.append(perf_counter_ns()-start)
            if _digest(answer) != before or _digest(again) != before:
                raise ValueError("unstable answer")
            mark = (_base if mode == "baseline" else _grade)(row, answer)
        except Exception as exc:
            mark = "error-" + type(exc).__name__
        ext = row["file"].split(".")[-1]
        grades[ext + "-" + mark] += 1
        results[i] = dict(index=i, family=row["family"], file=row["file"], grade=mark, answer=answer)
    if engine_digest(engine) != digest:
        raise ValueError("engine changed while measuring")
    answers = [results[i] for i in range(len(rows))]
    return dict(engine=digest, inventory=FROZEN, mode=mode, reverse=reverse, cases=len(rows),
                digest=_digest(answers), coldNs=_time(cold), repeatNs=_time(warm), counts=dict(grades), answers=answers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "module", "public"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    data = inventory()
    if args.mode != "freeze":
        data = run(data["rows"], args.mode, args.reverse)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in data.items() if k not in {"answers", "rows"}}, sort_keys=True))


if __name__ == "__main__":
    main()
