"""Independent finite-state rehearsal exercises over inert source strings."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "8834aa5807123719aaf33c3ef5acdf3bbbe49f903b5df49f6a6b86ac8df8c725"
LABELS = "371843b1ffbbfe29301a36db528afa3610136de6b3bd1a2c433e7395dac3b17f"
BASE = "155ae25121c718f2f9a6d940e75f36a3ee3aa4a86efbe9aa4c1e357942d67e7c"
_EXT = ("js", "ts", "tsx", "ets", "java", "py", "go", "c", "cpp")
_ASSUMPTIONS = ["intraprocedural statement paths", "independent condition outcomes",
                "ordinary continuation of atomic evaluations"]


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def branch(yes, no=()):
    return ("if", tuple(yes), tuple(no))


def loop(*steps):
    return ("while", steps)


_PLANS = (
    ("a", "b", "t"),
    ("t", "b", "a"),
    ("a", "r", "t", "b"),
    (branch("ar", "b"), "t"),
    (branch("a", "b"), "t", "r"),
    (branch("at", "br"), "s"),
    (branch("a"), branch("b"), "t"),
    (loop("a", "b"), "t"),
    (loop("a", "t", "b"),),
    (loop(branch("ac", "t"), "b"),),
    (loop("a", branch("bk", "t")),),
    (loop(branch("a", "b"), "t", branch("r")),),
    ("b", loop(branch("r", "a"), "t"), "s"),
    (loop("a", loop("b", branch("k"), "t")),),
    (loop(loop("a", "c"), "t"), "b"),
    (loop(branch("tc", "a"), "b", "k"),),
    (("forever", ("a", "t", "b")),),
)
_TRANSFER = {"r": "return", "s": "return", "c": "continue", "k": "break"}
_CALL = {"a": "tap()", "b": "rest()", "t": "pose()"}
_THREE = {"b": (2, 1, 0), "t": (0, 0, 2), "a": (1, 2, 0)}
_FOUR = {"a": (1, 2, 3, 0), "b": (1, 0, 3, 2), "t": (0, 0, 1, 1),
         "r": (3, 3, 3, 3), "s": (0, 0, 0, 0), "c": (3, 0, 1, 2), "k": (2, 2, 2, 2)}


def observations(plan, table, initial, target):
    """Compose sets of structured outcomes. No parser, graph or lap bound."""
    def sequence(steps, entry):
        normal, returns, breaks, continues, visits = set(entry), set(), set(), set(), set()
        for step in steps:
            if isinstance(step, str):
                next_ = set()
                for value, seen in normal:
                    result = table[step][value] if step in table else value
                    if step == target:
                        visits.add((value, result, seen))
                    next_.add((result, seen or step == target))
                if step in _TRANSFER:
                    {"r": returns, "s": returns, "k": breaks, "c": continues}[step].update(next_)
                    next_ = set()
                normal = next_
            elif step[0] == "if":
                yes = sequence(step[1], normal)
                no = sequence(step[2], normal)
                normal = yes[0] | no[0]
                returns |= yes[1] | no[1]
                breaks |= yes[2] | no[2]
                continues |= yes[3] | no[3]
                visits |= yes[4] | no[4]
            else:
                # Close the loop-head set under normal and continue outcomes.
                heads = normal
                while True:
                    done, leave, stop, again, recorded = sequence(step[1], heads)
                    more = (done | again) - heads
                    if not more:
                        break
                    heads |= more
                normal = stop | (heads if step[0] == "while" else set())
                returns |= leave
                visits |= recorded
        return normal, returns, breaks, continues, visits

    normal, returned, breaks, continues, found = sequence(plan, {(initial, False)})
    _require(not breaks and not continues, "unbound transfer")
    if target is None:
        found = {(value, value, False) for value, _ in normal | returned}
    return sorted(found)


def _site(file, buffer, start, end):
    return dict(file=file, line=buffer.count(b"\n", 0, start) + 1, byteOffset=dict(start=start, end=end))


def _render(ext, plan, *, calls=False, padding=0):
    file = "Stage." + ext
    py, go = ext == "py", ext == "go"
    end = "" if py or go else ";"
    prefix = (" " * padding + ("# " if py else "// ") + "排练\n")
    if py:
        prefix += "def tap(): pass\ndef rest(): pass\ndef pose(): pass\ndef start(): tap()\n"
        head = "def perform(more, side, beat):"
    elif go:
        prefix += "package rehearsal\nfunc tap() {}\nfunc rest() {}\nfunc pose() {}\nfunc start() { tap() }\n"
        head = "func perform(more bool, side bool, beat int) {"
    elif ext == "java":
        prefix += ("class Stage {\nstatic void tap() {}\nstatic void rest() {}\nstatic void pose() {}\n"
                   "static void start() { tap(); }\n")
        head = "static void perform(boolean more, boolean side, int beat) {"
    elif ext in {"c", "cpp"}:
        prefix += "void tap(void) {}\nvoid rest(void) {}\nvoid pose(void) {}\nvoid start(void) { tap(); }\n"
        head = "void perform(int more, int side, int beat) {"
    else:
        annotation = "" if ext == "js" else ": void"
        prefix += "".join(f"function {name}(){annotation} {{}}\n" for name in ("tap", "rest", "pose"))
        prefix += f"function start(){annotation} {{ tap(); }}\n"
        params = "more, side, beat" if ext == "js" else "more: boolean, side: boolean, beat: number"
        head = f"function perform({params}){annotation} {{"
    src = bytearray(prefix.encode())
    first = len(src)
    warmup = src.rindex(b"tap()")
    places = {"other": _site(file, src, warmup, warmup + 5)}
    src.extend((head + "\n").encode())

    def emit(items, depth):
        indent = "    " * depth
        for item in items:
            src.extend(indent.encode())
            if isinstance(item, str):
                begin = len(src)
                if item in _TRANSFER:
                    expr = _TRANSFER[item]
                elif calls and item in _CALL:
                    expr = _CALL[item]
                else:
                    expr = "beat = " + {"a": "1", "b": "2", "t": "3"}.get(item, "0")
                src.extend((expr + end).encode())
                if item != "gap":
                    _require(item not in places, "duplicate marker")
                    finish = begin + len(expr) if calls and item in {"a", "t"} else len(src)
                    places[item] = _site(file, src, begin, finish)
                src.extend(b"\n")
                continue
            test = item[0] == "if"
            word = "if" if test else "for" if go else "while"
            condition = "side" if test else "more"
            if py:
                _require(item[0] != "forever", "need an explicit no-test form")
                src.extend(f"{word} {condition}:\n".encode())
                emit(item[1], depth + 1)
                if test and item[2]:
                    src.extend((indent + "else:\n").encode())
                    emit(item[2], depth + 1)
            else:
                if item[0] == "forever":
                    opening = "for" if go else "for (;;)"
                else:
                    opening = word + " " + (condition if go else "(" + condition + ")")
                src.extend((opening + " {\n").encode())
                emit(item[1], depth + 1)
                if test and item[2]:
                    src.extend((indent + "} else {\n").encode())
                    emit(item[2], depth + 1)
                src.extend((indent + "}\n").encode())

    emit(plan, 1)
    if not py:
        src.extend(b"}\n")
    last = len(src) - 1
    places["function"] = _site(file, src, first, last)
    places["exit"] = _site(file, src, last, last)
    if ext == "java":
        src.extend(b"}\n")
    return src.decode(), places


def _request(rendered, table, initial, allowed, phase, target):
    src, places = rendered
    anchor = places[target or "function"]
    return dict(source=src, file=anchor["file"], target=anchor["byteOffset"], phase=phase, policy="bound",
                events=[places[k]["byteOffset"] for k in table], transitions=[list(t) for t in table.values()],
                initial=initial, allowed=list(allowed))


def _exercise(ext, plan, rendered, table, initial, allowed, phase, target, *, comparison=False):
    query = _request(rendered, table, initial, allowed, phase, target)
    places = rendered[1]
    visits = observations(plan, table, initial, target)
    before = sorted({a for a, _, _ in visits})
    after = sorted({b for _, b, _ in visits})
    states = after if phase == "after" else before
    decisions = {x in allowed for x in states}
    status = ("unreachable" if not states else "mixed" if len(decisions) == 2 else
              "all" if True in decisions else "none")
    label = dict(ext=ext, comparison=comparison, phase=phase, status=status, states=states,
                 before=before, after=after, visits=[list(v) for v in visits],
                 events=[places[k] for k in table], target=places[target or "exit"],
                 transitions=query["transitions"], initial=initial)
    return query, label


def _modeled(ext):
    for i, plan in enumerate(_PLANS, 1):
        if ext == "py" and i == len(_PLANS):
            continue
        rendered = _render(ext, plan, calls=i % 2 == 1)
        yield _exercise(ext, plan, rendered, {"a": (1, 1)}, 0, (1,), "before", "t", comparison=True)
        for phase in ("before", "after", "exit"):
            yield _exercise(ext, plan, rendered, _THREE, 1, (2, 0), phase, None if phase == "exit" else "t")
        table = {k: row for k, row in _FOUR.items() if k in rendered[1]}
        yield _exercise(ext, plan, rendered, table, 0, (0, 3), "exit", None)
        for key in sorted(_TRANSFER.keys() & table.keys()):
            yield _exercise(ext, plan, rendered, table, 0, (1, 2), "after", key)
    # Distinct byte ranges, including multiple occurrences of identical text.
    steps = tuple("frame" + str(i) for i in range(16))
    table = {k: (0,) for k in reversed(steps)}
    yield _exercise(ext, steps, _render(ext, steps), table, 0, (), "after", steps[-1])
    plan = (loop("a", "t"),)
    yield _exercise(ext, plan, _render(ext, plan), {"a": (1, 2, 3, 4, 5, 6, 7, 0)}, 0, (7,), "before", "t")
    plan = (loop(branch("t"), "a", *(["gap"] * 150)),)
    yield _exercise(ext, plan, _render(ext, plan), {"a": (1, 2, 3, 0)}, 0, (1, 2), "before", "t")


def _controls(ext):
    rendered = _render(ext, _PLANS[0], calls=True)
    sites = rendered[1]
    base = _request(rendered, _THREE, 1, (0,), "before", "t")
    for policy in ("absent", "mapping", "wrong-file", "wrong-node", "stale-node", "stale-event"):
        yield dict(base, policy=policy), "contract"
    for edit in (
        dict(initial=True), dict(initial=-1), dict(allowed=[1, 1]), dict(allowed=[3]),
        dict(transitions=[[0, 1], [0], [1, 0]]), dict(transitions=[[0], [0]]),
        dict(transitions=[[0, 1], [0, 1], [0, 2]]), dict(transitions=[[0, 1], [0, 1], [0, False]]),
        dict(phase="exit"), dict(phase="visit"), dict(target=sites["function"]["byteOffset"]),
        dict(events=[], transitions=[]), dict(events=[base["events"][0]] * 3),
    ):
        yield dict(base, **edit), "shape"
    part = dict(base["target"], end=base["target"]["start"] + 4)
    for anchor, name in ((part, "partial-event"), (sites["other"]["byteOffset"], "foreign-function")):
        yield dict(base, events=base["events"][:2] + [anchor]), name
    yield dict(base, target=part), "partial-target"
    yield dict(base, phase="exit", target=sites["function"]["byteOffset"], policy="stale-node"), "exit-tree"
    yield dict(base, transitions=[list(range(9))] * 3), "state-limit"
    steps = tuple("frame" + str(i) for i in range(17))
    yield _request(_render(ext, steps), {x: (0,) for x in steps}, 0, (0,), "before", steps[1]), "event-limit"
    for name, plan, padding in (
        ("source-limit", ("a", "t"), 17000),
        ("graph-limit", ("a", *(["gap"] * 260), "t"), 0),
        ("route-limit", (loop(branch("t"), "a", *(["gap"] * 150)),), 0),
    ):
        out = _render(ext, plan, padding=padding)
        yield _request(out, {"a": (1, 2, 3, 4, 5, 6, 7, 0)}, 0, (1,), "before", "t"), name


def freeze():
    pairs = []
    for ext in _EXT:
        pairs.extend(_modeled(ext))
        for query, reason in _controls(ext):
            pairs.append((query, dict(ext=ext, status="unknown", boundary=reason)))
    _require(len({digest(q) for q, _ in pairs}) == len(pairs), "duplicate request")
    inputs, labels = [], []
    for index, (query, label) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=index, **query))
        labels.append(dict(id=index, **label))
    return inputs, labels


def summary(inputs, labels):
    modeled = [x for x in labels if "visits" in x]
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(labels), modeled=len(modeled),
                sources=len({q["source"] for q in inputs}), phases=Counter(x["phase"] for x in modeled),
                expected=Counter(x["status"] for x in labels), comparison=sum(x["comparison"] for x in modeled),
                witnesses=sum(len(x["visits"]) for x in modeled),
                repeated=sum(bool(v[2]) for x in modeled for v in x["visits"]))


def engine_digest():
    root = Path(__file__).resolve().parents[2] / "jstring"
    result = sha256()
    for path in sorted(root.rglob("*.py")):
        content = sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        result.update(encode([path.relative_to(root).as_posix(), content]))
    return result.hexdigest()


def _read(query, baseline):
    from jstring import Inspector

    if baseline and not (query["policy"] == "bound" and query["transitions"] == [[1, 1]]
                         and query["phase"] == "before" and query["initial"] == 0 and query["allowed"] == [1]):
        return dict(missing="outside-comparison")
    file, policy = query["file"], query["policy"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    spans = [query["target"], *query["events"]]
    locations = [ev.exact_node(file, p["start"], p["end"]) for p in spans]
    if any(n is None for n in locations):
        return dict(missing="parse-gap" if ev.root_of(file) is None else "no-exact-node")
    if baseline:
        start = perf_counter_ns()
        answer = view.assess(file, **query["target"], fact="event_order", contract={"predecessor": spans[1]})
        return dict(fact=answer["facts"]["event_order"], elapsed=perf_counter_ns() - start)

    from jstring.dataflow import DataFlow
    from jstring.event_protocol import ProtocolContract, describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    node = locations[0]
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    if policy in {"stale-node", "stale-event"}:
        i = 0 if policy == "stale-node" else -1
        locations[i] = Inspector(snapshot).evaluator.exact_node(file, **spans[i])
    req = ProtocolContract("Other." + file.split(".")[-1] if policy == "wrong-file" else file,
                           locations[1] if policy == "wrong-node" else locations[0], tuple(locations[1:]),
                           tuple(map(tuple, query["transitions"])), query["initial"], tuple(query["allowed"]),
                           query["phase"])
    if policy == "absent":
        req = None
    if policy == "mapping":
        req = {}
    start = perf_counter_ns()
    fact = describe(flow, file, node, unit, contract=req)
    row = dict(elapsed=perf_counter_ns() - start, fact=json.loads(encode(fact)))
    try:
        row["repeat"] = json.loads(encode(describe(flow, file, node, unit, contract=req)))
        if fact.get("complete"):
            controls = [view.at(file, **p, facts="control")["facts"]["control"] for p in spans]
            graph = controls[0]
            row["graph"] = dict(complete=all(c["complete"] for c in controls),
                                selected=[c["selectedBlock"] for c in controls],
                                exit=graph["blocks"][1],
                                edges=[[e["from"], e["to"]] for e in graph["edges"]])
    except Exception as exc:
        row["auditError"] = type(exc).__name__
    return row


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input mismatch")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline mismatch")
    start = perf_counter_ns()
    rows, times = [], []
    for query in inputs:
        try:
            row = _read(query, baseline)
        except Exception as exc:
            row = dict(error=type(exc).__name__)
        if "elapsed" in row:
            times.append(row.pop("elapsed"))
        rows.append(dict(id=query["id"], **row))
    return (dict(rows=rows, inputs=INPUTS, engine=engine, baseline=baseline),
            dict(wallNs=perf_counter_ns() - start, calls=len(times), firstNs=sum(times)))


def _reference(label, fact):
    if not fact["complete"]:
        return "unresolved"
    visits = sorted([int(w["prior"]), int(w["prior"]), w["repeated"]] for w in fact["witnesses"])
    return ("correct" if label["status"] == fact["status"] and encode(visits) == encode(label["visits"])
            else "wrong-order")


def _audit(label, graph, fact):
    target, *events = graph["selected"]
    if not graph["complete"] or not all(type(i) is int for i in (target, *events)):
        return "incomplete-control"
    if label["phase"] == "exit":
        end = graph["exit"]
        if (target != 0 or end["kind"] != "exit" or end["id"] != 1
                or any(end[k] != label["target"][k] for k in ("line", "byteOffset"))):
            return "wrong-exit"
        target = 1
    if (len(set(events)) != len(events) or len(events) != len(label["events"])
            or encode(fact["target"]) != encode(dict(label["target"], block=target))
            or encode(fact["events"]) != encode([dict(e, block=i) for e, i in zip(label["events"], events)])):
        return "wrong-anchor"
    table = dict(zip(events, label["transitions"], strict=True))
    edges = set(map(tuple, graph["edges"]))
    visits, budget = [], 8192
    for w in fact["witnesses"]:
        route = w["blocks"]
        budget -= len(route)
        if (type(route) is not list or not 2 <= len(route) <= 4096 or budget < 0
                or route[0] != 0 or route[-1] != target or any(type(v) is not int for v in route)
                or any((a, b) not in edges for a, b in zip(route, route[1:]))):
            return "invalid-route"
        state = label["initial"]
        for vertex in route[:-1]:
            if vertex in table:
                state = table[vertex][state]
        following = table[target][state] if target in table else state
        found = [state, following, target in route[:-1]]
        if encode(found) != encode([w["before"], w["after"], w["repeated"]]):
            return "incorrect-replay"
        visits.append(found)
    return "correct" if sorted(visits) == label["visits"] else "wrong-visit-set"


def _check(label, row):
    fact = row["fact"]
    if encode(fact) != encode(row["repeat"]):
        return "unstable"
    if fact["kind"] != "event-protocol":
        return "schema"
    if fact["status"] == "unknown":
        if not (fact["complete"] is False and fact["phase"] == "unknown" and fact["target"] is None
                and type(fact["reasons"]) is list and fact["reasons"]
                and all(type(r) is str and r for r in fact["reasons"])
                and all(fact[k] == [] for k in ("states", "before", "after", "assumptions", "events", "witnesses"))):
            return "malformed-unknown"
        return "correct" if label["status"] == "unknown" else "unresolved"
    if label["status"] == "unknown":
        return "overclaim"
    if not (fact["complete"] is True and fact["assumptions"] == _ASSUMPTIONS and fact["reasons"] == []
            and type(fact["witnesses"]) is list):
        return "schema"
    for key in ("phase", "status", "states", "before", "after"):
        if encode(fact[key]) != encode(label[key]):
            return "wrong-" + key
    return _audit(label, row["graph"], fact)


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows, old = predictions["rows"], predictions["baseline"]
    _require([r["id"] for r in rows] == [y["id"] for y in labels], "row mismatch")
    counts, groups, comparison, languages, misses = Counter(), Counter(), Counter(), Counter(), []
    for label, row in zip(labels, rows):
        try:
            if old and not label.get("comparison"):
                outcome = "outside-comparison"
            elif "fact" not in row:
                outcome = row.get("missing", "exception")
            elif old:
                outcome = _reference(label, row["fact"])
            else:
                outcome = _check(label, row)
        except (TypeError, ValueError, KeyError, IndexError):
            outcome = "schema"
        counts[outcome] += 1
        groups["/".join((label.get("phase", label.get("boundary")), label["status"], outcome))] += 1
        languages[label["ext"] + "/" + outcome] += 1
        if label.get("comparison"):
            comparison[outcome] += 1
        if outcome not in {"correct", "outside-comparison"}:
            misses.append([label["id"], outcome])
    return dict(outcomes=counts, comparison=comparison, groups=groups, languages=languages, misses=misses)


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
        report = dict(outcomes=result["outcomes"], comparison=result["comparison"])
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
