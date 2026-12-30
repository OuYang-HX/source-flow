"""Independent event words, a finite protocol projection and exact balance checks.

All source is inert. No parser, evaluator or CFG participates in registration.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


INPUTS = "43a8168dc8592e03005227ea3d0d5ab43ef58311a3a36444a9703d7a8df57aa4"
LABELS = "dcd9d0797c613c081daf484662ca770e562c2e3d8222011d6401f14b82d30b26"
_TYPED = "function drawRound(opened: boolean, again: boolean): void"
_HEADERS = {
    "java": "static void drawRound(boolean opened, boolean again)",
    "py": "def drawRound(opened, again)",
    "js": "function drawRound(opened, again)",
    "ts": _TYPED, "tsx": _TYPED, "ets": _TYPED,
    "go": "func drawRound(opened bool, again bool)",
    "c": "void drawRound(int opened, int again)",
    "cpp": "void drawRound(bool opened, bool again)",
    "rs": "fn drawRound(opened: bool, again: bool)",
}
_NAMES = dict(A="addPoint", B="usePoint", C="bonusPoint", D="extraRound", E="placeCard",
              F="collectCard", G="markCard", M="readScore", X="closeBoard")
_JUMPS = dict(R="return", K="break", N="continue")
_ZERO = (0, 0, 0)


def _plans():
    """Syntax, signed amounts, initial/min/max, representative arrivals and exits.

    M is the selected statement. Each word stops *before* that visit, or at
    exit after all statements. Each distinct balance/history/revisit combination
    needs one word. None requests abstention. An empty tuple denotes no arrival.
    """
    yield "identity", "MA", dict(A=1), _ZERO, ("",), ("MA",)
    yield "inclusive", "AM", dict(A=1, M=-1), (0, 0, 1), ("A",), ("AM",)
    yield "recovered", "AM", dict(A=3, M=-3), (0, 0, 2), ("A",), ("AM",)
    yield "initial-debt", "AM", dict(A=3), (-3, 0, 0), ("A",), ("AM",)
    fork = (("if", "AB", "C"), "M")
    yield "same-total", fork, dict(A=-2, B=2, C=0, M=1), (0, 0, 1), ("AB", "C"), ("ABM", "CM")
    yield ("opposites", (("if", "A", "B"), "M"), dict(A=-1, B=2, M=-1),
           (0, -1, 1), ("A", "B"), ("AM", "BM"))
    yield ("early", (("if", "AR"), "B", "M"), dict(A=3, B=1, M=-1),
           (0, 0, 1), ("B",), ("AR", "BM"))
    yield "dead-marker", "ARM", dict(A=1, M=3), (0, 0, 1), (), ("AR",)
    # A complete lap has sum 0. Its only persistent effect is an idempotent
    # history bit. One lagging lap suffices to distinguish subsequent visits.
    for bound in (1, 2):
        yield ("paired-" + str(bound), (("while", "AMB"), "X"), dict(A=1, B=-2, M=1),
               (0, 0, bound), ("A", "AMBA"), ("X", "AMBX"))
    bypass = (("while", ("A", ("if", "BN"), "M", "C")), "X")
    yield ("continue", bypass, dict(A=1, B=-1, M=-2, C=1), (0, 0, 1),
           ("A", "AMCA"), ("X", "AMCX"))
    early = (("while", ("A", ("if", "K"), "B")), "M")
    yield ("break", early, dict(A=2, B=-2, M=-1), (0, 0, 1),
           ("", "AB", "AK"), ("M", "ABM", "AKM"))
    other = (("if", (("while", "A"), "R")), "B", "M")
    yield "remote-drift", other, dict(A=1, B=1), (0, 0, 1), ("B",), None
    yield "drift", (("while", "AM"), "X"), dict(A=-1), (0, -1, 0), None, None
    yield ("same-condition", (("if", "A"), ("if", "B"), "M"), dict(A=1, B=-1), _ZERO,
           ("", "A", "B", "AB"), ("M", "AM", "BM", "ABM"))
    yield ("wide", "AMX", dict(A=2147483647, M=-2147483648),
           (2147483647, -2147483648, 2147483647), ("A",), ("AMX",))
    for n in (4, 6, 7):
        keys = "ABCDEFG"[:n]
        words = tuple("".join(p) for p in product(*(("", k) for k in keys))) if n <= 6 else None
        body = tuple(("if", k) for k in keys) + ("M",)
        yield ("bits-" + str(n), body, {k: 1 << i for i, k in enumerate(keys)}, (0, 0, 6),
               words, None if words is None else tuple(w + "M" for w in words))


def _span(start, end):
    return dict(start=start, end=end)


def _render(ext, body):
    py = ext == "py"
    prefix = ("# " if py else "// ") + "计分牌\n"
    if ext == "java":
        prefix += "class Board {\n"
    elif ext == "go":
        prefix += "package board\n"
    sites = {}
    lines = [_HEADERS[ext] + (":" if py else " {")]

    def statements(items, level):
        indent = "  " * level
        for item in items:
            if isinstance(item, str):
                value = _JUMPS[item] if item in _JUMPS else _NAMES[item] + "()"
                value += "" if py or ext == "go" else ";"
                if item in sites:
                    raise ValueError("each syntax occurrence needs its own event letter")
                sites[item] = (len(lines), len(indent), len(value))
                lines.append(indent + value)
                continue
            kind, inside, *other = item
            test = "opened" if kind == "if" else "again"
            if kind == "while" and ext == "go":
                kind = "for"
            if not py and ext not in {"go", "rs"}:
                test = "(" + test + ")"
            lines.append(indent + kind + " " + test + (":" if py else " {"))
            statements(inside, level + 1)
            if other:
                lines.append(indent + ("else:" if py else "} else {"))
                statements(other[0], level + 1)
            if not py:
                lines.append(indent + "}")

    statements(body, 1)
    if not py:
        lines.append("}")
    text = prefix + "\n".join(lines)
    outer = _span(len(prefix.encode()), len(text.encode()))
    for key, (line, indent, length) in sites.items():
        start = outer["start"] + sum(len(s.encode()) + 1 for s in lines[:line]) + indent
        sites[key] = _span(start, start + length)
    return text + ("\n}\n" if ext == "java" else "\n"), outer, sites


def _verdict(flags):
    values = set(flags)
    if not values:
        return "unreachable"
    if len(values) == 2:
        return "mixed"
    return "all" if True in values else "none"


def _truth(words, deltas, constraints, phase):
    if words is None:
        return dict(status="unknown")
    initial, low, high = constraints
    support = set()
    for word in words:
        path = [initial]
        for symbol in word:
            path.append(path[-1] + deltas.get(symbol, 0))
        change = deltas.get("M", 0) if phase != "exit" else 0
        before, after = path[-1], path[-1] + change
        prior = min(path) < low or max(path) > high
        ever = min(*path, after) < low or max(*path, after) > high
        support.add((before, after, prior, ever, phase != "exit" and "M" in word))
    states = sorted({(b, t) if phase == "after" else (a, s) for a, b, s, t, _ in support})
    return dict(status=_verdict(not crossed for _, crossed in states),
                currentStatus=_verdict(low <= value <= high for value, _ in states),
                phase=phase, before=sorted({w[0] for w in support}), after=sorted({w[1] for w in support}),
                balances=sorted({value for value, _ in states}),
                states=[dict(balance=value, everOutside=crossed) for value, crossed in states],
                evidence=sorted(support))


def _samples(ext):
    for name, body, deltas, bounds, prefixes, final in _plans():
        text, outer, sites = _render(ext, body)
        events = [dict(**sites[key], delta=step) for key, step in deltas.items()]
        for phase in ("before", "after", "exit"):
            target = outer if phase == "exit" else sites["M"]
            words = final if phase == "exit" else prefixes
            spec = dict(events=events, initial=bounds[0], lower=bounds[1], upper=bounds[2], phase=phase)
            yield name + "-" + phase, text, target, spec, _truth(words, deltas, bounds, phase)
    text, _, sites = _render(ext, "AM")
    event = dict(**sites["A"], delta=1)
    partial = dict(event, end=event["start"] + len(_NAMES["A"]))
    for name, events, phase in (
            ("name-only", [partial], "before"),
            ("inexact", [dict(partial, end=partial["end"] + 1)], "before"),
            ("duplicate", [event, dict(event, delta=-1)], "before"),
            ("wrong-phase", [event], "exit")):
        spec = dict(events=events, initial=0, lower=0, upper=1, phase=phase)
        yield name, text, sites["M"], spec, dict(status="unknown")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def freeze():
    queries, labels = [], []
    for ext in _HEADERS:
        for name, text, target, spec, label in _samples(ext):
            key = ext + "/" + name
            queries.append(dict(key=key, file="Board." + ext, source=text, target=target, contract=spec))
            labels.append(dict(key=key, expected=label))
    if len({encode([q[k] for k in ("file", "source", "target", "contract")]) for q in queries}) != len(queries):
        raise ValueError("repeated balance query")
    if digest(queries) != INPUTS or digest(labels) != LABELS:
        raise ValueError("registration changed")
    return queries, labels


def inventory(q, labels):
    return dict(inputs=digest(q), labels=digest(labels), queries=len(q), syntaxes=len(_HEADERS),
                texts=len({(item["file"], item["source"]) for item in q}),
                expected=Counter(label["expected"]["status"] for label in labels),
                current=Counter(label["expected"].get("currentStatus", "unknown") for label in labels))


def _projection(spec):
    """Project the contract onto the first seven unrestricted states and a sink.

    This uses only the declared alphabet. Any result containing the sink on
    arrival or departure loses exactness, even if some paths later recover.
    """
    low, high = spec["lower"], spec["upper"]
    start = spec["initial"]
    states = [(start, not low <= start <= high)]
    rows = [[] for _ in spec["events"]]
    for value, history in states:
        for event, row in zip(spec["events"], rows, strict=True):
            number = value + event["delta"]
            pair = number, history or not low <= number <= high
            if pair not in states and len(states) < 7:
                states.append(pair)
            row.append(states.index(pair) if pair in states else 7)
    events = [dict(start=e["start"], end=e["end"], next=row + [7] * (8 - len(row)))
              for e, row in zip(spec["events"], rows, strict=True)]
    allowed = [i for i, (_, crossed) in enumerate(states) if not crossed]
    return dict(events=events, initial=0, allowed=allowed, phase=spec["phase"]), states


def _decode(spec, states, raw):
    if not raw["complete"]:
        return raw
    if 7 in raw["before"] or 7 in raw["after"]:
        return None
    selected = sorted({states[i] for i in raw["states"]})
    visits = []
    for witness in raw["witnesses"]:
        a, x = states[witness["before"]]
        b, y = states[witness["after"]]
        visits.append(dict(before=a, after=b, everOutsideBefore=x, everOutsideAfter=y,
                           repeated=witness["repeated"], blocks=witness["blocks"]))
    return dict(raw, before=sorted({states[i][0] for i in raw["before"]}),
                after=sorted({states[i][0] for i in raw["after"]}),
                balances=sorted({value for value, _ in selected}),
                states=[dict(balance=value, everOutside=crossed) for value, crossed in selected],
                currentStatus=_verdict(spec["lower"] <= v <= spec["upper"] for v, _ in selected),
                events=[dict(site, delta=e["delta"]) for site, e in zip(raw["events"], spec["events"], strict=True)],
                witnesses=visits)


def typed(view, q):
    from jstring.event_balance import BalanceContract, describe
    from jstring.structure import enclosing

    file, spec, ev = q["file"], q["contract"], view.evaluator

    def exact(site):
        return ev.exact_node(file, site["start"], site["end"])

    node = exact(q["target"])
    if node is None:
        raise ValueError("missing target")
    unit = view._unit(enclosing(node), ev.language_of(file))
    contract = BalanceContract(file, node, tuple(map(exact, spec["events"])),
                               tuple(row["delta"] for row in spec["events"]),
                               spec["initial"], spec["lower"], spec["upper"], spec["phase"])
    return describe(view._ensure_flow(), file, node, unit, contract=contract)


def _read(view, q, mode):
    def public(name, contract):
        return view.assess(q["file"], **q["target"], fact=name, contract=contract)["facts"][name]

    if mode == "protocol":
        contract, states = _projection(q["contract"])
        raw = public("event_protocol", contract)
        return dict(raw=raw, answer=_decode(q["contract"], states, raw))
    if mode == "typed":
        return dict(answer=typed(view, q))
    if mode == "public":
        return dict(answer=public("event_balance", q["contract"]))
    raise ValueError("unsupported mode")


def _ask(q, mode):
    from jstring import Inspector

    view = Inspector({q["file"]: q["source"]})
    result = _read(view, q, mode)
    if encode(result) != encode(_read(view, q, mode)):
        return dict(error="unstable")
    if result["answer"] and result["answer"]["complete"]:
        def graph(span):
            return view.at(q["file"], span["start"], span["end"], facts="control")["facts"]["control"]
        result["graph"] = graph(q["target"])
        result["blocks"] = [graph(e)["selectedBlock"] for e in q["contract"]["events"]]
    return result


def _check(value):
    if not value:
        raise ValueError("invalid balance evidence")


def _audit(q, expected, result):
    spec, answer = q["contract"], result["answer"]
    graph, blocks = result["graph"], result["blocks"]
    _check(graph["complete"] and None not in blocks and len(set(blocks)) == len(blocks))
    exit_ = spec["phase"] == "exit"
    target = 1 if exit_ else graph["selectedBlock"]
    _check(target is not None and (not exit_ or graph["selectedBlock"] == 0))
    limits = q["target"]
    if exit_:
        limits = _span(limits["end"], limits["end"])

    def site(block, span):
        line = q["source"].encode()[:span["start"]].count(b"\n") + 1
        return dict(file=q["file"], line=line, block=block, byteOffset=_span(span["start"], span["end"]))

    _check(answer["target"] == site(target, limits))
    _check(answer["events"] == [dict(site(b, e), delta=e["delta"])
                                for b, e in zip(blocks, spec["events"], strict=True)])
    changes = {b: e["delta"] for b, e in zip(blocks, spec["events"], strict=True)}
    edges = {(e["from"], e["to"]) for e in graph["edges"]}
    groups = []

    def outside(x):
        return not spec["lower"] <= x <= spec["upper"]

    for w in answer["witnesses"]:
        route = w["blocks"]
        _check(route[0] == 0 and route[-1] == target and all(edge in edges for edge in zip(route, route[1:])))
        a = spec["initial"]
        crossed = outside(a)
        for block in route[:-1]:
            a += changes.get(block, 0)
            crossed |= outside(a)
        b = a + changes.get(target, 0)
        ever = crossed or outside(b)
        repeated = target in route[:-1]
        row = dict(blocks=route, before=a, after=b, everOutsideBefore=crossed, everOutsideAfter=ever,
                   repeated=repeated)
        _check(encode(w) == encode(row))
        groups.append((a, b, crossed, ever, repeated))
    _check(encode(sorted(groups)) == encode(expected["evidence"]))


def grade(q, truth, result):
    if "error" in result:
        return result["error"]
    expected, answer = truth["expected"], result["answer"]
    guard = expected["status"] == "unknown"
    if answer is None:
        return "table-limit-control" if guard else "table-limit"
    if not answer.get("complete"):
        valid = (answer.get("complete") is False and answer.get("status") == "unknown"
                 and answer.get("reasons") and not any(answer.get(k) for k in (
                     "assumptions", "witnesses", "target", "events", "states", "before", "after", "balances")))
        return ("protected" if guard else "missed") if valid else "invalid"
    if guard:
        return "overclaim"
    if any(encode(answer.get(key)) != encode(val) for key, val in expected.items() if key != "evidence"):
        return "different"
    kind = "event-protocol" if "raw" in result else "event-balance"
    if (answer.get("kind") != kind or answer.get("reasons") != [] or
            "independent condition outcomes" not in answer.get("assumptions", [])):
        return "invalid"
    try:
        _audit(q, expected, result)
    except (ValueError, KeyError, IndexError, TypeError):
        return "invalid-evidence"
    return "conditional"


def run(mode, *, reverse=False):
    queries, labels = freeze()
    rows, totals, by_syntax = [], Counter(), {ext: Counter() for ext in _HEADERS}
    order = range(len(queries))
    for i in (reversed(order) if reverse else order):
        q = queries[i]
        try:
            result = _ask(q, mode)
            verdict = grade(q, labels[i], result)
        except Exception as exc:
            result = dict(error=type(exc).__name__)
            verdict = "error"
        totals[verdict] += 1
        by_syntax[q["file"].split(".")[-1]][verdict] += 1
        rows.append(dict(key=q["key"], grade=verdict, **result))
    if reverse:
        rows.reverse()
    return dict(inventory=inventory(queries, labels), totals=totals, bySyntax=by_syntax,
                rows=rows, rowsSha256=digest(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "protocol", "typed", "public"))
    p.add_argument("output", type=Path)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    if args.mode == "freeze":
        inputs, labels = freeze()
        result = dict(inputs=inputs, labels=labels, inventory=inventory(inputs, labels))
    else:
        result = run(args.mode, reverse=args.reverse)
    data = encode(result)
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({k: v for k, v in result.items() if k not in {"inputs", "labels", "rows"}}, sort_keys=True))
    if args.verify and data != args.verify.read_bytes():
        raise ValueError("different responses")


if __name__ == "__main__":
    main()
