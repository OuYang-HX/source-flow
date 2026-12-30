"""Grade the fixed classroom method panel with all-visit failure checks."""
from collections import Counter

from evaluation.cwe import scoring
from . import assertion_study, lesson_probe as probe
from .replay import _check

LOCAL, FINITE = probe.AFTER, "finite_assertions"
MODES = ("enabled", "disabled")


def _later(witness, later, counts, fact, file):
    if not later:
        _check(witness is None, "unexpected later failure")
        return
    _check(isinstance(witness, dict), "missing later failure")
    args = witness["arguments"]
    row = min(later)
    _check(len(args) == len(fact["parameters"]) and all(type(a) is bool for a in args)
           and sum(a << i for i, a in enumerate(args)) == row
           and type(witness["visit"]) is int and witness["visit"] == counts[row],
           "wrong later failure input or visit")
    path = witness["path"]
    hits = [step for step in path if step["kind"] == "assert" and step["byteOffset"] == fact["byteOffset"]]
    _check(len(hits) == counts[row] and path[-1] == hits[-1] and hits[-1]["value"] is False
           and all(step["file"] == file for step in path)
           and all(step["value"] is True for step in path[:-1] if step["kind"] == "assert"),
           "invalid later failure path")


def _visits(fact, mode, file):
    m = fact[mode]
    counts, failures = m["visitCounts"], m["failureRows"]
    size = fact["inputs"]
    _check(m["verdictScope"] == "first-visit" and type(m["mayRepeat"]) is bool
           and isinstance(counts, list) and len(counts) == size
           and all(type(n) is int and 0 <= n <= (512 if m["mayRepeat"] else 1) for n in counts)
           and type(m["totalVisits"]) is int and m["totalVisits"] == sum(counts),
           "invalid visit totals")
    _check(isinstance(failures, list) and all(type(i) is int and 0 <= i < size for i in failures)
           and failures == sorted(set(failures)) and type(m["failingInputs"]) is int
           and m["failingInputs"] == len(failures) and m["anyVisitFails"] is bool(failures)
           and (mode == "enabled" or not failures), "invalid failure totals")
    rows = m["rows"]
    stopped, failed = set(rows["stopped"]), set(failures)
    reached = stopped.union(rows["passed"], rows["skipped"])
    _check(stopped <= failed <= reached and all((n > 0) == (i in reached) for i, n in enumerate(counts))
           and all((counts[i] == 1) == (i in stopped) for i in failed), "invalid failure rows")
    _later(m["laterFailureWitness"], failed - stopped, counts, fact, file)


def validate(reply, name, point, file):
    """Validate both modes before making a decision for enabled assertions."""
    _check(name in (LOCAL, FINITE), "unexpected fact")
    state = assertion_study.validate(reply, name, point, file)
    answer = reply["answer"]
    fact = answer["facts"][name]
    _check(answer["file"] == file and answer["byteOffset"] == fact["byteOffset"]
           == dict(zip(("start", "end"), point, strict=True))
           and fact["kind"] == name.replace("_", "-") and fact["status"] == reply["reason"],
           "different scope or status")
    if name == LOCAL:
        return state
    if state == "unknown":
        empty = dict(verdict="unknown", reached=None, checked=None, rows={}, counts={}, witnesses=[])
        _check(fact["complete"] is False and fact["status"] in ("unsupported", "exhausted")
               and fact["reasons"] == reply["diagnostics"] and fact["inputs"] is fact["universe"] is None
               and fact["domain"] == "unknown" and fact["parameters"] == fact["assumptions"] == []
               and not fact.get("evidence") and all(fact[m] == empty for m in MODES),
               "partial finite result")
        return state
    for mode in MODES:
        _visits(fact, mode, file)
    on, off = (fact[m] for m in MODES)
    _check(on["mayRepeat"] == off["mayRepeat"] and all(
        a <= b and (a or not b or i in on["rows"]["earlierStop"])
        for i, (a, b) in enumerate(zip(on["visitCounts"], off["visitCounts"], strict=True))),
        "incompatible visit modes")
    for outcome in ("returned", "bypassed"):
        _check(set(on["rows"][outcome]) <= set(off["rows"][outcome]), "different unvisited outcome")
    return "retain" if on["failureRows"] else "exclude"


def _pair(local, finite, point, file):
    a = validate(local, LOCAL, point, file)
    b = validate(finite, FINITE, point, file)
    if "unknown" not in (a, b):
        left, right = local["answer"]["facts"][LOCAL], finite["answer"]["facts"][FINITE]
        _check(a == b and left["parameters"] == right["parameters"]
               and all(left[m]["rows"] == right[m]["rows"] for m in MODES), "conflicting answers")
    return a, b, b if a == "unknown" else a


def public(packet):
    """Score every site, including those outside the labeled denominator."""
    cases = probe.labels()
    anchors = packet["anchors"]
    _check(anchors.keys() == packet[LOCAL].keys() == packet[FINITE].keys()
           == {str(c["number"]) for c in cases}, "missing file")
    decisions = {name: {} for name in (LOCAL, FINITE, "combined")}
    for key, loc in anchors.items():
        points = loc["assertions"]
        _check(points == sorted(points) and len(set(map(tuple, points))) == len(points), "invalid anchors")
        rows = [_pair(a, b, p, loc["file"]) for p, a, b in
                zip(points, packet[LOCAL][key], packet[FINITE][key], strict=True)]
        for index, answers in enumerate(decisions.values()):
            answers[key] = [row[index] for row in rows]
    return {name: _score(cases, anchors, answers) for name, answers in decisions.items()}


def _score(cases, anchors, replies):
    """Mirror lesson_probe.score with prevalidated decisions in place of classify."""
    direct, guarded, outcomes, unused, decisions = [], [], [], Counter(), Counter()
    for c in cases:
        number, variant = str(c["number"]), c["variant"]
        locations = anchors[number]
        _check(locations["declarations"] == [[m["start_byte"], m["end_byte"]] for m in c["methods"]],
               "method boundaries differ from registration")
        sites = [[] for _ in c["methods"]]
        for p, reply in zip(locations["assertions"], replies[number], strict=True):
            i, = (i for i, m in enumerate(c["methods"]) if m["start_byte"] <= p[0] < p[1] <= m["end_byte"])
            sites[i].append(reply)
        for m, group in zip(c["methods"], sites, strict=True):
            label = m["label"]
            if label is None:
                unused.update(methods=1, sites=len(group))
                continue
            key = number + "/" + m["name"]
            selected = len(group)
            retained = sum(item != "exclude" for item in group)
            decisions.update(group)
            record = (key, 617, c["family"], variant, label)
            direct.append(scoring.Sample(*record, selected, retained))
            fallback = int(not selected)
            guarded.append(scoring.Sample(*record, selected + fallback, retained + fallback))
            part = "calibration" if int(variant) % 3 == 0 else "held"
            outcomes.append(dict(id=key, label=label, group=part, selected=selected, retained=retained,
                                 unknown=group.count("unknown"), excluded=group.count("exclude")))
    _check(len(direct) == 94 and sum(s.label for s in direct) == 34 and unused["methods"] == 72,
           "method denominator")
    split = {part: probe._report([s for s, r in zip(direct, outcomes, strict=True) if r["group"] == part])
             for part in ("calibration", "held")}
    return dict(direct=probe._report(direct), fallback=probe._report(guarded), split=split, records=outcomes,
                sites=decisions, unused=unused, methodsWithUnknown=sum(bool(r["unknown"]) for r in outcomes))
