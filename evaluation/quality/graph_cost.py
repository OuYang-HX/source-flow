"""Paired drawing measurements. No engine dependency at import or replay."""
import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from .transfer_cost import CASES, FILE, PHASES, RUNS, WARM, _drawing

FACT = {"A": "input_transfer", "B": "transfer_graph"}
RELATIONS = ("entry", "other", "literal")


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf8")


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _schedule(case, text, spans):
    digest = _hash(text.encode())
    for trial in range(WARM + RUNS):
        for arm in ("BA" if trial % 2 else "AB"):
            yield dict(protocol="drawing-pair-40-v1", file=FILE, case=list(case),
                       source_sha256=digest, spans=spans, trial=trial,
                       warmup=trial < WARM, arm=arm)


def _trial(Inspector, Request, text, spans, fact):
    def ask(key):
        start, end = spans[key]
        return Request(FILE, *spans["ink"], fact,
                       dict(entry=dict(file=FILE, start=start, end=end)))

    first, move = ask("color"), ask("pen")
    files = {FILE: text}
    ticks = [perf_counter_ns()]
    view = Inspector(files)
    ticks.append(perf_counter_ns())
    a = view.decide(first)
    ticks.append(perf_counter_ns())
    b = view.decide(first)
    ticks.append(perf_counter_ns())
    c = view.decide(move)
    ticks.append(perf_counter_ns())
    return ticks, [(d.reason.value, d.answer["facts"][fact]) for d in (a, b, c)]


def _record(arm, phase, reason, fact, seen):
    blob = _encode(fact)
    digest = _hash(blob)
    if arm == "A":
        nodes = edges = None
        paths = counts = None
        if fact["status"] == "solved":
            totals = Counter(route["relation"] for route in fact["routes"])
            paths = str(len(fact["routes"]))
            counts = {key: str(totals[key]) for key in RELATIONS}
    else:
        nodes = len(fact["nodes"])
        edges = sum(len(node.get("choices", [])) for node in fact["nodes"])
        paths, counts = fact.get("pathCount"), fact.get("relationCounts")
    result = dict(phase=phase, reason=reason, status=fact["status"],
                  comparison=fact["comparison"], complete=fact["complete"],
                  reasons=fact["reasons"], pathCount=paths, relationCounts=counts,
                  nodes=nodes, edges=edges, evidence_bytes=len(blob), evidence_sha256=digest)
    key = arm, phase, digest
    if key not in seen:
        result["evidence"] = fact
        seen.add(key)
    return result


def collect(Inspector, Request, path):
    with Path(path).open("xb") as output:
        for case in CASES:
            text, spans, _ = _drawing(*case)
            seen = set()
            for header in _schedule(case, text, spans):
                arm = header["arm"]
                ticks, answers = _trial(Inspector, Request, text, spans, FACT[arm])
                results = [_record(arm, phase, reason, fact, seen)
                           for phase, (reason, fact) in zip(PHASES[1:], answers, strict=True)]
                row = dict(header, ticks_ns=ticks, results=results)
                output.write(_encode(dict(row, sha256=_hash(_encode(row)))) + b"\n")
                output.flush()
                del answers, results, row


def _position(site):
    _check(Path(site["file"]).resolve() == Path(FILE).resolve(), "foreign site")
    offset = site["byteOffset"]
    pair = offset["start"], offset["end"]
    _check(all(type(x) is int for x in pair), "non-integer position")
    return pair


def _graph(fact, levels):
    nodes = {}
    for node in fact["nodes"]:
        key = node["id"]
        _check(type(key) is int and key >= 0 and key not in nodes, "node id")
        nodes[key] = node
    _check(type(fact["root"]) is int and fact["root"] == 0, "root")
    reached = set()

    def visit(key, calls):
        _check(type(key) is int and key in nodes, "edge target")
        reached.add(key)
        node = nodes[key]
        if len(calls) == len(levels):
            _check("choices" not in node, "long path")
            yield node["relation"], _position(node["origin"]), calls
            return
        choices = node["choices"]
        _check(isinstance(choices, list) and choices and
               not {"relation", "origin"}.intersection(node), "branch")
        for choice in choices:
            steps = choice["steps"]
            _check(isinstance(steps, list) and len(steps) == 1, "step count")
            call = _position(steps[0]["call"])
            yield from visit(choice["to"], calls + (call,))

    yield from visit(0, ())
    _check(reached == nodes.keys(), "unreachable node")


