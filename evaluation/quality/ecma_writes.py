"""Independent first-event oracle for four ECMAScript-family classroom syntaxes."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from time import perf_counter_ns


INPUTS = "7614ada43c588901079cdd05adc6a9cc3ad79cfdf4faae40e6d8078198f894b0"
LABELS = "3536654f2ef0aaf20b3bd4bdb6a31e7c9efb500508fec64eec38134797bc9160"
_LANGUAGES = {"javascript": "js", "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_MARK = re.compile(rb"@([a-z][a-z0-9]*):([A-Za-z][A-Za-z0-9]*)")
_INITIAL = "let @d:gap = 2;"
_TAIL = "return @rt:gap;"


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def _require(ok, why):
    if not ok:
        raise ValueError(why)


# A fragment maps its possible first events to witness paths. Only a path
# ending in "next" may enter the following fragment. Decisions are independent.
def event(name):
    return {name: ()}


def _merge(*parts):
    result = {}
    for part in parts:
        for name, route in part.items():
            if name not in result or (len(route), route) < (len(result[name]), result[name]):
                result[name] = route
    return result


def _prefix(path, events):
    return {name: path + route for name, route in events.items()}


def then(first, second):
    if "next" not in first:
        return dict(first)
    return _merge({k: v for k, v in first.items() if k != "next"}, _prefix(first["next"], second))


def choice(test, yes, no):
    if type(test) is bool:
        return _prefix(("literal=true" if test else "literal=false",), yes if test else no)
    return _merge(_prefix((test + "=true",), yes), _prefix((test + "=false",), no))


def repeat(test, body, *, after=False):
    """Close a pre- or post-tested loop under independent guard outcomes.

    Any first event reachable after k read-free laps is already reachable on
    the initial lap or via an exit test. A repeatable clear lap also witnesses
    an infinite path. No simulation bound is required.
    """
    outcomes = {}
    for result, path in body.items():
        if result in {"next", "continue"}:
            complete_lap = _prefix((result, "back-edge"), event("cycle"))
            step = choice(test, complete_lap, event("next")) if after else complete_lap
        elif result == "break":
            step = _prefix(("break",), event("next"))
        else:
            step = event(result)
        outcomes = _merge(outcomes, _prefix(path, step))
    return outcomes if after else choice(test, outcomes, event("next"))


def _branch(action, side):
    if action == "read":
        return "return @r" + side + ":gap;", event("r" + side)
    if action == "overwrite":
        return "@w" + side + ":gap = 8;", event("w" + side)
    if action == "exit":
        return "return 1;", event("exit")
    return "const guide = 7;", event("next")


def _programs():
    """Source markers provide coordinates only. Independent summaries give the labels."""
    read, write, end, skip = map(event, ("r", "w", "exit", "next"))
    tail = event("rt")

    def row(group, code, events, *, initial=_INITIAL, void=False):
        return dict(group=group, code=initial + "\n  " + code, events=events, void=void)

    for source, events in (
        ("return @r:gap;", read),
        ("return 3;", end),
        ("@w:gap = 7; return gap;", write),
        ("const span = @r:gap; gap = 5; return span;", read),
        ("let span = 7; @w:gap = span; return gap;", write),
        ("gap = @r:gap + 4; return gap;", read),
        ("let spare = @r:gap, margin = gap; return spare + margin;", read),
        ("return (@r:gap + gap) * gap;", read),
        ("const span = 1; return span;", end),
        ("let margin = 4; margin = @r:gap; return margin;", read),
    ):
        yield row("linear", source, events)
    yield row("linear", "", end, void=True)
    yield row("linear", "return @r:copy;", read, initial="let gap = 2; const @d:copy = gap;")
    for suffix in ("@r:gap++;", "++@r:gap;", "@r:gap--;", "--@r:gap;", "@r:gap += 3;", "@r:gap -= 1;"):
        yield row("update", suffix + " return 9;", read)
    for initial in ("let gap = 1; @d:gap = 4;", "let gap = 3; @d:gap++;",
                    "let gap = 3; ++@d:gap;", "let gap = 2; @d:gap += 1;"):
        yield row("selected-update", "@w:gap = 5; return gap;", write, initial=initial)
        yield row("selected-update", "return @r:gap;", read, initial=initial)
    for left, right in product(("read", "overwrite", "exit", "pass"), repeat=2):
        yes, a = _branch(left, "a")
        no, b = _branch(right, "b")
        code = "if (active) {\n    " + yes + "\n  } else {\n    " + no + "\n  }\n  "
        # The common tail has no first-read role when neither arm can reach it uncut.
        if "pass" in {left, right}:
            code += _TAIL
        elif "overwrite" in {left, right}:
            code += "return gap;"
        yield row("arms", code, then(choice("active", a, b), tail))
    for code, proof in (
        ("if (active) return @r:gap; return 4;", choice("active", read, end)),
        ("if (active) @w:gap = 9;\n  " + _TAIL, then(choice("active", write, skip), tail)),
        ("if (active) return 2; if (dense) @w:gap = 4;\n  " + _TAIL,
         choice("active", end, choice("dense", write, tail))),
        ("if (@r:gap > 0) gap = 8; return 0;", read),
        ("return active ? @r:gap : 9;", choice("active", read, end)),
        ("return active ? @r:gap : @rt:gap + 1;", choice("active", read, tail)),
        ("@w:gap = active ? @r:gap : 3; return gap;", choice("active", read, write)),
        ("if (false) return gap; @w:gap = 1; return gap;", choice(False, read, write)),
        ("if (true) return @r:gap; return 0;", choice(True, read, end)),
    ):
        yield row("conditional", code, proof)
    for code, proof in (
        ("return (active && @r:gap > 0) ? 1 : 0;", choice("active", read, end)),
        ("return (active || @r:gap > 0) ? 1 : 0;", choice("active", end, read)),
        ("if (active && @r:gap > 0) return 1;\n  " + _TAIL, choice("active", read, tail)),
        ("if (active || @r:gap > 0) @w:gap = 5; return gap;", choice("active", write, read)),
        ("if (active && dense) @w:gap = 0;\n  " + _TAIL,
         choice("active", choice("dense", write, tail), tail)),
        ("if ((active || dense) && @r:gap > 0) return 1; return 0;",
         choice("active", read, choice("dense", read, end))),
        ("const flag = false && gap > 3; @w:gap = 8; return gap;", choice(False, read, write)),
        ("const flag = true && @r:gap > 3; return 1;", choice(True, read, end)),
    ):
        yield row("short-circuit", code, proof)
    stop, resume = event("break"), event("continue")
    for code, proof in (
        ("while (active) { continue; }\n  " + _TAIL, then(repeat("active", resume), tail)),
        ("while (active) { break; }\n  " + _TAIL, then(repeat("active", stop), tail)),
        ("while (active) { @w:gap = 0; }\n  " + _TAIL, then(repeat("active", write), tail)),
        ("while (active) { return @r:gap; }\n  " + _TAIL, then(repeat("active", read), tail)),
        ("while (active) { if (dense) break; }\n  " + _TAIL,
         then(repeat("active", choice("dense", stop, skip)), tail)),
        ("while (active) { if (dense) continue; @w:gap = 4; } return 0;",
         then(repeat("active", choice("dense", resume, write)), end)),
        ("while (active) { if (dense) return @r:gap; } return 0;",
         then(repeat("active", choice("dense", read, skip)), end)),
        ("while (@r:gap > 1) { break; } return 0;", read),
        ("do { @w:gap = 3; } while (active); return gap;", repeat("active", write, after=True)),
        ("do { if (dense) break; } while (active);\n  " + _TAIL,
         then(repeat("active", choice("dense", stop, skip), after=True), tail)),
        ("for (; active; ) { if (dense) break; @w:gap = 2; }\n  " + _TAIL,
         then(repeat("active", choice("dense", stop, write)), tail)),
        ("for (;;) { if (active) break; continue; }\n  " + _TAIL,
         then(repeat(True, choice("active", stop, resume)), tail)),
        ("while (false) { gap = 2; }\n  " + _TAIL, then(repeat(False, write), tail)),
    ):
        yield row("loop", code, proof)
    yield row("loop", "while (true) { continue; }", repeat(True, resume), void=True)
    for code, proof in (
        ("{ let gap = 9; gap++; }\n  " + _TAIL, tail),
        ("{ let gap = 8; return gap; }", end),
        ("if (dense) { const gap = 4; return gap; }\n  " + _TAIL, choice("dense", end, tail)),
        ("if (active) { let gap = 3; gap = 4; } @w:gap = 0; return gap;", write),
        ("if (active) { const gap = 3; return gap; } @w:gap = 3; return gap;", choice("active", end, write)),
        ("if (dense) { let gap = 9; gap++; } else { return @r:gap; } return 0;",
         choice("dense", end, read)),
    ):
        yield row("shadow", code, proof)
    for code, initial in (
        ("return @d:gap;", "let gap = 1;"),
        ("return list[0];", "const list = [1]; @d:list[0] = 7;"),
        ("const later = () => gap; return later();", _INITIAL),
        ("const later = () => 3; later(); return gap;", _INITIAL),
        ("try { return 0; } finally { gap = 3; }", _INITIAL),
    ):
        yield row("boundary", code, None, initial=initial)


def _render(program, language, template):
    typed = language != "javascript"
    params = "active: boolean, dense: boolean" if typed else "active, dense"
    result = (": void" if program["void"] else ": number") if typed else ""
    file = "Layout." + _LANGUAGES[language]
    prefix = "// 界面\nfunction offset(" + params + ")" + result + " {\n  "
    tagged = (prefix + program["code"].rstrip() + "\n}\n").encode()
    raw, marks, cursor = bytearray(), {}, 0
    for match in _MARK.finditer(tagged):
        raw.extend(tagged[cursor:match.start()])
        key, name = match[1].decode(), match[2]
        _require(key not in marks, "duplicate marker")
        start = len(raw)
        raw.extend(name)
        marks[key] = dict(file=file, line=raw.count(b"\n") + 1, byteOffset=dict(start=start, end=len(raw)))
        cursor = match.end()
    raw.extend(tagged[cursor:])
    _require(b"@" not in raw and "d" in marks, "unresolved source marker")
    origin = marks.pop("d")
    span = [origin["byteOffset"][k] for k in ("start", "end")]
    query = dict(file=file, source=raw.decode(), span=span)
    proof = program["events"]
    label = dict(language=language, family=program["group"], template=template, origin=origin)
    if proof is None:
        _require(not marks, "unexpected evidence on boundary")
        return query, dict(label, status="unknown", witnesses=[])
    _require(set(proof) - {"exit", "cycle"} == set(marks) and proof, "inconsistent first events")
    witnesses = []
    for token in sorted(proof):
        kind = "read" if token.startswith("r") else "overwrite" if token.startswith("w") else token
        witnesses.append(dict(kind=kind, route=proof[token], site=marks.get(token)))
    reads = sum(w["kind"] == "read" for w in witnesses)
    status = "never" if not reads else "must" if reads == len(witnesses) else "may"
    return query, dict(label, status=status, witnesses=witnesses)


def freeze():
    samples = [_render(program, language, i) for i, program in enumerate(_programs(), 1)
               for language in _LANGUAGES]
    _require(len({digest(query) for query, _ in samples}) == len(samples), "duplicate input")
    inputs, labels = [], []
    for index, (query, label) in enumerate(sorted(samples, key=lambda item: digest(item[0])), 1):
        inputs.append(dict(id=index, **query))
        labels.append(dict(id=index, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(labels),
                templates=len({l["template"] for l in labels}), sources=len({q["source"] for q in inputs}),
                families=Counter(l["family"] for l in labels), expected=Counter(l["status"] for l in labels),
                witnesses=Counter(w["kind"] for l in labels for w in l["witnesses"]))


def _predict(inputs, factory):
    """Consume only neutral inputs. Preserve first results independently of repeat mutations."""
    _require(digest(inputs) == INPUTS, "changed inputs")
    rows, timing = [], Counter()
    for query in inputs:
        file, span = query["file"], query["span"]
        row = dict(id=query["id"])
        try:
            start = perf_counter_ns()
            view = factory({file: query["source"]})
            timing["buildNs"] += perf_counter_ns() - start
            for field in ("first", "repeat"):
                start = perf_counter_ns()
                answer = view.at(file, *span, facts="uses")["facts"]["uses"]
                timing[field + "Ns"] += perf_counter_ns() - start
                raw = encode(answer)
                row[field] = json.loads(raw)
                if field == "first":
                    timing["bytes"] += len(raw)
        except Exception as exc:
            row["exception"] = type(exc).__name__
        rows.append(row)
    return dict(inputs=INPUTS, rows=rows), timing


def _index(n):
    return type(n) is int and n >= 0


def _position(site):
    offset = site["byteOffset"]
    start, end = offset["start"], offset["end"]
    _require(type(site["file"]) is str and _index(site["line"]) and site["line"] > 0
             and _index(start) and _index(end) and end > start, "invalid coordinates")
    return (site["file"], site["line"], start, end)


def _reference(site):
    _require(all(_index(site[k]) for k in ("id", "slot", "block")), "invalid graph reference")
    return _position(site)


def _extract(answer):
    status = answer["status"]
    _require(answer["kind"] == "local-write-uses" and status in {"must", "never", "may", "unknown"}
             and answer["complete"] is (status != "unknown"), "invalid fact envelope")
    if status == "unknown":
        reasons = answer["reasons"]
        _require(isinstance(reasons, list) and reasons and all(type(x) is str and x for x in reasons),
                 "missing reason for unknown")
        return status, None, set()
    origin = answer["definition"]
    at = _reference(origin)
    reads, stops = answer["firstUses"], answer["stops"]
    _require(isinstance(reads, list) and isinstance(stops, list)
             and bool(reads) == (status != "never") and bool(stops) == (status != "must"),
             "evidence inconsistent with status")
    endpoints = set()
    for read in reads:
        _require(read["slot"] == origin["slot"], "wrong read slot")
        endpoints.add(("read", *_reference(read)))
    for stop in stops:
        kind = stop["kind"]
        if kind == "overwrite":
            _require(_index(stop["definition"]), "invalid overwrite reference")
            endpoints.add((kind, *_position(stop)))
        else:
            _require(kind in {"cycle", "exit"}, "invalid terminal event")
            endpoints.add((kind,))
    return status, at, endpoints


def _expected(label):
    return {(w["kind"], *_position(w["site"])) if w["site"] else (w["kind"],)
            for w in label["witnesses"]}


def project(label, row):
    if "exception" in row:
        return dict(outcome="exception")
    if "first" not in row or "repeat" not in row:
        return dict(outcome="missing")
    if encode(row["first"]) != encode(row["repeat"]):
        return dict(outcome="unstable")
    try:
        actual, anchor, witnesses = _extract(row["first"])
    except (KeyError, TypeError, ValueError):
        return dict(outcome="invalid")
    expected = label["status"]
    if actual == "unknown":
        return dict(actual=actual, outcome="protected" if expected == "unknown" else "unresolved")
    if expected == "unknown":
        return dict(actual=actual, outcome="unexpected")
    targets = _expected(label)
    same_origin = anchor == _position(label["origin"])
    if actual != expected:
        outcome = "wrong-status"
    elif not same_origin:
        outcome = "wrong-origin"
    elif targets != witnesses:
        outcome = "wrong-events"
    else:
        outcome = "matched"
    return dict(actual=actual, outcome=outcome, sameOrigin=same_origin,
                missed=sorted(targets - witnesses), extra=sorted(witnesses - targets))


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "different experiment")
    rows = []
    for label, row in zip(labels, predictions["rows"], strict=True):
        _require(_index(row["id"]) and row["id"] == label["id"], "missing or reordered answer")
        rows.append(dict(id=label["id"], language=label["language"], family=label["family"],
                         expected=label["status"], **project(label, row)))
    return dict(labels=LABELS, predictions=digest(predictions), rows=rows,
                groups=Counter(f"{r['language']}/{r['expected']}/{r['outcome']}" for r in rows))


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, options in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                          ("score", "labels predictions out")):
        command = commands.add_parser(name)
        for option in options.split():
            command.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.command == "predict":
        from jstring import Inspector

        predictions, timing = _predict(json.loads(args.inputs.read_bytes()), Inspector)
        _save(args.predictions, predictions)
        report = dict(predictions=digest(predictions), timing=timing)
    else:
        report = score(json.loads(args.labels.read_bytes()), json.loads(args.predictions.read_bytes()))
        _save(args.out, report)
        report = {k: v for k, v in report.items() if k != "rows"}
    print(encode(report).decode(), end="")


if __name__ == "__main__":
    main()
