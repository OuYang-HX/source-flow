"""Registered source-order exercise. The label oracle enumerates finite event words."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "8348a260bb0461727da8f5f680e3808d157d496a0fd8947174c6c83949997622"
LABELS = "d391cd11d3c337621e392c34cc2879e12c338508648b3a5661d310b699b2a405"
BASE = "cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0"
_EXT = ("js", "ts", "tsx", "ets", "java", "py", "go", "c", "cpp")
_ASSUMPTIONS = ["intraprocedural statement paths", "independent condition outcomes",
                "ordinary continuation of atomic evaluations"]


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def digest(data):
    return sha256(encode(data)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def either(yes, no=()):
    return ("if", yes, no)


def loop(*body):
    return ("loop", body)


_PLANS = (
    ("x", "y"),
    ("x", "return", "y"),
    ("return", "x", "y"),
    (either(("x",)), "y"),
    (either(("x",), ("y",)),),
    (either(("x",), ("return",)), "y"),
    (either(("return",), ("x", "y")),),
    ("x", loop("y")),
    (loop("x"), "y"),
    (loop("x", "y"),),
    (loop(either(("x",), ("y",))),),
    (loop(either(("x", "break")), "y"),),
    (loop(either(("x", "return")), "y"),),
    (loop(either(("x",), ("continue",)), "y"),),
    (loop("x", either(("continue",)), "y"),),
    (loop(loop("x", "break"), "y"),),
    (loop(either(("break",)), "x"), "y"),
    (loop(either(("y", "break"), ("x", "continue"))),),
)


def _atom(token, laps):
    if isinstance(token, str):
        return {(token, "next")} if token in {"x", "y"} else {("", token)}
    if token[0] == "if":
        return words(token[1], laps) | words(token[2], laps)
    # Every loop has a nondeterministic test. The false edge can follow
    # any number of completed laps. A break consumes the innermost loop.
    body = words(token[1], laps)
    result = {("", "next")}
    prefixes = {""}
    for _ in range(laps):
        following = set()
        for prefix in prefixes:
            for suffix, control in body:
                word = prefix + suffix
                result.add((word, "return" if control == "return" else "next"))
                if control in {"continue", "next"}:
                    following.add(word)
        prefixes = following
    return result


def words(sequence, laps=3):
    paths = {("", "next")}
    for token in sequence:
        step = _atom(token, laps)
        paths = {(word, kind) for word, kind in paths if kind != "next"} | {
            (prefix + word, kind) for prefix, stop in paths if stop == "next" for word, kind in step}
    return paths


def observation(sequence, a, b, laps=3):
    examples = {}
    for word, _ in sorted(words(sequence, laps), key=lambda item: (len(item[0]), item)):
        for i, event in enumerate(word):
            if event == b:
                examples.setdefault((a in word[:i], b in word[:i]), word[:i + 1])

    def classify(repeated=None):
        found = {prior for prior, seen in examples if repeated is None or repeated == seen}
        if not found:
            return "unreachable"
        return "mixed" if len(found) == 2 else "all" if True in found else "none"

    return dict(status=classify(), firstVisit=classify(False), repeatVisit=classify(True),
                events=[dict(prior=p, repeated=r, word=w) for (p, r), w in sorted(examples.items())])


def _wrap(ext):
    if ext == "py":
        return "def mark(): pass\ndef stroke(): pass\ndef draw(active, openRow):\n", ""
    if ext == "java":
        return ("class Layout {\nstatic void mark() {}\nstatic void stroke() {}\n"
                "static void draw(boolean active, boolean openRow) {\n", "}\n}\n")
    if ext == "go":
        return ("package layout\nfunc mark() {}\nfunc stroke() {}\n"
                "func draw(active bool, openRow bool) {\n", "}\n")
    if ext in {"c", "cpp"}:
        return ("void mark(void) {}\nvoid stroke(void) {}\nvoid draw(int active, int openRow) {\n", "}\n")
    params = "active, openRow" if ext == "js" else "active: boolean, openRow: boolean"
    ret = "" if ext == "js" else ": void"
    return (f"function mark(){ret} {{}}\nfunction stroke(){ret} {{}}\nfunction draw({params}){ret} {{\n", "}\n")


def _render(ext, seq, index):
    file = "Sketch." + ext
    header, footer = _wrap(ext)
    src = bytearray((("# " if ext == "py" else "// ") + "排版\n" + header).encode())
    sites = {}
    end = "" if ext in {"py", "go"} else ";"
    assign = index % 3 == 0
    if assign:
        initial = ("size = 0" if ext == "py" else "size := 0" if ext == "go"
                   else "int size = 0" if ext in {"java", "c", "cpp"} else "let size = 0")
        src.extend(("    " + initial + end + "\n").encode())

    def emit(ops, depth):
        indent = "    " * depth
        for op in ops:
            src.extend(indent.encode())
            if isinstance(op, str):
                if op in {"x", "y"}:
                    start = len(src)
                    expr = (("size = 1" if op == "x" else "size = 2") if assign
                            else ("mark()" if op == "x" else "stroke()"))
                    src.extend((expr + end).encode())
                    whole = assign or (index + int(op == "y")) % 2 == 0
                    size = len(expr + end if whole else expr)
                    sites[op] = dict(file=file, line=src.count(b"\n") + 1,
                                     byteOffset=dict(start=start, end=start + size))
                    src.extend(b"\n")
                else:
                    src.extend((op + end + "\n").encode())
                continue
            test = op[0] == "if"
            keyword = "if" if test else "for" if ext == "go" else "while"
            guard = "active" if test else "openRow"
            if ext == "py":
                src.extend(f"{keyword} {guard}:\n".encode())
                emit(op[1], depth + 1)
                if test and op[2]:
                    src.extend((indent + "else:\n").encode())
                    emit(op[2], depth + 1)
                continue
            condition = guard if ext == "go" else "(" + guard + ")"
            src.extend(f"{keyword} {condition} {{\n".encode())
            emit(op[1], depth + 1)
            if test and op[2]:
                src.extend((indent + "} else {\n").encode())
                emit(op[2], depth + 1)
            src.extend((indent + "}\n").encode())

    emit(seq, 1)
    if assign and ext == "go":
        src.extend(b"    _ = size\n")
    src.extend(footer.encode())
    return src.decode(), sites


def _span(site):
    return [site["byteOffset"][name] for name in ("start", "end")]


def _controls(ext):
    source, sites = _render(ext, _PLANS[0], 1)
    a, b = _span(sites["x"]), _span(sites["y"])
    for policy in ("absent", "mapping", "wrong-file", "stale-a", "stale-b", "wrong-target"):
        yield source, a, b, policy, "contract"
    yield source, [a[0], a[0] + 4], b, "bound", "part"
    yield source, a, [b[0], b[0] + 6], "bound", "part"
    position = source.index("stroke")
    replacement = "mark()" if ext == "py" else "{ mark() }" if ext == "go" else "{ mark(); }"
    other = source[:position] + source[position:].replace("pass" if ext == "py" else "{}", replacement, 1)
    first = other.encode().index(b"mark()", other.encode().index(b"stroke"))
    shift = len(other) - len(source)
    yield other, [first, first + 6], [i + shift for i in b], "bound", "different-unit"
    extra = " " * 32768
    yield extra + source, [i + len(extra) for i in a], [i + len(extra) for i in b], "bound", "budget"


def freeze():
    pairs = []
    for ext in _EXT:
        for k, seq in enumerate(_PLANS, 1):
            source, sites = _render(ext, seq, k)
            for a, b in (("x", "y"), ("y", "x"), ("x", "x"), ("y", "y")):
                query = dict(file=sites[b]["file"], source=source, a=_span(sites[a]), b=_span(sites[b]),
                             policy="bound")
                label = dict(ext=ext, template=k, direction=a + b, predecessor=sites[a], target=sites[b],
                             **observation(seq, a, b))
                pairs.append((query, label))
        for source, a, b, policy, reason in _controls(ext):
            pairs.append((dict(file="Sketch." + ext, source=source, a=a, b=b, policy=policy),
                          dict(ext=ext, status="unknown", boundary=reason)))
    _require(len({digest(query) for query, _ in pairs}) == len(pairs), "duplicate query")
    inputs, labels = [], []
    for index, (query, label) in enumerate(sorted(pairs, key=lambda pair: digest(pair[0])), 1):
        inputs.append(dict(id=index, **query))
        labels.append(dict(id=index, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                sources=len({q["source"] for q in inputs}), templates=len(_PLANS),
                expected=Counter(x["status"] for x in labels),
                first=Counter(x["firstVisit"] for x in labels if "firstVisit" in x),
                repeat=Counter(x["repeatVisit"] for x in labels if "repeatVisit" in x),
                events=sum(len(x.get("events", ())) for x in labels))


def engine_digest():
    digestor = sha256()
    root = Path(__file__).resolve().parents[2] / "jstring"
    for path in sorted(root.rglob("*.py")):
        digestor.update(encode([path.relative_to(root).as_posix(),
                                sha256(path.read_text(encoding="utf-8").encode()).hexdigest()]))
    return digestor.hexdigest()


def _project(before, target):
    """Two external projections of the old public facts. Neither is a native verdict."""
    a, b = before["selectedBlock"], target["selectedBlock"]
    if not (before["complete"] and target["complete"]) or None in (a, b):
        return {"strict": "unknown", "derived": "unknown"}
    if not target["reachable"]:
        return {"strict": "unreachable", "derived": "unreachable"}
    if not before["reachable"]:
        return {"strict": "none", "derived": "none"}
    parent = target["immediateDominators"][b]
    while parent is not None:
        if parent == a:
            return {"strict": "all", "derived": "all"}
        parent = target["immediateDominators"][parent]
    # An independent projection using nonempty A -> B paths, including
    # positive-length cycles if A and B are the same syntax event.
    reachable = set()
    pending = [a]
    while pending:
        source = pending.pop()
        for edge in target["edges"]:
            if edge["from"] == source and edge["to"] not in reachable:
                reachable.add(edge["to"])
                pending.append(edge["to"])
    return {"strict": "unknown", "derived": "mixed" if b in reachable else "none"}


def _predict(query, baseline):
    from jstring import Inspector
    from jstring.structure import enclosing

    file, policy = query["file"], query["policy"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    a, b = (ev.exact_node(file, *query[key]) for key in ("a", "b"))
    if a is None or b is None:
        return {"missing": "no-root" if ev.root_of(file) is None else "no-exact-node"}

    def facts(name):
        return [view.at(file, *query[k], facts=name)["facts"][name] for k in ("a", "b")]

    if baseline:
        if enclosing(a) != enclosing(b) or policy != "bound":
            return {"missing": "outside-contract"}
        start = perf_counter_ns()
        projection = _project(*facts("dominance"))
        return dict(answer=projection, time=perf_counter_ns() - start)

    from jstring.dataflow import DataFlow
    from jstring.event_order import OrderContract, describe
    from jstring.typed_calls import TypedCalls

    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(b), ev.language_of(file))
    x, y = a, b
    if policy == "stale-a":
        x = Inspector(snapshot).evaluator.exact_node(file, *query["a"])
    if policy == "stale-b":
        y = Inspector(snapshot).evaluator.exact_node(file, *query["b"])
    request = OrderContract("Other." + file.split(".")[-1] if policy == "wrong-file" else file,
                            x if policy == "wrong-target" else y, x)
    if policy == "mapping":
        request = {}
    if policy == "absent":
        request = None
    start = perf_counter_ns()
    answer = describe(flow, file, b, unit, contract=request)
    elapsed = perf_counter_ns() - start
    row = dict(answer=json.loads(encode(answer)), time=elapsed)
    try:
        first, second = facts("control")
        row["graph"] = dict(a=first["selectedBlock"], b=second["selectedBlock"],
                            complete=first["complete"] and second["complete"],
                            edges=[[e["from"], e["to"]] for e in second["edges"]])
    except Exception as exc:
        row["graphError"] = type(exc).__name__
    return row


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input mismatch")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline mismatch")
    start = perf_counter_ns()
    rows, times = [], []
    for query in inputs:
        try:
            row = _predict(query, baseline)
        except Exception as exc:
            row = {"error": type(exc).__name__}
        if "time" in row:
            times.append(row.pop("time"))
        rows.append(dict(id=query["id"], **row))
    timing = dict(wallNs=perf_counter_ns() - start, calls=len(times), queryNs=sum(times),
                  maxNs=max(times, default=0))
    return dict(baseline=baseline, engine=engine, inputs=INPUTS, rows=rows), timing


def _check(label, row):
    fact, graph = row["answer"], row.get("graph", {})
    if fact["kind"] != "event-order":
        return "schema"
    status = fact["status"]
    if status == "unknown":
        valid = (fact["complete"] is False and fact["firstVisit"] == fact["repeatVisit"] == "unknown"
                 and fact["predecessor"] is fact["target"] is None and fact["reasons"]
                 and isinstance(fact["reasons"], list) and all(type(s) is str and s for s in fact["reasons"])
                 and fact["witnesses"] == fact["assumptions"] == [])
        if not valid:
            return "malformed-unknown"
        return "correct" if label["status"] == status else "unresolved"
    if label["status"] == "unknown":
        return "overclaim"
    if status != label["status"]:
        return "wrong-overall"
    if any(fact[k] != label[k] for k in ("firstVisit", "repeatVisit")):
        return "wrong-visit"
    if not (fact["complete"] is True and fact["assumptions"] == _ASSUMPTIONS
            and fact["reasons"] == [] and graph.get("complete") is True):
        return "incomplete"
    a, b = graph["a"], graph["b"]
    if (type(a) is not int or type(b) is not int or fact["target"] != dict(label["target"], block=b)
            or fact["predecessor"] != dict(label["predecessor"], block=a)):
        return "wrong-location"
    events = set()
    for witness in fact["witnesses"]:
        route = witness["blocks"]
        if (not isinstance(route, list) or not 2 <= len(route) <= 1024 or route[0] != 0 or route[-1] != b
                or not all(type(x) is int for x in route)
                or any([x, y] not in graph["edges"] for x, y in zip(route, route[1:]))
                or witness["prior"] is not (a in route[:-1]) or witness["repeated"] is not (b in route[:-1])):
            return "invalid-route"
        events.add((witness["prior"], witness["repeated"]))
    expected = {(e["prior"], e["repeated"]) for e in label["events"]}
    return "correct" if events == expected and len(events) == len(fact["witnesses"]) else "wrong-event-set"


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows = predictions["rows"]
    _require([r["id"] for r in rows] == [t["id"] for t in labels], "row mismatch")
    methods = ("strict", "derived") if predictions["baseline"] else ("order",)
    result = {}
    for method in methods:
        counts, by_status, by_language, misses = Counter(), Counter(), Counter(), []
        for label, row in zip(labels, rows):
            if method != "order" and label["status"] == "unknown":
                outcome = "outside-contract"
            elif "answer" not in row:
                outcome = row.get("missing", "error")
            elif method != "order":
                status = row["answer"][method]
                outcome = ("correct" if status == label["status"] else
                           "unresolved" if status == "unknown" else "wrong-overall")
            else:
                try:
                    outcome = _check(label, row)
                except (KeyError, TypeError, ValueError, IndexError):
                    outcome = "schema"
            counts[outcome] += 1
            by_status[label["status"] + "/" + outcome] += 1
            by_language[label["ext"] + "/" + outcome] += 1
            if outcome not in {"correct", "outside-contract"}:
                misses.append([label["id"], outcome])
        result[method] = dict(counts=counts, statuses=by_status, languages=by_language, misses=misses)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for name, paths in (("freeze", ["inputs", "labels"]), ("predict", ["inputs", "predictions"]),
                        ("score", ["labels", "predictions", "out"])):
        command = commands.add_parser(name)
        for field in paths:
            command.add_argument("--" + field, type=Path, required=True)
        if name == "predict":
            command.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def write(path, obj):
        with path.open("xb") as handle:
            handle.write(encode(obj))

    if args.stage == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "generator drift")
        write(args.inputs, inputs)
        write(args.labels, labels)
        report = summary(inputs, labels)
    elif args.stage == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        write(args.predictions, predictions)
        report = dict(engine=predictions["engine"], answers=digest(predictions), **timing)
    else:
        result = score(json.loads(args.labels.read_bytes()), json.loads(args.predictions.read_bytes()))
        write(args.out, result)
        report = {m: obj["counts"] for m, obj in result.items()}
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
