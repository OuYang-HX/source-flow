"""Registered finite-input sensitivity checks on inert Java classroom text.

'freeze' needs only Python's standard library. The reference uses every distance
within each coordinate slice, independent of the candidate's adjacent checks.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path

_INPUTS = "6031826f9d8e757275cbeb8edb290f45837152c38f04b2fe8a4d2fbdb1a47f62"
_LABELS = "bbe44bd862a035ce100aed8109496219624f7bf85acc4ca85dcd6f77fcaa87f7"
_FILE = "Sketch.java"
_R = (-2, 2)
_T = (-1, 1)
_F = (0, 0)


def _cases():
    # The functions on the right are hand-written mathematical specifications.
    # No parsing, translation or evaluation of the source on the left.
    yield "nullary", (), "return 6;", lambda: 6
    yield "fixed", ((3, 3),), "return x;", lambda x: 3
    yield "point", (_F, (1, 1)), "return x + y;", lambda x, y: 1
    yield "unused", (_R, _R), "return 7;", lambda x, y: 7
    yield "copy", (_R, _T), "int px = y; return px;", lambda x, y: y
    yield "reflected", (_R,), "return 9 - x;", lambda x: 9 - x
    yield "zero", (_R,), "return x * 0;", lambda x: 0
    yield "cancel", (_T, _R), "int d = x + y; return d - x;", lambda x, y: y
    yield "symmetric", (_R, _R), "return x * y - y * x;", lambda x, y: 0
    yield "distribute", (_R, _R), "return 2 * (x + y) - 2 * x;", lambda x, y: 2 * y
    yield "three", (_R, _R, _R), "return (x - y) * z + y * z;", lambda x, y, z: x * z
    yield "four", ((0, 3), (-1, 2), (2, 5), (0, 1)), (
        "int gap = y - x; return gap + z - w + x;"
    ), lambda x, y, z, w: y + z - w
    for name, domain in [("flat", _F), ("up", (1, 3)), ("down", (-3, -1)), ("both", _T)]:
        yield "area-" + name, (_R, domain), "return x * y;", lambda x, y: x * y
    for name, domain in [("arc", _R), ("left", (-4, 0)), ("right", (0, 4))]:
        yield "square-" + name, (domain,), "return x * x;", lambda x: x ** 2
    yield "clip", (_R,), "if (x < 0) return 0; return x;", lambda x: max(x, 0)
    yield "clip-down", (_R,), "if (x < 0) return 0 - x; return 0;", lambda x: max(0, -x)
    yield "ridge", (_R,), "if (x == 0) return 1; return 0;", lambda x: int(x == 0)
    yield "limit", ((-64, 63),), "if (x >= 63) return 4; return 3;", lambda x: 3 + int(x == 63)
    yield "branch-copy", (_T, _R), "if (x != 0) return y; return y;", lambda x, y: y
    yield "branch-flat", (_R, _R), (
        "if (x < y) return y - x + x; return y;"
    ), lambda x, y: y
    for name, dom in [("off", (1, 3)), ("on", (-2, -1)), ("across", _T)]:
        yield "pick-" + name, (dom, _R, _T), (
            "if (x < 0) return y; return z;"
        ), lambda x, y, z: (z, y)[int(x < 0)]
    yield "coincide", (_R, (3, 3), (3, 3)), "if (x < 0) return y; return z;", lambda x, y, z: 3
    yield "distance", (_R, _R), (
        "if (x <= y) { return y - x; } else { return x - y; }"
    ), lambda x, y: abs(x - y)
    yield "gate", (_T, _T, _T), (
        "if (x == y) { if (z > 0) return z; } return 0;"
    ), lambda x, y, z: int(x == y and z == 1)
    keep = "static int keep(int a, int b) { return b; }"
    yield "pass", (_R, _R), "return keep(x, y);", lambda x, y: y, keep
    yield "alias", (_R, _R), "return choose(x, y, y);", lambda x, y: y, (
        "static int choose(int a, int b, int c) { if (a < 0) return b; return c; }"
    )
    twice = "static int twice(int a) { return a + a; }"
    yield "repeat", (_R, _R), "return twice(x) - twice(x) + y;", lambda x, y: y, twice
    yield "remap", (_R, _R), "return twice(y) - twice(x);", lambda x, y: 2 * (y - x), twice
    yield "chain", (_R, _T, _T), "return scale(z, x, y);", lambda x, y, z: 2 * x - z, (
        twice + " static int scale(int a, int b, int c) { return twice(b) - a + c - c; }"
    )
    yield "across-zero", (_R, _T), "return twice(x * y);", lambda x, y: x * y * 2, twice
    # Boundary values are tabulated by hand, including Java's signed wrap.
    yield "wrap-plus", ((2147483645, 2147483647),), "return x + 1;", (
        lambda x: (2147483646, 2147483647, -2147483648)[x - 2147483645]
    )
    yield "wrap-minus", ((-2147483648, -2147483646),), "return x - 1;", (
        lambda x: (2147483647, -2147483648, -2147483647)[x + 2147483648]
    )
    yield "wrap-product", ((1073741822, 1073741825),), "return x * 2;", (
        lambda x: (2147483644, 2147483646, -2147483648, -2147483646)[x - 1073741822]
    )
    yield "wrap-undo", ((2147483645, 2147483647), _R), "return x + y - x;", lambda x, y: y
    yield "small", ((125, 130),), "return (byte)x;", lambda x: (125, 126, 127, -128, -127, -126)[x - 125]
    yield "short", ((32766, 32769),), "return (short)x;", lambda x: (32766, 32767, -32768, -32767)[x - 32766]
    yield "char", ((-2, 1),), "return (char)x;", lambda x: (65534, 65535, 0, 1)[x + 2]
    yield "discard", (_R, _R), "return (byte)(x * 256 + y);", lambda x, y: y
    yield "low", ((-2147483648, -2147483646),), "return x - -2147483648;", lambda x: x + 2147483648
    # Guards are unsupported shape, budget or contract tests, not mathematical negatives.
    yield "empty", ((1, 0),), "return x;", None
    yield "size", ((-64, 64),), "return x;", None
    yield "volume", ((0, 11), (0, 10)), "return x + y;", None
    yield "missing", (), "return x;", None, "", "static int draw(int x)"
    yield "extra", (_R,), "return 0;", None, "", "static int draw()"
    yield "instance", (_R,), "return x;", None, "", "int draw(int x)"
    yield "long", (_R,), "return x;", None, "", "static long draw(int x)"
    yield "other-input", (_R,), "return x;", None, "", "static int draw(short x)"
    yield "divide", (_R,), "return 1 / x;", None
    yield "choice", (_R,), "return x > 0 ? x : 0;", None
    yield "loop", ((1, 2),), "while (x < 0) { return 1; } return 0;", None
    yield "update", (_R,), "x = x + 1; return x;", None
    yield "recurse", (_T,), "return draw(x);", None
    yield "unresolved", (_T,), "return width(x);", None
    yield "hidden", ((1, 5),), "if (x < 0) return x / 2; return x;", None
    yield "overload", (_R,), "return x;", None, "static int draw() { return 0; }"
    yield "clash", (_R,), "int draw = x; return draw;", None
    yield "observe", ((0, 127),), "return stage0(x);", None, " ".join(
        f"static int stage{i}(int a) {{ return stage{i + 1}(a) + stage{i + 1}(a); }}"
        for i in range(4)
    ) + " static int stage4(int a) { return a + 1; }"


def _directions(points, index, interval, declaration):
    # Ordered products put each smaller endpoint first. Count ALL distances
    # for the classification. Pick the shortest change, then earliest start.
    pairs = []
    for (a, left), (b, right) in combinations(points, 2):
        if all(v == w for i, (v, w) in enumerate(zip(a, b, strict=True)) if i != index):
            pairs.append((b[index] - a[index], a, b, left, right))
    signs = {(v > u) - (v < u) for _, _, _, u, v in pairs}
    trend = {(): "fixed", (0,): "constant", (1,): "strictly-increasing", (-1,): "strictly-decreasing",
             (0, 1): "nondecreasing", (-1, 0): "nonincreasing"}.get(tuple(sorted(signs)), "nonmonotone")
    status = "fixed" if not signs else "invariant" if signs == {0} else "changes"
    counts = Counter((v > u) - (v < u) for d, _, _, u, v in pairs if d == 1)

    def witness(sign):
        match = min((p for p in pairs if (p[4] > p[3]) - (p[4] < p[3]) == sign), default=None)
        if match:
            _, a, b, u, v = match
            return dict(fromInputs=list(a), toInputs=list(b), fromValue=u, toValue=v)
        return None

    return dict(index=index, declaration=declaration, interval=interval, status=status,
                monotonicity=trend, comparisons=sum(counts.values()), increasing=counts[1],
                decreasing=counts[-1], equal=counts[0], increaseWitness=witness(1), decreaseWitness=witness(-1))


def _query(tag, domain, body, model, helpers="", signature=None):
    prefix = "// 画布\nclass Sketch {\n  "
    if signature is None:
        signature = "static int draw(" + ", ".join("int " + n for n in "xyzw"[:len(domain)]) + ")"
    method = signature + " { " + body + " }"
    text = prefix + method + "\n  " + helpers + "\n}\n"
    start = len(prefix.encode())
    site = dict(start=start, end=start + len(method.encode()))
    intervals = [list(pair) for pair in domain]
    query = dict(id=tag, text=text, site=site, contract=dict(intervals=intervals))
    if model is None:
        return query, dict(status="unknown", parameters=[], table=[])
    table = [(args, model(*args)) for args in product(*(range(a, b + 1) for a, b in domain))]
    rows = []
    for i, interval in enumerate(intervals):
        pos = start + signature.index("int " + "xyzw"[i]) + 4
        decl = dict(file=_FILE, line=3, byteOffset=dict(start=pos, end=pos + 1))
        rows.append(_directions(table, i, interval, decl))
    return query, dict(status="exact", parameters=rows, table=table)


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def register():
    items = [_query(*case) for case in _cases()]
    queries = [q for q, _ in items]
    labels = {q["id"]: label for q, label in items}
    if len(queries) != len(labels) or len({_digest([q["text"], q["contract"]]) for q in queries}) != len(labels):
        raise ValueError("duplicate selection")
    keys = [_digest(queries), _digest(labels)]
    if keys != [_INPUTS, _LABELS]:
        raise ValueError(f"registration changed {keys}")
    rows = [p for label in labels.values() for p in label["parameters"]]
    meta = dict(inputs=_INPUTS, labels=_LABELS, cases=len(items),
                distinctSources=len({q["text"] for q in queries}),
                exact=sum(bool(label["table"]) for label in labels.values()),
                points=sum(len(label["table"]) for label in labels.values()),
                adjacent=sum(p["comparisons"] for p in rows),
                parameters=len(rows), statuses=dict(Counter(p["status"] for p in rows)),
                trends=dict(Counter(p["monotonicity"] for p in rows)))
    return dict(inventory=meta, queries=queries, labels=labels)


def _projection(summary, intervals, roles, origins, *, combined):
    """A sound sufficient projection, not an upper bound on prior evidence."""
    if not summary["complete"]:
        return ["unknown"] * len(intervals)
    constant = len(summary["values"]) == 1
    result = ["fixed" if a == b else "invariant" if constant else "unknown" for a, b in intervals]
    if combined:
        if roles["complete"] and roles["parameterCount"] == len(intervals):
            possible = set(roles["valueParameters"]) | set(roles["conditionParameters"])
            for i, status in enumerate(result):
                if status == "unknown" and i not in possible:
                    result[i] = "invariant"
        for i, slot in enumerate(summary["parameters"]):
            if origins and all(o["complete"] and o["origin"] == dict(kind="parameter", **slot) for o in origins):
                result = ["fixed" if a == b else "changes" if j == i else "invariant"
                          for j, (a, b) in enumerate(intervals)]
                break
    if not constant and result.count("unknown") == 1 and "changes" not in result:
        result[result.index("unknown")] = "changes"
    return result


def _old(view, q, reverse):
    from jstring.model import children

    def request(contract):
        return view.assess(_FILE, **q["site"], fact="int_summaries", contract=contract)

    primary = request(q["contract"])
    summary = primary["facts"]["int_summaries"]
    structure = view.at(_FILE, **q["site"], facts="parameters,dependencies")
    roles = structure["facts"]["parameters"]
    returns = []
    pending = [view.evaluator.exact_node(_FILE, **q["site"])]
    while pending:
        node = pending.pop()
        if node.type == "return_statement":
            for expr in children(node):
                returns.append(view.at(_FILE, *expr.byte_range, facts="return_origins"))
        else:
            pending.extend(reversed(children(node)))
    origins = [r["facts"]["return_origins"] for r in returns]
    intervals = q["contract"]["intervals"]
    partial = _projection(summary, intervals, roles, origins, combined=False)
    combined = _projection(summary, intervals, roles, origins, combined=True)
    singles, table, rows = [], [], []
    # Never split an over-budget or otherwise unconfirmed query into parts.
    if summary["complete"]:
        keys = list(product(*(range(a, b + 1) for a, b in intervals)))
        for args in reversed(keys) if reverse else keys:
            one = request(dict(intervals=[[x, x] for x in args]))
            singles.append(dict(args=args, response=one))
            result = one["facts"]["int_summaries"]
            if result["complete"] and result["inputs"] == 1 and len(result["values"]) == 1:
                table.append((args, result["values"][0]))
        singles.sort(key=lambda item: item["args"])
        table.sort()
        if len(table) == len(keys) == summary["inputs"]:
            rows = [_directions(table, i, d, summary["parameters"][i]) for i, d in enumerate(intervals)]
    return dict(primary=primary, structure=structure, returns=returns, aggregate=partial, combined=combined,
                singletons=singles, table=table, parameters=rows)


def _candidate(view, q, public):
    if public:
        return view.assess(_FILE, **q["site"], fact="finite_influence",
                           contract=q["contract"])["facts"]["finite_influence"]
    from jstring.finite_influence import describe
    from jstring.int_summaries import IntSummaryContract

    node = view.evaluator.exact_node(_FILE, **q["site"])
    contract = IntSummaryContract(_FILE, node, tuple(map(tuple, q["contract"]["intervals"])))
    return describe(view._ensure_flow(), _FILE, node, view._unit(node, "java"), contract=contract)


def _score(q, label, response, counts, old):
    expected = label["parameters"]
    guard = label["status"] == "unknown"
    if old:
        summary = response["primary"]["facts"]["int_summaries"]
        facts = response["structure"]["facts"]
        roles = facts["parameters"]
        counts["singletonCalls"] += len(response["singletons"])
        counts["returnExpressions"] += len(response["returns"])
        counts["uniqueOrigins"] += sum(r["facts"]["return_origins"]["complete"] for r in response["returns"])
        counts["fileGraphComplete"] += bool(facts["dependencies"].get("subgraphComplete"))
        counts["rolesComplete"] += roles["complete"]
        if guard:
            return summary["complete"] is False and bool(summary["reasons"]) and not response["singletons"]
        for p in expected:
            i, truth = p["index"], p["status"]
            if roles["complete"] and i in roles["valueParameters"] + roles["conditionParameters"]:
                counts["syntacticRole-" + truth] += 1
            for mode in ("aggregate", "combined"):
                role = response[mode][i]
                counts[mode + ("Exact" if role == truth else "Unknown" if role == "unknown" else "Wrong")] += 1
        ok = (summary["complete"] is True and summary["inputs"] == len(label["table"])
              and summary["values"] == sorted({v for _, v in label["table"]})
              and response["table"] == label["table"])
    else:
        ok = (response.get("kind") == "finite-influence" and response.get("line") == 3
              and response.get("byteOffset") == q["site"] and response.get("status") == label["status"])
        if guard:
            return (ok and response.get("complete") is False and bool(response.get("reasons"))
                    and response.get("inputs") is None and response.get("parameters") == [])
        ok = (ok and response.get("complete") is True and bool(response.get("assumptions"))
              and response.get("reasons") == [] and response.get("inputs") == len(label["table"]))
    rows = response.get("parameters", [])
    for i, p in enumerate(expected):
        row = rows[i] if i < len(rows) else {}
        verdict = row.get("status", "unknown")
        counts[p["status"] + ("Exact" if p == row else "Unknown" if verdict == "unknown" else "Mismatch")] += 1
    return ok and rows == expected


def replay(data, mode, reverse=False):
    from jstring.inspection import Inspector

    views, cases, counts = {}, {}, Counter()
    old = mode == "old"
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        if q["text"] not in views:
            views[q["text"]] = Inspector({_FILE: q["text"]})
        view = views[q["text"]]
        if old:
            response = _old(view, q, reverse)
        else:
            response = _candidate(view, q, mode == "public")
            if response != _candidate(view, q, mode == "public"):
                counts["repeatDifference"] += 1
        label = data["labels"][q["id"]]
        ok = _score(q, label, response, counts, old)
        group = "guard" if label["status"] == "unknown" else "case"
        counts[group + ("Exact" if ok else "Failed")] += 1
        cases[q["id"]] = dict(ok=ok, response=response)
    return dict(inventory=data["inventory"], counts=dict(counts), cases=cases, digest=_digest(cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    data = register()
    result = data if args.mode == "freeze" else replay(data, args.mode, args.reverse)
    raw = (json.dumps(result, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    with args.output.open("xb") as stream:
        stream.write(raw)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full output differs")
    if any(v for k, v in result.get("counts", {}).items() if k.endswith(("Failed", "Difference", "Wrong"))):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
