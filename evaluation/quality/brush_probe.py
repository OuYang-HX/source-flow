"""Two options on frozen, non-executed Java classroom questions."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256

from tree_sitter import Parser

from jstring import Inspector, Request
from jstring.languages import grammar
from . import branch_grading as reference, branch_study, brush_cost as cost, brush_grading
from . import lesson_probe as locator
from .branch_grading import FINITE, LOCAL
from .replay import _check, _json

OPTIONS = cost._contracts()["after"]
ARMS = ("before", "after")
REGISTERED = "bf9a04d0054da486095259871e705b208a06eaf3595157a5a3c21aa6c9bb0ccc"


def _answers(texts, anchors, *, integers=False):
    options = cost._contracts(integers)["after"]
    _check(texts.keys() == anchors.keys(), "missing file")
    result = {k: {} for k in ARMS}
    for key, source in texts.items():
        loc = anchors[key]
        file, points = loc["file"], loc["assertions"]
        _check(sha256(source).hexdigest() == loc["sha256"], "changed input")
        ask = {arm: [Request(file, *point, FINITE, None if arm == "before" else dict(options))
                     for point in points] for arm in ARMS}
        view = Inspector({file: source})
        for arm in ARMS:
            result[arm][key] = [v.to_dict() for v in view.decide_many(ask[arm])]
        other = Inspector({file: source})
        for arm in reversed(ARMS):
            reverse = other.decide_many(ask[arm][::-1])
            check = [v.to_dict() for v in reverse[::-1]]
            singles = [Inspector({file: source}).decide(q).to_dict() for q in ask[arm]]
            _check(_json(result[arm][key]) == _json(check) == _json(singles), "inconsistent decision")
    return dict(anchors=anchors, **result)


def capture(cases, *, binary, archive):
    branch_study.original.rule_docs("java")
    public = locator.sources(archive)
    primary = {row["id"]: row["source"].encode() for row in cases}
    _check(len(primary) == len(cases), "duplicate case")
    return {name: _answers(sources, locator.locate(binary, "java", sources))
            for name, sources in (("primary", primary), ("public", public))}


def _table(reply):
    if reply["reason"] != "solved":
        return None
    fact = reply["answer"]["facts"][FINITE]
    answer = {}
    for mode in reference.MODES:
        side = fact[mode]
        labels = {i: key for key, indices in side["rows"].items() for i in indices}
        failures = set(side["failureRows"])
        answer[mode] = [[labels[i], n, i in failures] for i, n in enumerate(side["visitCounts"])]
    return answer


def _sites(packet):
    anchors = packet["anchors"]
    _check(set(packet) == {"anchors", *ARMS} and
           all(packet[k].keys() == anchors.keys() for k in ARMS), "partial group")
    transitions, reasons = Counter(), {k: Counter() for k in ARMS}
    lost, changed = [], []
    for key, loc in anchors.items():
        points = loc["assertions"]
        _check(points == sorted(points) and len(set(map(tuple, points))) == len(points), "invalid sites")
        for index, (point, a, b) in enumerate(zip(points, packet["before"][key], packet["after"][key],
                                                   strict=True)):
            left, right = (reference.validate(reply, FINITE, point, loc["file"]) for reply in (a, b))
            transitions[left + "/" + right] += 1
            for arm, reply in zip(ARMS, (a, b), strict=True):
                reasons[arm].update(reply["diagnostics"])
            if left != "unknown":
                if right == "unknown":
                    lost.append([key, index])
                elif _table(a) != _table(b):
                    changed.append([key, index])
    return dict(positions=sum(transitions.values()), transitions=transitions, reasons=reasons,
                lost=lost, changed=changed)


def _primary(cases, packet, *, inventory=(164, 160)):
    sites = _sites(packet)
    parser = Parser(grammar("java"))
    results, anchors = {k: {} for k in ARMS}, {}
    _check(len(cases) == len(packet["anchors"]) == inventory[0] and
           sum(row["group"] == "regular" for row in cases) == inventory[1], "different denominator")
    for row in cases:
        key, point = row["id"], [row["start"], row["end"]]
        location = packet["anchors"][key]
        source = row["source"].encode()
        root = parser.parse(source).root_node
        spans, pending = [], [root]
        while pending:
            node = pending.pop()
            if node.type == "method_declaration":
                spans.append(list(node.byte_range))
            pending.extend(reversed(node.named_children))
        hits = anchors[key] = location["assertions"]
        _check(not root.has_error and location["sha256"] == sha256(source).hexdigest()
               and location["declarations"] == spans and
               all(sum(lo <= a < b <= hi for lo, hi in spans) == 1 for a, b in [point, *hits]),
               "different declaration inventory")
        if point in hits:
            index = hits.index(point)
            for arm in ARMS:
                results[arm][key] = _table(packet[arm][key][index])
    return dict(sites=sites, **brush_grading.grade(cases, anchors, results))


def _public(packet):
    sites = _sites(packet)
    prior = branch_study.raw()["public"]
    _check(_json(packet["anchors"]) == _json(prior["anchors"]) and
           _json(packet["before"]) == _json(prior[FINITE]), "changed public baseline")
    old = reference.public(prior)
    new = reference.public(dict(prior, **{FINITE: packet["after"]}))
    _check(_json(old[LOCAL]) == _json(new[LOCAL]), "changed prior control")
    transitions, regressed = {}, {}
    for key in (FINITE, "combined"):
        counts, lost = Counter(), []
        for a, b in zip(old[key]["records"], new[key]["records"], strict=True):
            _check(all(a[k] == b[k] for k in ("id", "group", "selected", "label")), "changed method")
            before, after = bool(a["retained"]), bool(b["retained"])
            counts[("positive" if a["label"] else "negative") +
                   ("/sent" if before else "/removed") + ("/sent" if after else "/removed")] += 1
            if before == a["label"] and before != after:
                lost.append(a["id"])
        transitions[key], regressed[key] = counts, lost
    return dict(sites=sites, before=old, after=new, transitions=transitions, regressions=regressed)


def score(cases, data):
    _check(set(data) == {"primary", "public"}, "wrong cohorts")
    return dict(primary=_primary(cases, data["primary"]), public=_public(data["public"]))


def jobs(cases, data, group, *, archive=None):
    """Only registered targets on the independent board. Every position on SARD 111."""
    packet = data[group]
    categories = {}
    if group in {"primary", "ink"}:
        selected = [(r["id"], [r["start"], r["end"]]) for r in cases]
        categories = {r["id"]: r["group"] for r in cases}
        sources = {r["id"]: r["source"] for r in cases}
    else:
        _check(group == "public", "unknown cohort")
        selected = [(k, p) for k, loc in sorted(packet["anchors"].items()) for p in loc["assertions"]]
        sources = None if archive is None else {k: v.decode() for k, v in locator.sources(archive).items()}
    groups = {k: [] for k in ("both", "gained", "lost", "neither")}
    if group in {"primary", "ink"}:
        groups.update(regular=[], protection=[])
    expected = {arm: {} for arm in ARMS}
    work = []
    for key, point in selected:
        loc = packet["anchors"][key]
        if point not in loc["assertions"]:
            continue
        index = loc["assertions"].index(point)
        ident = f"{group}:{key}/{index}"
        if sources is not None:
            _check(sha256(sources[key].encode()).hexdigest() == loc["sha256"], "changed source")
            work.append(dict(id=ident, source=sources[key], file=loc["file"], start=point[0], end=point[1]))
        for arm in ARMS:
            expected[arm][ident] = packet[arm][key][index]
        a, b = (expected[arm][ident]["reason"] == "solved" for arm in ARMS)
        groups[{(True, True): "both", (True, False): "lost", (False, True): "gained",
                (False, False): "neither"}[a, b]].append(ident)
        if categories:
            groups[categories[key]].append(ident)
    if group == "public" and sources is not None:
        _check(cost._digest(work) == branch_study.WORK[group], "changed public workload")
    return work, expected, groups
