"""Independent first arrivals, protected cases and a separate fixed Java classroom score."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256

from tree_sitter import Parser

from evaluation.cwe.replay import engine_digest
from jstring.languages import grammar
from . import assertion_study as original, branch_cost as cost, branch_grading as grading, branch_probe as trial
from .branch_grading import FINITE, LOCAL
from .branch_probe import ENGINE, ROOT
from .replay import _check, _json, _write
from .scaling import digest, read

FIRST = "3817fdae518fdd514efbc3b1dacdbf1ddd39a47b81e798f94c9ee540cab5eed9"
OLD = "a66e79f61d094ff7e454bfecdbce2626cde5e2b241b5cd068947f6c57f60f93b"
SITES = {"primary": "5890689b3c4c718ff0131a2ae75e5cf6f5eb956ba1f6a9647faf41180593ba6a",
         "public": "2570d1565869cb9ec64ac9d9f72a53163e5b3562c7d5b0267da7400204f300a1"}
WORK = {"primary": "b9a4b43ecfe8431d7c438928d936dd6f8e715e5ce1df9f6d2118eb49a4cf1215",
        "public": "cb432d66382d7c04d5c1279a980ed602a79a2d5dc706167294290f7eded05691"}
HOSTS = ("linux-a", "linux-b", "windows")


def _validate_all(packet):
    positions, reasons, transitions = 0, defaultdict(Counter), Counter()
    names = (LOCAL, FINITE)
    _check(set(packet) == {"anchors", *names} and
           packet["anchors"].keys() == packet[LOCAL].keys() == packet[FINITE].keys(), "changed sources")
    for key, loc in packet["anchors"].items():
        points = loc["assertions"]
        _check(points == sorted(points) and len({tuple(p) for p in points}) == len(points), "duplicate site")
        for p, a, b in zip(points, packet[LOCAL][key], packet[FINITE][key], strict=True):
            positions += 1
            x, y, _ = grading._pair(a, b, p, loc["file"])
            transitions[x + "/" + y] += 1
            for name, reply in zip(names, (a, b)):
                reasons[name].update(reply["diagnostics"])
    return dict(positions=positions, diagnostics=reasons, transitions=transitions)


def _board(cases, packet):
    anchors = packet["anchors"]
    parser = Parser(grammar("java"))
    _check(len(cases) == len(anchors) and {c["id"] for c in cases} == set(anchors), "missing question")
    sites = _validate_all(packet)
    stats, outcomes, changes = defaultdict(Counter), {}, Counter()
    grouped = defaultdict(lambda: defaultdict(Counter))
    selected, guards = 0, 0
    for case in cases:
        key, group = case["id"], case["group"]
        loc, point = anchors[key], [case["start"], case["end"]]
        # A class may also declare helpers. Verify every method boundary.
        source = case["source"].encode()
        tree = parser.parse(source)
        pending, spans = [tree.root_node], []
        while pending:
            node = pending.pop()
            if node.type == "method_declaration":
                spans.append(list(node.byte_range))
            pending.extend(reversed(node.named_children))
        _check(not tree.root_node.has_error and loc["sha256"] == sha256(source).hexdigest()
               and loc["declarations"] == spans and
               all(sum(lo <= a < b <= hi for lo, hi in spans) == 1 for a, b in [point, *loc["assertions"]]),
               "unconfirmed question or method")
        hit = point in loc["assertions"]
        selected += hit
        control = case["outcomes"] is None
        entry = outcomes[key] = dict(group=group, hit=hit, control=control)
        guards += control
        for name in (LOCAL, FINITE):
            status, correct = "missing", 0
            if hit:
                reply = packet[name][key][loc["assertions"].index(point)]
                if control:
                    status = "control-" + grading.validate(reply, name, point, loc["file"])
                else:
                    status, correct = original.grade(case, reply, name, loc["file"])
            entry[name] = status
            n = 0 if control else len(case["outcomes"])
            for tally in (stats[name], grouped[group][name]):
                tally[status] += 1
                tally.update(questions=1, inputs=n, correctModes=correct, modes=2 * n)
        changes[entry[LOCAL] + "/" + entry[FINITE]] += 1
    return dict(questions=len(cases), controls=guards, selected=selected, missed=len(cases)-selected,
                methods=sum(len(v["declarations"]) for v in anchors.values()),
                other=sites["positions"]-selected, sites=sites, byGroup=grouped, changes=changes,
                totals=stats, outcomes=outcomes)


def raw(folder=ROOT):
    current = trial.load(folder / "first.json.gz", FIRST)
    old = trial.load(folder / "previous.json.gz", OLD)
    trial.baseline(current, old)
    for kind, key in SITES.items():
        _check(cost._digest(trial.workload(current, kind)[0]) == key, "changed timing positions")
    return current


def evidence(folder=ROOT, *, live=False, binary=None, archive=None):
    first = raw(folder)
    if live:
        trial.replay(first, binary=binary, archive=archive)
    boards = {k: _board(cases, first[k]) for k, cases in trial.boards().items()}
    public = first["public"]
    sites = _validate_all(public)
    scores = grading.public(public)
    old = original._public(original.ROOT)[1][LOCAL]
    _check(_json(scores[LOCAL]) == _json(old), "changed public grade for earlier interface")
    transitions = {}
    for name in (FINITE, "combined"):
        outcomes = scores[name]["records"]
        changes = Counter()
        for left, right in zip(old["records"], outcomes, strict=True):
            _check(all(left[k] == right[k] for k in ("id", "label", "group", "selected")),
                   "changed public entry")
            changes[("positive" if left["label"] else "negative") +
                    ("/kept" if left["retained"] else "/removed") +
                    ("/kept" if right["retained"] else "/removed")] += 1
        transitions[name] = changes
    return dict(boards=boards, public=scores, publicSites=sites, reviewChanges=transitions)


def _offline(file, jobs, expected, group):
    """Recount per-item timings without requiring any third-party source text."""
    payload = read(file)
    _check(file.read_bytes() == cost._compact(payload), "noncanonical record")
    checksum = payload.pop("checksum")
    _check(checksum == cost._digest(payload), "timing checksum mismatch")
    rows = payload.pop("rows")
    order = [r["id"] for r in jobs]
    answers = {f: cost._digest([[i, expected[i][f]] for i in order]) for f in cost._FACTS}
    header = dict(version=1, pairs=24, jobsSha256=WORK[group], engineSha256=ENGINE, answersSha256=answers)
    _check(cost._compact(payload) == cost._compact(header) and type(rows) is list and len(rows) == 48,
           "changed timing workload")
    for row, (pair, name) in zip(rows, cost._schedule(24), strict=True):
        _check(set(row) == {"pair", "fact", "answersSha256", "cold", "repeat"} and
               type(row["pair"]) is int and row["pair"] == pair and row["fact"] == name and
               row["answersSha256"] == answers[name], "bad pair")
        for k in ("cold", "repeat"):
            v = row[k]
            _check(type(v) is list and len(v) == len(order) and
                   all(type(t) is int and 0 < t < 2**63 for t in v), "invalid duration")
    ids = set(range(len(jobs)))
    equal = {i for i in ids if all(expected[order[i]][f]["reason"] == "solved" for f in cost._FACTS)}
    partitions = dict(all=cost._group(rows, ids, False), solvedBoth=cost._group(rows, equal, True),
                      other=cost._group(rows, ids - equal, False))
    return dict(payload, jobs=len(jobs), rawSha256=digest(file), groups=partitions)


def timings(folder=ROOT, *, archive=None):
    first = raw(folder)
    result = {h: {} for h in HOSTS}
    source = trial.inputs(archive) if archive is not None else None
    for k in WORK:
        jobs, expected = trial.workload(first, k)
        if source:
            for row in jobs:
                raw_text = source[k][row.pop("index")]
                _check(sha256(raw_text).hexdigest() == row.pop("sourceSha256"), "changed cost input")
                row["source"] = raw_text.decode("utf8")
            _check(cost._digest(jobs) == WORK[k], "changed input order")
        for h in HOSTS:
            file = folder / (h + "-" + k + ".json")
            result[h][k] = _offline(file, jobs, expected, k)
            if source:
                _check(result[h][k] == cost.summarize(file, jobs, expected, ENGINE), "changed timing summary")
    return result


def build(out, *, binary, archive):
    start = engine_digest()
    observations = evidence(live=True, binary=binary, archive=archive)
    _check(start == engine_digest(), "changed engine")
    out.mkdir(parents=True)
    _write(out, "observations", observations)
    _write(out, "summary", dict(schema=1, engineSha256=start, evidence={
        "observations.json": digest(out / "observations.json")},
        panels=dict(primary=observations["boards"]["primary"]["totals"],
                    public={k: v["direct"]["overall"] for k, v in observations["public"].items()})))
    return observations