def _validate(arm, phase, fact, spans, levels):
    solved = fact["status"] == "solved"
    moved = phase == "move"
    relation = "other" if moved else "entry"
    comparison = "no-copy" if moved else "all-copies"
    reasons = fact["reasons"]
    _check(fact["status"] in ("solved", "unsupported", "exhausted")
           and fact["complete"] is solved
           and fact["comparison"] == (comparison if solved else "unknown")
           and isinstance(reasons, list) and all(type(x) is str for x in reasons)
           and bool(reasons) != solved, "outcome")
    fields = {"root", "pathCount", "relationCounts"}
    if arm == "B":
        _check(fact["kind"] == "transfer-graph" and isinstance(fact["nodes"], list)
               and "routes" not in fact and isinstance(fact["assumptions"], list), "graph")
        if not solved:
            _check(not fact["nodes"] and fields.isdisjoint(fact), "partial graph")
            return
        routes = _graph(fact, levels)
    else:
        _check(isinstance(fact["routes"], list) and
               (fields | {"nodes"}).isdisjoint(fact), "routes")
        if not solved:
            _check(not fact["routes"], "partial routes")
            return
        routes = ((r["relation"], _position(r["origin"]),
                   tuple(map(_position, r["calls"]))) for r in fact["routes"])
    expected = Counter(product(*levels))
    if arm == "B":
        n = str(sum(expected.values()))
        _check(fact["pathCount"] == n and fact["relationCounts"] ==
               {key: n if key == relation else "0" for key in RELATIONS}, "counts")
    for label, origin, calls in routes:
        _check(label == relation and origin == tuple(spans["color"])
               and expected[calls] > 0, "unexpected route")
        expected[calls] -= 1
    _check(not any(expected.values()), "missing route")


def _replay(result, arm, phase, spans, levels, cache):
    key = arm, phase, result["evidence_sha256"]
    if key not in cache:
        fact = result["evidence"]
        _validate(arm, phase, fact, spans, levels)
        expected = _record(arm, phase, fact["status"], fact, set())
        _check(_encode(expected) == _encode(result), "first evidence")
        del expected["evidence"]
        cache[key] = expected
    else:
        _check(_encode(cache[key]) == _encode(result), "changed reference")
    return result["status"]


def _stats(pairs):
    return dict(n=len(pairs), A_median_ns=median(a for a, b in pairs),
                B_median_ns=median(b for a, b in pairs),
                median_B_over_A=median(b / a for a, b in pairs))


def summarize(path):
    groups = []
    previous = -1
    with Path(path).open("rb") as stream:
        for case in CASES:
            text, spans, levels = _drawing(*case)
            cache, pair = {}, {}
            counts, causes = Counter(), Counter()
            samples = defaultdict(list)
            for header in _schedule(case, text, spans):
                line = stream.readline()
                _check(line, "missing row")
                row = json.loads(line)
                _check(line == _encode(row) + b"\n", "noncanonical row")
                digest = row.pop("sha256")
                _check(digest == _hash(_encode(row)), "row hash")
                ticks, results = row.pop("ticks_ns"), row.pop("results")
                _check(_encode(row) == _encode(header), "schedule")
                _check(isinstance(ticks, list) and len(ticks) == 5
                       and all(type(t) is int and t >= 0 for t in ticks)
                       and previous <= ticks[0]
                       and all(a < b for a, b in zip(ticks, ticks[1:])), "clock")
                previous = ticks[-1]
                arm = header["arm"]
                prefix = ("warm/" if header["warmup"] else "measured/") + arm + "/"
                _check(isinstance(results, list) and len(results) == 3, "result count")
                statuses = ["built"]
                for phase, result in zip(PHASES[1:], results):
                    status = _replay(result, arm, phase, spans, levels, cache)
                    statuses.append(status)
                    key = prefix + phase + "/" + status
                    counts[key] += 1
                    causes.update(key + "/" + reason for reason in result["reasons"])
                pair[arm] = (statuses, [b - a for a, b in zip(ticks, ticks[1:])])
                if len(pair) == 2:
                    if not header["warmup"]:
                        (sa, ta), (sb, tb) = pair["A"], pair["B"]
                        for i, phase in enumerate(PHASES):
                            samples[phase + "/" + sa[i] + "/" + sb[i]].append((ta[i], tb[i]))
                    pair.clear()
            groups.append(dict(case=list(case), counts=dict(counts), causes=dict(causes),
                               costs={key: _stats(values) for key, values in samples.items()}))
        _check(not stream.read(1), "extra row")
    return dict(groups=groups, warmups=WARM, runs=RUNS)
