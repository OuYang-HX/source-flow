"""Exact arithmetic on classroom formulas, independent of Java parsing.

Angle markers provide the expected UTF-8 anchors. Only the registered Python
formulas below run. No Java text is ever imported, compiled, or executed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from time import perf_counter_ns


INPUTS = "e9bcbfd1da7e3bb630c52610ed04975537a1506d54174b0fb87f56985d4e202a"
LABELS = "4847a40959e6badfcaf4d8832a13154990b41076935746b37ea996e7ec48cc01"
BASE = "fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f"
_FILE = "Layout.java"
_LO, _HI = -2147483648, 2147483647
_ASSUMPTIONS = ["Java SE 21 primitive integer semantics", "ordinary calls to isolated static methods",
                "full Cartesian product of the supplied closed intervals"]
_ONE = (((-3, 3),), ((125, 130),), ((-130, -126),), ((32765, 32769),), ((65533, 65537),),
        ((_HI - 2, _HI),), ((_LO, _LO + 2),))
_TWO = (((-2, 2), (-2, 2)), ((125, 129), (-1, 1)), ((32765, 32769), (1, 3)),
        ((_LO, _LO + 1), (-2, 1)), ((_HI - 1, _HI), (0, 2)), ((_HI - 1, _HI), (_HI - 1, _HI)))


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _source(text):
    """Remove independent location marks, keeping nested expression extents."""
    source = bytearray()
    spans, pending, i = {}, [], 0
    for match in re.finditer(r"«([a-z0-9]+)\||»", text):
        source.extend(text[i:match.start()].encode())
        if match[1]:
            pending.append((match[1], len(source)))
        else:
            key, start = pending.pop()
            _require(key not in spans, "duplicate marker")
            spans[key] = dict(file=_FILE, line=1 + source.count(b"\n", 0, start),
                              byteOffset=dict(start=start, end=len(source)))
        i = match.end()
    source.extend(text[i:].encode())
    _require(not pending and "«" not in source.decode(), "unclosed marker")
    return source.decode(), spans


def _render(names, body, helpers=""):
    params = ", ".join("int «" + name + "|" + name + "»" for name in names)
    return _source("// 网格\nclass Layout {\n  «main|static int arrange(" + params + ") {\n    "
                   + body + "\n  }»\n" + helpers + "}\n")


def _number(value):
    return str(value) if abs(value) >= 9007199254740992 else value


def _extent(items):
    return dict(lower=_number(min(items)), upper=_number(max(items))) if items else None


def _wrap(value, bits, signed=True):
    low = value & ((1 << bits) - 1)
    return low - (1 << bits) if signed and low & (1 << (bits - 1)) else low


class _Oracle:
    """Aggregate mathematical observations of the separately written formulas."""
    def __init__(self, spans, kinds):
        self.spans, self.kinds = spans, kinds
        self.seen = {key: [] for key in kinds}

    def __call__(self, key, raw):
        op = self.kinds[key]
        if op in {"+", "-", "*"}:
            result = _wrap(raw, 32)
        elif op in {"byte", "short", "char"}:
            result = _wrap(raw, 8 if op == "byte" else 16, op != "char")
        else:
            result = raw
        self.seen[key].append((raw, result))
        return result

    def sites(self):
        result = []
        for key, op in self.kinds.items():
            hits = self.seen[key]
            row = dict(**self.spans[key], visits=len(hits))
            if op in {"<", "<=", ">", ">=", "==", "!="}:
                positive = sum(v for _, v in hits)
                row.update(kind="branch", op=op, true=positive, false=len(hits) - positive)
            else:
                row["result"] = _extent([v for _, v in hits])
                if op == "return":
                    row.update(kind="return", op=None)
                elif op.startswith("call-"):
                    row.update(kind="call", op=None, target=self.spans[op[5:]])
                else:
                    changed = sum(m != v for m, v in hits)
                    preservation = ("unreachable" if not hits else "all" if not changed else
                                    "none" if changed == len(hits) else "some")
                    row.update(kind="arithmetic" if op in {"+", "-", "*"} else "cast", op=op,
                               math=_extent([m for m, _ in hits]), changed=changed, preservation=preservation)
            result.append(row)
        return sorted(result, key=lambda x: (x["byteOffset"]["start"], x["byteOffset"]["end"]))


_TWICE = "  private static int «h|twice»(int step) { «hr|return «hm|step * 2»;» }\n"
_OFFSET = "  static int «g|offset»(int size) { «gr|return «ga|size + 1»;» }\n"


def _twice(mark, n):
    return mark("hr", mark("hm", 2 * n))


def _offset(mark, n):
    return mark("gr", mark("ga", n + 1))


def _choose(mark, a, b):
    if mark("gt", a >= b):
        return mark("gr", mark("ga", a - b))
    return mark("gs", mark("gb", b - a))


def _pack(mark, a, b):
    n = mark("u", _twice(mark, a))
    k = mark("v", _offset(mark, b))
    return mark("pr", mark("n", mark("sum", n + k)))


def _plans():
    yield "", "«r|return «call|offset(7)»;»", _OFFSET, dict(
        r="return", call="call-g", gr="return", ga="+"), lambda m: m("r", m("call", _offset(m, 7)))
    yield "x", "«r|return x;»", "", dict(r="return"), lambda m, x: m("r", x)
    yield "x", "«r|return «a|x - x»;»", "", dict(r="return", a="-"), lambda m, x: m("r", m("a", 0))
    yield "x", "«r|return «a|x * x»;»", "", dict(r="return", a="*"), lambda m, x: m("r", m("a", x ** 2))
    yield "x", "int inset = «a|x + 5»;\n    «r|return «b|inset - x»;»", "", dict(
        a="+", b="-", r="return"), lambda m, x: m("r", m("b", m("a", x + 5) - x))
    yield "x", "if («q|x < 0») { «r|return «a|0 - x»;» }\n    «s|return «b|x * 2»;»", "", dict(
        q="<", r="return", a="-", s="return", b="*"), lambda m, x: (
            m("r", m("a", -x)) if m("q", x < 0) else m("s", m("b", 2 * x)))
    for cast in ("byte", "short", "char"):
        yield "x", f"«r|return «c|({cast}) «t|offset(x)»»;»", _OFFSET, dict(
            r="return", c=cast, t="call-g", gr="return", ga="+"), lambda m, x: (
                m("r", m("c", m("t", _offset(m, x)))))
    yield "x", "«r|return «outer|offset(«inner|offset(x)»)»;»", _OFFSET, dict(
        r="return", outer="call-g", inner="call-g", gr="return", ga="+"), lambda m, x: (
            m("r", m("outer", _offset(m, m("inner", _offset(m, x))))))
    yield "x", "«r|return «a|«p|twice(x)» + «q|twice(x)»»;»", _TWICE, dict(
        r="return", a="+", p="call-h", q="call-h", hr="return", hm="*"), lambda m, x: (
            m("r", m("a", m("p", _twice(m, x)) + m("q", _twice(m, x)))))
    yield "x", "if («q|x != x») { «r|return «u|offset(x)»;» }\n    «s|return -2;»", _OFFSET, dict(
        q="!=", r="return", u="call-g", s="return", gr="return", ga="+"), lambda m, x: (
            m("r", m("u", _offset(m, x))) if m("q", False) else m("s", -2))
    yield "xy", "«r|return «a|«p|twice(x)» - «q|twice(y)»»;»", _TWICE, dict(
        r="return", a="-", p="call-h", q="call-h", hr="return", hm="*"), lambda m, x, y: (
            m("r", m("a", m("p", _twice(m, x)) - m("q", _twice(m, y)))))
    yield "xy", "«r|return «a|«n|(short)(«p|x * y»)» - y»;»", "", dict(
        r="return", a="-", n="short", p="*"), lambda m, x, y: m("r", m("a", m("n", m("p", x * y)) - y))
    yield "xy", "if («q|«a|x + y» < x») { «r|return y;» } else { «s|return x;» }", "", dict(
        q="<", a="+", r="return", s="return"), lambda m, x, y: (
            m("r", y) if m("q", m("a", x + y) < x) else m("s", x))
    choose = ("  static int «g|distance»(int a, int b) {\n    if («gt|a >= b») { «gr|return «ga|a - b»;» }\n"
              "    «gs|return «gb|b - a»;»\n  }\n")
    yield "xy", "«r|return «pick|distance(y, x)»;»", choose, dict(
        r="return", pick="call-g", gt=">=", gr="return", ga="-", gs="return", gb="-"), lambda m, x, y: (
            m("r", m("pick", _choose(m, y, x))))
    pack = ("  static int «p|pair»(int a, int b) {\n    int w = «u|twice(a)»;\n"
            "    «pr|return «n|(byte)(«sum|w + «v|offset(b)»»)»;»\n  }\n")
    yield "xy", "«r|return «pick|pair(x, y)»;»", pack + _TWICE + _OFFSET, dict(
        r="return", pick="call-p", u="call-h", v="call-g", pr="return", n="byte", sum="+",
        hr="return", hm="*", gr="return", ga="+"), lambda m, x, y: m("r", m("pick", _pack(m, x, y)))
    yield "xy", "if («q|«a|(char)x» == y») «r|return 1;»\n    «s|return 0;»", "", dict(
        q="==", a="char", r="return", s="return"), lambda m, x, y: (
            m("r", 1) if m("q", m("a", x) == y) else m("s", 0))
    yield "xyzw", "«r|return «a|(«b|x - y») * («c|z + w»)»;»", "", dict(
        r="return", a="*", b="-", c="+"), lambda m, x, y, z, w: (
            m("r", m("a", m("b", x - y) * m("c", z + w))))


def _modeled():
    domains = {0: ((),), 1: _ONE, 2: _TWO,
               4: (((-1, 2), (1, 4), (0, 3), (0, 1)), ((_LO, _LO + 1), (1, 2), (4, 6), (-2, 1)))}
    for names, body, helpers, kinds, formula in _plans():
        source, spans = _render(names, body, helpers)
        for intervals in domains[len(names)]:
            oracle, results, probes = _Oracle(spans, kinds), [], []
            for args in product(*(range(lo, hi + 1) for lo, hi in intervals)):
                results.append(formula(oracle, *args))
                probes.append("arrange(" + ", ".join(str(x) for x in args) + ")")
            _require(len(results) == len(set(probes)) and 1 <= len(results) <= 128, "invalid domain")
            query = dict(file=_FILE, source=source, target=spans["main"]["byteOffset"], policy="ordinary",
                         intervals=[list(pair) for pair in intervals], probes=probes)
            label = dict(**spans["main"], inputs=len(results), values=sorted(set(results)), results=results,
                         parameters=[spans[name] for name in names], sites=oracle.sites(), assumptions=_ASSUMPTIONS)
            yield query, label


def _controls():
    def case(body="return x;", helpers="", params="x", intervals=((0, 1),), policy="ordinary"):
        text, sites = _render(params, body, helpers)
        return dict(file=_FILE, source=text, target=sites["main"]["byteOffset"],
                    intervals=[list(p) for p in intervals], policy=policy)

    for policy in ("absent", "mapping", "wrong-file", "stale", "list", "list-row", "different-site"):
        yield case(policy=policy), "contract"
    for invalid in ((), ((0, 1), (2, 3)), ((),), ((0,),), ((1, 0),), ((True, 2),), ((0, 1.0),),
                    ((_LO - 1, 0),), ((0, _HI + 1),)):
        yield case(intervals=invalid), "bounds"
    yield case(intervals=((0, 128),)), "product"
    yield case(params="xy", intervals=((0, 11), (0, 10))), "product"
    yield case(params="xyzwk", intervals=((0, 0),) * 5), "parameter-limit"
    for body, reason in (
        ("return square(x);", "unknown-call"),
        ("if (x < x) return square(x); return x;", "unvisited-call"),
        ("return (x < 1) ? x : 1;", "choice"),
        ("while (x < 3) { x = x + 1; } return x;", "loop"),
        ("return x / 2;", "division"),
        ("return x << 1;", "shift"),
        ("return (int)(x + 1L);", "long"),
        ("return (int)(x + 0.5);", "floating"),
        ("return 2147483648;", "oversize-literal"),
        ("return (int)x;", "other-cast"),
        ("return x++;", "update"),
        ("x = x + 2; return x;", "write"),
        ("int u; return u;", "unassigned"),
        ("int width = width + x; return width;", "self-reference"),
        ("if (x > 0) { int x = 2; return x; } return 1;", "shadow"),
        ("if (x > 0) return x;", "open-exit"),
        ("return arrange(x);", "recursive"),
    ):
        yield case(body), reason
    for body, helper, reason in (
        ("return twice(x);", _TWICE + "  static int twice(int a, int b) {return a;}\n", "overload"),
        ("return twice();", _TWICE, "wrong-arity"),
        ("return twice(x);", "  int twice(int x){return x;}\n", "instance"),
        ("return twice(x);", "  static int twice(long x){return 1;}\n", "other-parameter"),
        ("return twice(x);", "  static int twice(int x){return arrange(x);}\n", "mutual-recursion"),
        ("return x + grid;", "  static int grid = 1;\n", "field"),
        ("return Layout.twice(x);", _TWICE, "qualified"),
        ("int twice = x; return twice(x);", _TWICE, "shadow-call"),
        ("return twice(x);", "  static int twice(int x){return absent(x);}\n", "nested-unknown"),
    ):
        yield case(body, helper), reason
    yield case("if (x < 0) return x; " * 17 + "return 1;"), "branch-limit"
    yield case("return " + " + ".join(["twice(x)"] * 25) + ";", _TWICE), "call-site-limit"
    yield case(" " * 33000 + "return x;"), "file-limit"
    for depth, repeat, hi, reason in ((7, False, 0, "depth-limit"), (4, False, 127, "state-limit"),
                                       (6, True, 0, "trace-limit"), (5, True, 80, "visit-limit")):
        helpers = ""
        for i in range(depth):
            piece = f"step{i + 1}(x)" if i + 1 < depth else "x"
            if repeat and piece != "x":
                piece += " + " + piece
            helpers += f"  static int step{i}(int x) {{return {piece};}}\n"
        body = "return step0(x)" + (" + step0(x)" if repeat else "") + ";"
        yield case(body, helpers, intervals=((0, hi),)), reason
    query = case()
    start = query["source"].encode().index(b"arrange")
    yield dict(query, target=dict(start=start, end=start + 7)), "partial-site"


def freeze():
    pairs = list(_modeled())
    for query, why in _controls():
        span = query["target"]
        line = 1 + query["source"].encode().count(b"\n", 0, span["start"])
        pairs.append((query, dict(boundary=why, file=_FILE, line=line, byteOffset=span)))
    _require(len({digest(x) for x, _ in pairs}) == len(pairs), "duplicate query")
    inputs, labels = [], []
    for i, (q, y) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=i, **q))
        labels.append(dict(id=i, **y))
    return inputs, labels


def summary(inputs, labels):
    modeled = [x for x in labels if "values" in x]
    sites = [site for y in modeled for site in y["sites"]]
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(labels), modeled=len(modeled),
                sources=len({x["source"] for x in inputs}), combinations=sum(y["inputs"] for y in modeled),
                visits=sum(s["visits"] for s in sites), kinds=Counter(x["kind"] for x in sites),
                preservation=Counter(s["preservation"] for s in sites if "preservation" in s),
                changes=sum(s.get("changed", 0) for s in sites))


def engine_digest():
    root = Path(__file__).resolve().parents[2] / "jstring"
    result = sha256()
    for path in sorted(root.rglob("*.py")):
        content = sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        result.update(encode([path.relative_to(root).as_posix(), content]))
    return result.hexdigest()


def _reference(query):
    """An external comparison via a separate constant caller for each permitted tuple."""
    from jstring import Inspector

    if "probes" not in query:
        return dict(missing="outside-comparison")
    file = query["file"]
    prefix = query["source"].removesuffix("}\n") + "  static int sample() { return "
    begin = len(prefix.encode())
    answers, times = [], []
    for expression in query["probes"]:
        try:
            view = Inspector({file: prefix + expression + "; }\n}\n"})
            start = perf_counter_ns()
            fact = view.at(file, begin, begin + len(expression.encode()), facts="state")["facts"]["state"]
            times.append(perf_counter_ns() - start)
            answers.append(fact)
        except Exception as exc:
            answers.append(dict(error=type(exc).__name__))
    return dict(answers=answers, times=times)


def _candidate(query):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.int_summaries import IntSummaryContract, describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file, policy = query["file"], query["policy"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    node = ev.exact_node(file, **query["target"])
    if node is None:
        return dict(missing="parse-gap" if ev.root_of(file) is None else "no-exact-node")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    intervals = tuple(map(tuple, query["intervals"]))
    if policy == "list":
        intervals = list(intervals)
    if policy == "list-row":
        intervals = tuple(query["intervals"])
    anchor = node
    if policy == "stale":
        anchor = Inspector(snapshot).evaluator.exact_node(file, **query["target"])
    if policy == "different-site":
        anchor = node.child_by_field_name("name")
    req = IntSummaryContract("Other.java" if policy == "wrong-file" else file, anchor, intervals)
    if policy == "absent":
        req = None
    if policy == "mapping":
        req = {"intervals": query["intervals"]}
    start = perf_counter_ns()
    fact = describe(flow, file, node, unit, contract=req)
    row = dict(times=[perf_counter_ns() - start], fact=json.loads(encode(fact)))
    try:
        row["repeat"] = json.loads(encode(describe(flow, file, node, unit, contract=req)))
    except Exception as exc:
        row["repeatError"] = type(exc).__name__
    return row


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input mismatch")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline mismatch")
    start = perf_counter_ns()
    rows, times = [], []
    for q in inputs:
        try:
            row = _reference(q) if baseline else _candidate(q)
        except Exception as exc:
            row = dict(error=type(exc).__name__)
        times.extend(row.pop("times", []))
        rows.append(dict(id=q["id"], **row))
    return (dict(rows=rows, inputs=INPUTS, engine=engine, baseline=baseline),
            dict(wallNs=perf_counter_ns() - start, calls=len(times), firstNs=sum(times)))


def _old(label, row, tuples):
    if "boundary" in label:
        return "outside-comparison"
    answers = row["answers"]
    if len(answers) != len(label["results"]):
        return "missing-caller"
    observed = []
    for expected, fact in zip(label["results"], answers):
        if "error" in fact:
            outcome = "exception"
        elif not (fact.get("complete") is True and fact.get("kind") == "integer"
                  and type(fact.get("value")) is int):
            outcome = "unresolved"
        else:
            outcome = "correct" if expected == fact["value"] else "wrong-value"
        observed.append(outcome)
        tuples[outcome] += 1
    return next((tag for tag in ("wrong-value", "exception", "unresolved") if tag in observed), "correct")


def _check(label, row):
    fact = row["fact"]
    if encode(fact) != encode(row.get("repeat")):
        return "unstable"
    if fact["kind"] != "int-summaries":
        return "schema"
    if any(encode(fact[k]) != encode(label[k]) for k in ("byteOffset", "line")):
        return "wrong-selection"
    if fact["complete"] is False:
        clear = (fact["status"] == "unknown" and fact["inputs"] is None
                 and fact["values"] == fact["sites"] == fact["assumptions"] == fact["parameters"] == []
                 and type(fact["reasons"]) is list and fact["reasons"]
                 and all(type(s) is str and s for s in fact["reasons"]))
        if not clear:
            return "malformed-unknown"
        return "correct" if "boundary" in label else "unresolved"
    if "boundary" in label:
        return "overclaim"
    if fact["complete"] is not True or fact["status"] != "exact" or fact["reasons"] != []:
        return "schema"
    for key in ("inputs", "parameters", "assumptions", "values", "sites"):
        if encode(fact[key]) != encode(label[key]):
            return "wrong-" + key
    return "correct"


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows, old = predictions["rows"], predictions["baseline"]
    _require([r["id"] for r in rows] == [y["id"] for y in labels], "row mismatch")
    counts, known, tuples, groups, misses = Counter(), Counter(), Counter(), Counter(), []
    for label, row in zip(labels, rows):
        try:
            if old:
                outcome = _old(label, row, tuples)
            elif "fact" not in row:
                outcome = row.get("missing", "exception")
            else:
                outcome = _check(label, row)
        except (KeyError, ValueError, TypeError, IndexError):
            outcome = "schema"
        counts[outcome] += 1
        if "boundary" not in label:
            known[outcome] += 1
        category = label.get("boundary") or ("changed" if any(s.get("changed") for s in label["sites"]) else "same")
        groups[category + "/" + outcome] += 1
        if outcome not in {"correct", "outside-comparison"}:
            misses.append([label["id"], outcome])
    return dict(outcomes=counts, comparison=known, tuples=tuples, groups=groups, misses=misses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage, paths in (("freeze", ("inputs", "labels")), ("predict", ("inputs", "responses")),
                         ("score", ("labels", "responses", "out"))):
        command = commands.add_parser(stage)
        for field in paths:
            command.add_argument("--" + field, type=Path, required=True)
        if stage == "predict":
            command.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def save(path, data):
        with path.open("xb") as f:
            f.write(encode(data))

    if args.stage == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "generator drift")
        save(args.inputs, inputs)
        save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.stage == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        save(args.responses, predictions)
        report = dict(responses=digest(predictions), engine=predictions["engine"], **timing)
    else:
        result = score(json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        save(args.out, result)
        report = dict(outcomes=result["outcomes"], comparison=result["comparison"], tuples=result["tuples"])
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
