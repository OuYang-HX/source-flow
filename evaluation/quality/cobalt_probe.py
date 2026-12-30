"""Check matched return edges and structural leaves in classroom arithmetic."""
from collections import Counter

from jstring import Request
from . import axis_probe as selector, fact_cost as cost, finite_positions, palette_probe as previous
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "argument_sources"
BASE = {"boundary": "function"}
OPTIONS = dict(BASE, returns="expressions")
TIMER = cost.Comparison(FACT, BASE, OPTIONS)
ROOT = HERE / "results" / "cobalt"
GENERATOR = "989a7f9136fca356f1ce4303ded550ddf8ef4b52817843fcb670dea49c18c7ec"
REGISTERED = "6a92280b5449ba765ac9bc6768dcc90609a277ac586b4373a86989fc75379c27"
LANGUAGES = frozenset(EXTENSIONS.values())
RULES = selector.RULES
_FORM = ("literal-only", "parameter-component")
_ABSTAIN = {"indeterminate", "unsupported", "exhausted"}


def boards():
    from . import cobalt_cases
    name = "cobalt_cases"
    record = HERE / "results" / name / "registration.json"
    _check((digest(HERE / (name + ".py")), digest(record)) == (GENERATOR, REGISTERED)
           and _json(read(record)) == _json(cobalt_cases.registration()), "different registration")
    rows = cobalt_cases.frozen()
    _check(Counter((c["language"], c["group"], c["expected"], c["split"]) for c in rows) ==
           {(lang, kind, label, split): weight
            for lang in LANGUAGES for split, size in (("calibration", 8), ("holdout", 4))
            for kind, labels, weight in (("regular", _FORM, size), ("protection", ("unknown",), 2))
            for label in labels}, "different partition")
    _check(len(rows) == len({r["id"] for r in rows}) == len({r["file"] for r in rows}) == 280,
           "different exercises")
    return rows


def _capture(cases, points, baseline=False):
    answers = {}
    for c in cases:
        if previous._hit(c, points):
            args = c["file"], c["start"], c["end"], FACT
            jobs = [Request(*args, opt) for opt in ([BASE] if baseline else [BASE, OPTIONS])]
            answers[c["id"]] = previous._execute(c, jobs)
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, selector._points(cases, binary), baseline)


def legacy(packet):
    return selector.legacy(packet)


def _evidence(c, f, expanded):
    scope = "function-return-components" if expanded else "function-components"
    nodes = f["nodes"]
    _check(f["root"] == 0 and not f["indexUsed"] and f["scope"] == scope
           and 0 < len(nodes) <= 96 and nodes[0]["comparison"] == f["comparison"], "bad graph header")
    _check(selector._site(c, nodes[0]["site"]) == [c["start"], c["end"]], "wrong root")
    seen, leaves, hops = set(), set(), set()

    def child_at(i, active, frame):
        _check(type(i) is int and 0 <= i < len(nodes) and i not in active, "bad graph edge")
        entry = nodes[i]
        _check(type(entry["id"]) is int and entry["id"] == i and entry.get("frame") == frame,
               "incorrect invocation")
        if i in seen:
            return
        seen.add(i)
        where = selector._site(c, entry["site"])
        kind = entry["kind"]
        if kind in {"literal", "parameter"}:
            _check("edges" not in entry and (kind == "literal" or frame is None), "bad terminal")
            leaves.add((*where, kind))
            return
        edges = entry["edges"]
        _check(type(edges) is list and edges, "missing child")
        destination, expected = frame, None
        if kind == "call-return":
            _check(expanded and len(edges) == 1, "unexpected return edge")
            target = selector._site(c, entry["target"])
            expected = selector._site(c, entry["returned"])
            _check(target[0] <= expected[0] < expected[1] <= target[1], "return outside target")
            destination = i
            hops.add((*where, *expected))
        elif kind == "return-argument":
            _check(expanded and frame is not None and len(edges) == 1 and
                   type(entry["index"]) is int and 0 <= entry["index"] < 8, "unexpected binding")
            caller = nodes[frame]
            formal = selector._site(c, entry["formal"])
            target = selector._site(c, caller["target"])
            call = selector._site(c, caller["site"])
            expected = selector._site(c, entry["argument"])
            _check(caller["kind"] == "call-return" and target[0] <= formal[0] < formal[1] <= target[1]
                   and call[0] <= expected[0] < expected[1] <= call[1], "unmatched binding")
            destination = caller.get("frame")
        else:
            _check(kind in {"read", "plus", "group", "alternatives"}, "unexpected branch")
            _check(kind == "read" or len(edges) == (1 if kind == "group" else 2), "wrong arity")
        for edge in edges:
            if "definition" in edge:
                selector._site(c, edge["definition"])
            child_at(edge["to"], active | {i}, destination)
            if expected is not None:
                _check(selector._site(c, nodes[edge["to"]]["site"]) == expected, "wrong substitution")

    child_at(0, set(), None)
    _check(len(seen) == len(nodes) and leaves, "unreachable graph or missing leaves")
    return [list(t) for t in sorted(leaves)], [list(t) for t in sorted(hops)]


