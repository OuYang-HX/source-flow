"""Independent regular languages for ordinary Rust statement traces."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


FILE = "practice.rs"
ORDER, PROTOCOL = "event_order", "event_protocol"
INPUTS = "9d8616802bc3c53cc5370e6f591d3bdbb6ebdf99aca23f94d8b6345b9adf360d"
LABELS = "e3e47e32140c470f8b93c5e122c9e18e1ba5b7dd9574bc9d41f7e5f6091fcb9a"
_LIB = "// 排练\nfn mark() {}\nfn brush() {}\nfn cue() {}\nfn row(_i: usize) {}\n"
_HEAD = "fn rehearse(active: bool, flip: bool, ticks: usize) "


def seq(*expressions):
    return ("seq", *expressions)


def alt(*expressions):
    return ("alt", *expressions)


def star(expression):
    return ("star", expression)


def plus(expression):
    return seq(expression, star(expression))


def _plans():
    """Manually supplied event prefixes before first and later visits, then complete exit words.

    Every symbol labels one exact source occurrence. None is the empty language,
    while the empty string denotes a path with no event yet.
    """
    maybe = alt("", "A")
    arms = alt("A", "C")
    yield "straight", "§A:mark();§ §B:brush()§;", "AB", "A", None, "AB"
    yield "reversed", "§B:brush();§ §A:mark()§;", "AB", "", None, "BA"
    yield "branch", "if active { §A:mark();§ } §B:brush();§", "AB", maybe, None, seq(maybe, "B")
    yield "exclusive", "if active { §A:mark();§ } else { §B:brush();§ }", "AB", "", None, alt("A", "B")
    yield ("arms", "if !active { §A:mark();§ } else { §C:cue();§ } §B:brush();§",
           "AB", arms, None, seq(arms, "B"))
    yield ("else-if", "if active { §R:return;§ } else if flip { §A:mark();§ } else { §C:cue();§ } §B:brush();§",
           "AB", arms, None, alt("R", "AB", "CB"))
    yield ("early", "if active { §R:return§; } §A:mark();§ §B:brush();§",
           "AB", "A", None, alt("R", "AB"))
    yield "dead", "§A:mark();§ §R:return;§ §B:brush();§", "AB", None, None, "AR"
    yield ("return-site", "if active { §A:mark();§ } if flip { §R:return;§ } §C:cue();§",
           "AR", maybe, None, seq(maybe, alt("R", "C")))
    yield ("unit-tails", "if active { §A:mark()§ } else { §C:cue()§ } §B:brush()§",
           "AB", arms, None, seq(arms, "B"))
    yield ("tail-return", "if flip { §A:mark();§ §R:return§ } §B:brush()§",
           "AB", "", None, alt("AR", "B"))
    yield ("empty-statements", "§A:mark()§;; if active { §C:cue();§ }; §B:brush();§;",
           "AB", alt("A", "AC"), None, alt("AB", "ACB"))
    yield ("typed-local", "§D:let mut pad: usize = 1;§ if active { §U:pad = 2;§ } §B:row(pad);§",
           "UB", alt("D", "DU"), None, alt("DB", "DUB"))
    yield ("local-anchor", "§D:let mut pad = ticks;§ §U:pad = 2;§ §B:row(pad)§;",
           "DU", "D", None, "DUB")
    yield ("while", "while active { §A:mark();§ §B:brush()§; } §C:cue();§",
           "AB", "A", seq(plus("AB"), "A"), seq(star("AB"), "C"))
    yield ("later", "while flip { §B:brush();§ §A:mark();§ } §C:cue();§",
           "AB", "", plus("BA"), seq(star("BA"), "C"))
    yield ("same", "while active { §A:mark();§ } §C:cue();§",
           "AA", "", plus("A"), seq(star("A"), "C"))
    cycle = seq(star("N"), "AB")
    yield ("continue", "while active { if flip { §N:continue;§ } §A:mark();§ §B:brush();§ } §C:cue();§",
           "AB", seq(star("N"), "A"), seq(plus(cycle), star("N"), "A"), seq(star(alt("N", "AB")), "C"))
    yield ("continue-site", "while active { if flip { §A:mark();§ §N:continue§; } §C:cue();§ } §B:brush();§",
           "AN", seq(star("C"), "A"), seq(plus(seq(star("C"), "AN")), star("C"), "A"),
           seq(star(alt("AN", "C")), "B"))
    stop = seq(star("A"), alt("", "K"))
    yield ("while-break", "while active { if flip { §K:break;§ } §A:mark();§ } §B:brush()§;",
           "AB", stop, None, seq(stop, "B"))
    yield ("break-site", "while active { if flip { §A:mark();§ } §K:break;§ } §B:brush();§",
           "AK", maybe, None, alt("B", "KB", "AKB"))
    yield ("tail-break", "loop { §A:mark();§ §K:break§ } §B:brush()§",
           "KB", "AK", None, "AKB")
    stop = seq(star("AC"), "AK")
    yield ("endless-until", "loop { §A:mark();§ if flip { §K:break;§ } §C:cue();§ } §B:brush();§",
           "CB", stop, None, seq(stop, "B"))
    lap = alt("", "AK")
    stop = seq(star(seq(lap, "C")), lap, "X")
    yield ("inner-break", "loop { while active { §A:mark();§ §K:break;§ } if flip { §X:break;§ } "
           "§C:cue();§ } §B:brush();§", "KB", stop, None, seq(stop, "B"))
    yield ("endless", "loop { §A:mark();§ §B:brush();§ }", "AB", "A", seq(plus("AB"), "A"), None)
    yield "no-exit", "loop { §A:mark();§ } §B:brush();§", "AB", None, None, None
    yield ("range", "for line in 0..ticks { §A:row(line);§ } §B:brush();§",
           "AB", star("A"), None, seq(star("A"), "B"))
    yield ("range-skip", "for line in 0..ticks { if flip { §N:continue;§ } §A:row(line)§; §B:brush();§ }",
           "AB", seq(star("N"), "A"), seq(plus(cycle), star("N"), "A"), star(alt("N", "AB")))


def _guards():
    for tag, middle in (
            ("macro", "display!();"), ("question", "outline()?;"), ("closure", "let note = || cue();"),
            ("match", "match active { true => cue(), false => mark() }"),
            ("if-let", "if let Some(cell) = Some(ticks) { row(cell); }"),
            ("while-let", "while let Some(cell) = Some(ticks) { break; }"),
            ("let-else", "let Some(cell) = Some(ticks) else { return; };"),
            ("value-if", "let line = if active { 1 } else { 2 };"),
            ("value-break", "let line = loop { break 1; };"),
            ("label", "'rows: loop { break 'rows; }"), ("return-value", "if active { return cue(); }"),
            ("nested-call", "row(count());"), ("member", "canvas.mark();"),
            ("hidden-call", "let trace = { cue(); 1 };"),
            ("short", "if active && flip { cue(); }"), ("block", "{ cue(); }"),
            ("nested-function", "fn draw() {}"), ("unsafe-block", "unsafe { cue(); }"),
            ("let-pattern", "let (r, c) = (1, 2);"), ("jump-outside", "break;"),
            ("blocks-limit", "cue();" * 256), ("depth-limit", "if active {" * 35 + "cue();" + "}" * 35)):
        yield tag, _HEAD + "{ §A:mark();§ " + middle + " §B:brush();§ }"
    for tag, body in (
            ("argument", "row(§A:ticks§); §B:brush();§"),
            ("name", "§A:mark§(); §B:brush();§"),
            ("condition", "if §A:active§ { cue(); } §B:brush();§"),
            ("assignment-only", "let mut cell=1; §A:cell = 2§; §B:brush();§"),
            ("empty-anchor", "mark();§A:;§ §B:brush();§"),
            ("inexact", "§A:mar§k(); §B:brush();§"),
            ("range-anchor", "for i in §A:0..ticks§ { row(i); } §B:brush();§"),
            ("tail-value", "§A:mark();§ §B:brush();§ ticks"),
            ("control-site", "§A:if flip { cue(); }§ §B:brush();§")):
        yield tag, _HEAD + "{ " + body + " }"
    whole = _HEAD + "{ §A:mark();§ §B:brush();§ }"
    for tag, prefix in (("async-fn", "async "), ("unsafe-fn", "unsafe "), ("attribute", "#[cfg(test)]\n"),
                        ("source-limit", "//" + " " * 16400 + "\n")):
        yield tag, prefix + whole
    yield "foreign", "fn earlier(){ §A:mark();§ }\n" + _HEAD + "{ §B:brush();§ }"
    yield "associated", "struct Sheet; impl Sheet { " + whole + " }"
    yield "nested-module", "mod colors { " + whole + " }"


def _render(marked):
    raw, sites = _LIB, {}
    pos = 0
    for mark in re.finditer(r"§([A-Z]):([^§]+)§", marked):
        raw += marked[pos:mark.start()]
        label, token = mark.groups()
        if label in sites:
            raise ValueError("duplicate event label")
        start = len(raw.encode())
        raw += token
        sites[label] = [start, len(raw.encode())]
        pos = mark.end()
    raw += marked[pos:]
    return raw + "\n", sites, [len(_LIB.encode()), len(raw.encode())]


def _apply(expression, states, advance):
    """Finite set images of a hand-labelled regular language, without a CFG."""
    if expression is None:
        return set()
    if isinstance(expression, str):
        for token in expression:
            states = advance(states, token)
        return states
    kind, *parts = expression
    if kind == "seq":
        for part in parts:
            states = _apply(part, states, advance)
        return states
    if kind == "alt":
        return set().union(*(_apply(part, states, advance) for part in parts))
    if kind != "star":
        raise ValueError("unknown trace operator")
    result = set(states)
    while True:
        more = _apply(parts[0], result, advance) - result
        if not more:
            return result
        result.update(more)


def _image(expression, initial, table):
    def step(states, symbol):
        return {table[symbol][x] for x in states} if symbol in table else states
    return _apply(expression, {initial}, step)


def _accepts(expression, word):
    def step(starts, token):
        return {p + 1 for p in starts if p < len(word) and word[p] == token}
    return len(word) in _apply(expression, {0}, step)


def _status(states, allowed):
    found = set(states)
    if not found:
        return "unreachable"
    if found.issubset(allowed):
        return "all"
    return "none" if found.isdisjoint(allowed) else "mixed"


def _table(sites, index):
    count = (3, 4, 5, 8)[index % 4]
    rows = {}
    for i, symbol in enumerate(sites):
        operation = i % 4
        rows[symbol] = [(x + 1) % count if operation == 0 else count - x - 1 if operation == 1
                        else (2 * x) % count if operation == 2 else count // 2 for x in range(count)]
    return rows, index % count, list(range(index % 2, count, 2))


def _span(region):
    return dict(start=region[0], end=region[1])


def _requests(label, source, sites, function, pair, first, later, finish, index, guard):
    pred, target = pair
    prefix = (first, later)
    order = {pred: (1, 1)}
    groups = [_image(p, 0, order) for p in prefix]
    expected = dict(status=_status(groups[0] | groups[1], {1}), firstVisit=_status(groups[0], {1}),
                    repeatVisit=_status(groups[1], {1}))
    control = dict(status="unknown")
    yield (dict(key=label + "/order", source=source, sites=sites, fact=ORDER, target=sites[target],
                pair=pair, contract=dict(predecessor=_span(sites[pred]))),
           dict(key=label + "/order", prefixes=prefix, expected=control if guard else expected))
    table, start, allowed = _table(sites, index)
    transitions = [dict(_span(sites[symbol]), next=row) for symbol, row in table.items()]
    for phase in (("before",) if guard else ("before", "after", "exit")):
        exit_phase = phase == "exit"
        location = function if exit_phase else sites[target]
        languages = (finish, None) if exit_phase else prefix
        before = set().union(*(_image(p, start, table) for p in languages))
        after = before if exit_phase else {table[target][x] for x in before}
        states = after if phase == "after" else before
        expected = dict(status=_status(states, allowed), phase=phase, before=sorted(before),
                        after=sorted(after), states=sorted(states))
        contract = dict(events=transitions, initial=start, allowed=allowed, phase=phase)
        key = label + "/" + phase
        yield (dict(key=key, source=source, sites=sites, fact=PROTOCOL, target=location, pair=pair, contract=contract),
               dict(key=key, prefixes=languages, expected=control if guard else expected))


def freeze():
    queries, labels = [], []
    for i, (tag, body, pair, first, later, finish) in enumerate(_plans()):
        rendered = _render(_HEAD + "{ " + body + " }")
        for request, truth in _requests(tag, *rendered, pair, first, later, finish, i, False):
            queries.append(request)
            labels.append(truth)
    for i, (tag, marked) in enumerate(_guards()):
        for request, truth in _requests(tag, *_render(marked), "AB", None, None, None, i, True):
            queries.append(request)
            labels.append(truth)
    distinct = {(q["source"], q["fact"], tuple(q["target"]), encode(q["contract"])) for q in queries}
    if len(distinct) != len(queries) or len({q["key"] for q in queries}) != len(queries):
        raise ValueError("duplicate Rust event query")
    if sha256(encode(queries)).hexdigest() != INPUTS or sha256(encode(labels)).hexdigest() != LABELS:
        raise ValueError("Rust event ledger changed")
    return queries, labels


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def inventory(queries, labels):
    return dict(sources=len({q["source"] for q in queries}), sites=len(queries),
                inputs=sha256(encode(queries)).hexdigest(), labels=sha256(encode(labels)).hexdigest(),
                expected={k: Counter(m["expected"]["status"] for q, m in zip(queries, labels, strict=True)
                                     if q["fact"] == k) for k in (ORDER, PROTOCOL)})


def _query(view, q):
    def assess():
        return view.assess(FILE, *q["target"], fact=q["fact"], contract=q["contract"])
    response = assess()
    if response != assess():
        return {"error": "unstable"}
    graph = view.at(FILE, *q["target"], facts="control")["facts"]["control"]
    selected = {name: view.at(FILE, *span, facts="control")["facts"]["control"].get("selectedBlock")
                for name, span in q["sites"].items()}
    return dict(answer=response["facts"][q["fact"]], selected=selected, graph=graph)


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _location(site, block, source):
    return dict(file=FILE, line=1 + source.encode()[:site[0]].count(b"\n"), block=block, byteOffset=_span(site))


def _audit(q, label, response):
    answer, owner, graph = (response[k] for k in ("answer", "selected", "graph"))
    _check(graph["complete"] and None not in owner.values() and len(set(owner.values())) == len(owner), "graph")
    intervals = q["sites"]
    predecessor, target = q["pair"]
    exit_phase = q["contract"].get("phase") == "exit"
    location = [q["target"][1]] * 2 if exit_phase else q["target"]
    end = 1 if exit_phase else owner[target]
    _check(graph["selectedBlock"] == (0 if exit_phase else end), "selection")
    _check(answer["target"] == _location(location, end, q["source"]), "target")
    if q["fact"] == ORDER:
        _check(answer["predecessor"] == _location(intervals[predecessor], owner[predecessor], q["source"]),
               "predecessor")
        initial, transitions = 0, {predecessor: (1, 1)}
    else:
        initial = q["contract"]["initial"]
        symbols = {tuple(span): symbol for symbol, span in intervals.items()}
        transitions = {symbols[e["start"], e["end"]]: e["next"] for e in q["contract"]["events"]}
        _check(answer["events"] == [_location(intervals[name], owner[name], q["source"])
                                    for name in transitions], "events")
    expected, witnessed = set(), set()
    for repeated, expression in enumerate(label["prefixes"]):
        for state in _image(expression, initial, transitions):
            expected.add((state, bool(repeated)))
    tokens = {block: key for key, block in owner.items()}
    edges = {(e["from"], e["to"]) for e in graph["edges"]}
    for w in answer["witnesses"]:
        route = w["blocks"]
        _check(route[0] == 0 and route[-1] == end and all(step in edges for step in zip(route, route[1:])), "route")
        repeated = end in route[:-1]
        word = "".join(tokens.get(b, "") for b in route[:-1])
        _check(repeated is w["repeated"] and _accepts(label["prefixes"][int(repeated)], word), "trace")
        state, = _image(word, initial, transitions)
        if q["fact"] == ORDER:
            _check(w["prior"] is bool(state), "order witness")
        else:
            _check((w["before"], w["after"]) == (state, state if exit_phase else transitions[target][state]),
                   "protocol witness")
        witnessed.add((state, repeated))
    _check(witnessed == expected and len(witnessed) == len(answer["witnesses"]), "witness coverage")


def grade(q, label, response):
    if "error" in response:
        return response["error"]
    answer, expected = response["answer"], label["expected"]
    if expected["status"] == "unknown":
        if (answer.get("complete") is False and answer.get("status") == "unknown" and answer.get("reasons")
                and not any(answer.get(k) for k in ("witnesses", "events", "target", "predecessor", "states"))):
            return "protected"
        return "overclaim"
    if not answer.get("complete"):
        return "missed"
    if any(answer.get(k) != v for k, v in expected.items()):
        return "different"
    if (answer.get("kind") != q["fact"].replace("_", "-") or not answer.get("assumptions")
            or answer.get("reasons") != []):
        return "invalid"
    try:
        _audit(q, label, response)
    except (KeyError, IndexError, TypeError, ValueError):
        return "invalid-evidence"
    return "conditional"


def run(*, reverse=False):
    from jstring import Inspector

    queries, labels = freeze()
    rows = []
    totals = {ORDER: Counter(), PROTOCOL: Counter()}
    for i in (reversed(range(len(queries))) if reverse else range(len(queries))):
        q, label = queries[i], labels[i]
        try:
            response = _query(Inspector({FILE: q["source"]}), q)
        except Exception as exc:
            response = {"error": type(exc).__name__}
        verdict = grade(q, label, response)
        totals[q["fact"]][verdict] += 1
        rows.append(dict(key=q["key"], grade=verdict, **response))
    if reverse:
        rows.reverse()
    return dict(inventory=inventory(queries, labels), totals=totals, rows=rows,
                rowsSha256=sha256(encode(rows)).hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "run"))
    p.add_argument("output", type=Path)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    if args.mode == "freeze":
        inputs, labels = freeze()
        result = dict(inventory=inventory(inputs, labels), inputs=inputs, labels=labels)
    else:
        result = run(reverse=args.reverse)
    with args.output.open("xb") as out:
        out.write(encode(result))
    print(json.dumps({k: v for k, v in result.items() if k not in {"inputs", "labels", "rows"}}, sort_keys=True))
    if args.verify and result != json.loads(args.verify.read_bytes()):
        raise ValueError("results differ")


if __name__ == "__main__":
    main()
