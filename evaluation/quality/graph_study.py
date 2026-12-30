"""Check reverse structural DAGs against independent routes without running fixtures."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import graph_cases as cases, graph_cost as cost, transfer_study as prior
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ENGINE = "113b26472456d2e1a85ac6085c4464b7e9fc873b1c7b85189eda8bc251131e97"
ROOT = prior.ROOT.parent / "graphs"
REGISTRATION = "425b26ec546b6b09caff070f44d280a67970e21a7776c9331414de9735ec95a9"
FIRST = "14b0d3bba489dd9f7f92a8f226f49206c6e5f2f4c8ceab3e31caa8a3428a2d85"
FLAT, DAG = "input_transfer", "transfer_graph"
RELATIONS = ("entry", "other", "literal")


def ask(c, name):
    return Request(c["file"], **c["receiver"], fact=name,
                   contract={"entry": dict(file=c["file"], **c["entry"])})


def capture(rows):
    replies = {}
    for c in rows:
        result = {}
        for name in ("input_transfer", "transfer_graph"):
            try:
                view = Inspector({c["file"]: c["source"]})
                result[name] = view.decide(ask(c, name)).to_dict()
            except Exception as exc:
                result[name] = dict(exception=type(exc).__name__, error=str(exc))
        replies[c["id"]] = result
    return replies


def _safe(row, name):
    answer = row["answer"]
    fact = answer["facts"][name]
    _check(fact["kind"] == name.replace("_", "-") and type(fact["complete"]) is bool
           and fact["status"] == row["reason"] and row["diagnostics"] == fact["reasons"]
           and isinstance(fact["assumptions"], list), "decision fields")
    if fact["complete"]:
        _check(fact["status"] == "solved" and not fact["reasons"], "inconsistent solved decision")
    else:
        _check(fact["status"] in {"unsupported", "exhausted"} and fact["comparison"] == "unknown"
               and fact["reasons"] and not {"root", "relationCounts", "pathCount"}.intersection(fact)
               and fact["nodes" if name == DAG else "routes"] == [], "partial result")
    return fact


def expand(fact, *, limit):
    """Only for the small registrations. Reject malformed graphs before trusting counts."""
    nodes = fact["nodes"]
    _check(fact["complete"] and type(fact["root"]) is int and fact["root"] == 0
           and type(nodes) is list and 0 < len(nodes) <= 64, "invalid root")
    _check(all(type(node["id"]) is int and i == node["id"] for i, node in enumerate(nodes)), "node ID")
    routes, visited = [], set()
    positions = edges = 0
    for node in nodes:
        if "choices" not in node:
            _check("origin" in node and node["relation"] in RELATIONS, "missing terminal")
            positions += 1
            continue
        _check(not {"origin", "relation"}.intersection(node) and type(node["choices"]) is list
               and node["choices"], "branch")
        for choice in node["choices"]:
            target, steps = choice["to"], choice["steps"]
            _check(type(target) is int and 0 <= target < len(nodes), "edge target")
            _check(type(steps) is list and 0 < len(steps) <= 48
                   and steps[0]["kind"] in {"caller", "parameter-argument"} and "call" in steps[0]
                   and all(s["kind"] == "copy" and "call" not in s for s in steps[1:]), "step order")
            edges += 1
            positions += sum(1 if s["kind"] == "caller" else 3 for s in steps)
    _check(positions <= 256 and edges <= 256, "evidence budget")

    def visit(index, active, trail):
        _check(index not in active and len(active) <= 6 and len(trail) <= 48, "cycle or overlong route")
        visited.add(index)
        node = nodes[index]
        if "choices" in node:
            for edge in node["choices"]:
                visit(edge["to"], active | {index}, trail + edge["steps"])
            return
        _check(len(routes) < limit and trail, "excess routes")
        routes.append(dict(calls=[s["call"] for s in trail if "call" in s], steps=trail,
                           relation=node["relation"], origin=node["origin"]))

    visit(0, set(), [])
    count = Counter(r["relation"] for r in routes)
    _check(len(visited) == len(nodes) and fact["pathCount"] == str(len(routes))
           and fact["relationCounts"] == {k: str(count[k]) for k in RELATIONS}, "incorrect graph totals")
    _check(fact["comparison"] == _comparison(routes), "incorrect comparison")
    return routes


def _comparison(routes):
    kinds = {r["relation"] == "entry" for r in routes}
    return "mixed" if len(kinds) == 2 else "all-copies" if True in kinds else "no-copy"


def _point(c, p):
    a, b = p["start"], p["end"]
    data = c["source"].encode()
    _check(type(a) is int and type(b) is int and 0 <= a < b <= len(data), "byte range")
    return c["file"], 1 + data.count(b"\n", 0, a), a, b


def _expected(c):
    return Counter((r["relation"], tuple(_point(c, p) for p in r["calls"]), _point(c, r["origin"]))
                   for r in c["routes"])


def grade(c, row, name):
    if "exception" in row:
        return "exception", []
    try:
        fact = _safe(row, name)
        if not fact["complete"]:
            return fact["status"], []
        if c["group"] == "guard":
            return "wrongDefinite", []
        routes = expand(fact, limit=200) if name == DAG else fact["routes"]
        _check(all(r["calls"] == [s["call"] for s in r["steps"] if "call" in s] for r in routes),
               "inconsistent calls")
        if fact["comparison"] != _comparison(c["routes"]) or (
                Counter(r["relation"] for r in routes) != Counter(r["relation"] for r in c["routes"])):
            return "wrongDefinite", []
        pos = row["answer"]
        if (pos["file"], pos["line"], pos["byteOffset"]) != (
                c["file"], _point(c, c["receiver"])[1], c["receiver"]):
            return "locationError", []
        if Counter(map(prior.panel.signature, routes)) != _expected(c):
            return "locationError", []
        return "correct", routes
    except (ValueError, KeyError, TypeError, IndexError):
        return "invalid", []


def _fresh(rows, first):
    """Check both orderings and both APIs against immutable first replies."""
    repeated = {}
    for c in reversed(rows):
        view = Inspector({c["file"]: c["source"]})
        identical = []
        names = [DAG, FLAT, DAG, FLAT]
        for name, record in zip(names, view.decide_many([ask(c, n) for n in names]), strict=True):
            q = ask(c, name)
            _check(view.assess(q.file, q.start, q.end, fact=name, contract=q.contract) == record.answer,
                   "assess mismatch")
            _check(first[c["id"]][name] == record.to_dict(), "reverse order mismatch")
            identical.append(_sha(_json(record.to_dict())))
        repeated[c["id"]] = identical
    return repeated


def capture_extra(folder, *, binary):
    rows = cases.frozen()
    first = read(ROOT / "first.json")
    _check(first == capture(rows), "first response changed")
    folder.mkdir(parents=True)
    _write(folder, "reverse", _fresh(rows, first))
    _write(folder, "anchors", prior.locations(binary, rows))
    old = prior.panel.frozen()[1]
    old_rows = [dict(c, receiver=c["receiver"]["byteOffset"], entry=c["entry"]["byteOffset"]) for c in old]
    response = capture(old_rows)
    _write(folder, "original", {key: value[DAG] for key, value in response.items()})
    baseline = read(prior.ROOT / "raw.json")["rows"]
    _check(all(response[k][FLAT] == baseline[k]["raw"] for k in baseline), "prior result changed")


def _old(folder):
    baseline, original = read(prior.ROOT / "raw.json")["rows"], read(folder / "original.json")
    _check(original.keys() == baseline.keys(), "prior panel keys")
    counts = Counter()
    for key, row in original.items():
        graph = _safe(row, DAG)
        answer = _safe(baseline[key]["raw"], FLAT)
        _check(graph["status"] == answer["status"] and graph["comparison"] == answer["comparison"],
               "different comparison")
        if answer["complete"]:
            _check(expand(graph, limit=64) == answer["routes"], "different steps or order")
            counts["routes"] += len(answer["routes"])
        counts[answer["status"]] += 1
    return counts


def evidence(folder=ROOT, *, live=False, binary=None):
    _check(digest(cases.DEST) == REGISTRATION and cases.fixtures() == cases.frozen(), "registration changed")
    _check(digest(folder / "first.json") == FIRST, "first capture changed")
    if live:
        with TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "new"
            capture_extra(fresh, binary=binary)
            for name in ("reverse.json", "anchors.json", "original.json"):
                _check((folder / name).read_bytes() == (fresh / name).read_bytes(), "changed " + name)
    first, anchors, reverse = (read(folder / file) for file in ("first.json", "anchors.json", "reverse.json"))
    rows = cases.frozen()
    _check({c["id"] for c in rows} == first.keys() == anchors.keys() == reverse.keys()
           and len(rows) == len(first), "registration alignment")
    counts, by_lang, syntax, structure = Counter(), defaultdict(Counter), Counter(), Counter()
    outcomes = {}
    for c in rows:
        key, group = c["id"], c["group"]
        both = first[key]
        _check(set(both) == {DAG, FLAT}, "incomplete pair")
        _check(reverse[key] == [_sha(_json(both[n])) for n in [DAG, FLAT]*2], "repeated answers")
        points = anchors[key]
        hits = sum(c[name] in points for name in ("entry", "receiver"))
        syntax.update(positions=len(points), selected=hits, missed=2-hits, unassigned=len(points)-hits)
        routes, outcomes[key] = {}, {}
        for name in (FLAT, DAG):
            result, routes[name] = grade(c, both[name], name)
            label = group + "/" + name + "/" + result
            counts[label] += 1
            by_lang[c["language"]][label] += 1
            outcomes[key][name] = result
        if routes[DAG] and routes[FLAT]:
            same = routes[FLAT] == routes[DAG]
            structure.update(sameOrderAndSteps=int(same), differentOrderOrSteps=int(not same))
        if routes[DAG]:
            graph = both[DAG]["answer"]["facts"][DAG]
            nodes = graph["nodes"]
            structure.update(routes=len(routes[DAG]), nodes=len(nodes),
                             edges=sum(len(n.get("choices", ())) for n in nodes))
            structure[graph["comparison"]] += 1
    return dict(counts=counts, byLanguage=by_lang, syntax=syntax, structure=structure,
                outcomes=outcomes, previous=_old(folder))


def timings(folder=ROOT):
    reports, sizes = {}, {}
    for host in prior.HOSTS:
        path = folder / (host + ".jsonl")
        reports[host] = cost.summarize(path)
        rows = defaultdict(set)
        with path.open("rb") as stream:
            for item in map(json.loads, stream):
                key = "/".join(map(str, [*item["case"], item["arm"]]))
                r = item["results"][0]
                rows[key].add((r["reason"], r["pathCount"], r["nodes"], r["edges"],
                               r["evidence_bytes"], r["evidence_sha256"]))
        _check(len(rows) == len(cost.CASES) * 2 and all(len(v) == 1 for v in rows.values()),
               "changed first answer between trials")
        measures = {key: dict(zip(("reason", "pathCount", "nodes", "edges", "bytes", "sha256"),
                                   next(iter(value)), strict=True)) for key, value in rows.items()}
        if sizes:
            _check(sizes == measures, "different workload evidence across hosts")
        sizes = measures
    return dict(timings=reports, sizes=sizes)


def build(out, *, binary):
    engine = engine_digest()
    result = evidence(live=True, binary=binary)
    _check(engine_digest() == engine, "engine changed")
    out.mkdir(parents=True)
    _write(out, "observations", result)
    _write(out, "summary", dict(schema=1, engineSha256=engine,
                                evidence={"observations.json": digest(out / "observations.json")},
                                panels=result))
    return result