def _observe(c, item, arm):
    f = previous._fact(c, item, FACT)
    if item["reason"] != "solved":
        _check(f is None or (not f["complete"] and f["reasons"] and not f["nodes"]), "partial graph")
        return dict(answer="unknown", reason=item["reason"], origins=[], hops=[])
    _check(f["complete"] and not f["reasons"] and not item["diagnostics"], "incomplete answer")
    origins, hops = _evidence(c, f, arm == "after")
    return dict(answer=f["comparison"], reason=item["reason"], origins=origins, hops=hops)


def _grade(c, row):
    protected = c["group"] == "protection"
    if row is None:
        return dict(outcome="missed", sameLeaves=False, sameHops=False, sent=False)
    _check(row["answer"] in (*_FORM, "mixed", "unknown"), "bad conclusion")
    leaves = not protected and _json(row["origins"]) == _json(c["origins"])
    hops = not protected and _json(row["hops"]) == _json(c["hops"])
    if protected:
        outcome = "refused" if row["reason"] in _ABSTAIN else "failed"
    elif row["answer"] == "unknown":
        outcome = "unknown"
    else:
        outcome = "exact" if leaves and hops and row["answer"] == c["expected"] else "wrong"
    return dict(outcome=outcome, sameLeaves=leaves, sameHops=hops, sent=row["answer"] != "literal-only")


def _summary(items):
    regular = [r for r in items if r["group"] == "regular"]
    guards = [r for r in items if r["group"] == "protection"]
    result = dict(regular=len(regular), protection=len(guards))
    for arm in ("before", "after"):
        nums = Counter()
        for r in regular:
            d = r[arm]
            nums[d["outcome"]] += 1
            nums["visible"] += int(d["sameLeaves"])
            nums["matched"] += int(d["sameHops"])
            first = r["expected"] == "parameter-component"
            nums[("T" if first == d["sent"] else "F") + ("P" if d["sent"] else "N")] += 1
        nums["refused"] = sum(r[arm]["outcome"] == "refused" for r in guards)
        nums["guardFailures"] = len(guards) - nums["refused"]
        result[arm] = {k: nums[k] for k in ("exact", "wrong", "unknown", "missed", "visible", "matched",
                                            "TP", "FP", "TN", "FN", "refused", "guardFailures")}
    result["regressions"] = sum(r["before"]["outcome"] in {"exact", "refused"}
                                and r["after"]["outcome"] != r["before"]["outcome"] for r in items)
    return result


def _score(cases, packet):
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(selector._points(cases)),
           "different identifier positions")
    _check(set(answers) == {c["id"] for c in cases if previous._hit(c, points)}, "incomplete queries")
    results = []
    for c in cases:
        key = c["id"]
        r = {k: c[k] for k in ("id", "language", "group", "split", "expected")}
        for arm, item in zip(("before", "after"), answers.get(key, (None, None)), strict=True):
            obs = _observe(c, item, arm) if item is not None else None
            r[arm] = _grade(c, obs)
        results.append(r)
    return dict(total=_summary(results), positions=sum(map(len, points.values())), targets=len(answers),
                records=results,
                splits={tag: _summary([r for r in results if r["split"] == tag])
                        for tag in ("calibration", "holdout")},
                languages={lang: _summary([r for r in results if r["language"] == lang])
                           for lang in sorted(LANGUAGES)})


def score(packet):
    return _score(boards(), packet)


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        expected["before"][key], expected["after"][key] = packet["answers"][key]
        for group in (c["group"], c["split"], "lang-" + c["language"]):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
