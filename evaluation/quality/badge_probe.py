"""Check conditional paint readiness in the registered classroom plans."""
from collections import Counter
from time import perf_counter_ns
from unittest.mock import patch
import os

from tree_sitter import Parser

from jstring import Inspector, Request
from jstring.languages import grammar
from . import badge_grading, fact_cost as cost, finite_positions, palette_probe as previous
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "alias_events"
ROOT = HERE / "results" / "badge"
REGISTERED = "26972b3803882d20c9c05335bdfba9d3e7a8eaf8c1744ce16cf7a87bda980476"
GENERATOR = "990b1b31bc94ef4a71494750e3a3fb56d27072a2961fed5b75c7032afc3c522e"
LANGUAGES = frozenset(EXTENSIONS.values())
KINDS = {lang: {"java": "method_invocation", "python": "call"}.get(lang, "call_expression")
         for lang in LANGUAGES}
RULES = {"call-" + ext: KINDS[lang] for ext, lang in EXTENSIONS.items()}


def boards():
    from . import badge_cases
    path = HERE / "results" / "badge_cases" / "registration.json"
    _check(digest(HERE / "badge_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(badge_cases.registration()) == _json(read(path)), "different registration")
    cases = badge_cases.frozen()
    _check(len(cases) == len({r["id"] for r in cases}) == 280 and
           Counter((c["language"], c["group"]) for c in cases) ==
           {(lang, group): n for lang in LANGUAGES for group, n in (("regular", 24), ("protection", 4))},
           "different exercises")
    return cases


def _points(cases, binary=None):
    if binary is not None:
        ext = {v: k for k, v in EXTENSIONS.items()}
        names = {c["id"]: f"Drawing{n}.{ext[c['language']]}" for n, c in enumerate(cases)}
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {key: [[a, b] for _, a, b in hits[file]] for key, file in names.items()}

    parsers, result = {}, {}
    for c in cases:
        lang = c["language"]
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        root = parsers[lang].parse(c["source"].encode()).root_node
        positions = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == KINDS[lang]:
                positions.append(list(node.byte_range))
            stack.extend(node.named_children)
        result[c["id"]] = sorted(positions)
    return result


def _request(c, arm):
    contract = c["contract"]
    if arm == "after":
        contract = dict(contract, returns="parameters")
    return Request(c["file"], c["start"], c["end"], FACT, contract)


def _capture(cases, points, baseline=False):
    arms = badge_grading.ARMS[:1] if baseline else badge_grading.ARMS
    answers = {c["id"]: previous._execute(c, [_request(c, arm) for arm in arms])
               for c in cases if previous._hit(c, points)}
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: r[:1] for k, r in packet["answers"].items()})


def _links(c, fact, arm, points):
    count = 0
    for slot in fact["slots"]:
        for write in slot["writes"]:
            if "returnLink" not in write:
                continue
            link = write["returnLink"]
            _check(arm == "after" and link["kind"] == "parameter-argument" and
                   link["callerFile"] == link["calleeFile"] == c["file"] and
                   type(link["parameterIndex"]) is int and 0 <= link["parameterIndex"] < 8 and
                   link["argumentByteOffset"] == write["read"]["byteOffset"], "different identity edge")
            for parent, child in (("callee", "parameter"), ("call", "argument")):
                large, small = link[parent + "ByteOffset"], link[child + "ByteOffset"]
                _check(0 <= large["start"] < small["start"] < small["end"] <= large["end"] <=
                       len(c["source"].encode()), "invalid edge bounds")
            call = link["callByteOffset"]
            _check([call["start"], call["end"]] in points, "unlocated helper")
            count += 1
    return count


def _observe(c, row, arm, points):
    fact = previous._fact(c, row, FACT)
    if row["reason"] != "solved":
        _check(fact is None or (fact["complete"] is False and fact["status"] == "unknown"
               and not any(fact[k] for k in ("slots", "events", "states", "witnesses", "tickets"))),
               "partial answer")
        return None, 0
    _check(fact["complete"] is True and not fact["reasons"] and fact["phase"] == "after"
           and fact["inputCount"] == fact["reachedInputs"] == 4 and not row["diagnostics"],
           "incomplete observation")
    for key in ("tickets", "events"):
        for actual, asked in zip(fact[key], c["contract"][key], strict=True):
            span = {k: asked[k] for k in ("start", "end")}
            _check(actual["file"] == c["file"] and _json(actual["byteOffset"]) == _json(span),
                   "different event or origin")
    states = Counter()
    for visit in fact["witnesses"]:
        flags = visit["inputs"]
        count = visit["supportCount"]
        _check(not visit["repeated"] and visit["blocks"][0] == 0
               and visit["blocks"][-1] == fact["target"]["block"] and
               len(flags) == 2 and all(type(b) is bool for b in flags)
               and type(count) is int and 1 <= count <= 4, "invalid visit")
        states[tuple(visit["after"])] += count
    _check(_json(fact["states"]) == _json([list(k) for k in sorted(states)]), "wrong visit inventory")
    return (dict(status=fact["status"], states=fact["states"], counts=[states[k] for k in sorted(states)]),
            _links(c, fact, arm, points))


def _score(cases, packet):
    points, replies = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(_points(cases)),
           "different syntax locations")
    _check(replies.keys() == {c["id"] for c in cases if previous._hit(c, points)}, "different query set")
    results, edges = {arm: {} for arm in badge_grading.ARMS}, Counter()
    differences, checked = [], 0
    for c in cases:
        key = c["id"]
        if key in replies:
            for arm, reply in zip(results, replies[key], strict=True):
                results[arm][key], count = _observe(c, reply, arm, points[key])
                edges[arm] += count
                if results[arm][key] and c["group"] == "regular":
                    for visit in reply["answer"]["facts"][FACT]["witnesses"]:
                        left, right = visit["inputs"]
                        index = 2 * int(left) + int(right)
                        checked += 1
                        if _json(visit["after"]) != _json(c["rows"][index]):
                            differences.append(dict(id=key, language=c["language"], arm=arm, row=index))
    report = badge_grading.grade(cases, points, results)
    return dict(report, positions=sum(map(len, points.values())), targets=len(replies), edges=dict(edges),
                checkedWitnesses=checked, witnessDifferences=differences)


def score(packet):
    return _score(boards(), packet)


def project(report):
    """Conditional evidence only, under the supplied initialization contract."""
    cells = []
    for lang, record in sorted(report["languages"].items()):
        ordinary = record["regular"]["after"]
        guards = record["protection"]["after"]
        positive = ordinary["TP"] + ordinary["FN"]
        negative = ordinary["TN"] + ordinary["FP"]
        exact = {r["expected"]["status"] != "all" for r in report["records"]
                 if r["language"] == lang and r["group"] == "regular" and r["after"]["outcome"] == "exact"}
        if (not any(x["language"] == lang for x in report["witnessDifferences"]) and
                exact == {True, False} and guards["refused"] == guards["total"] > 0 and
                not ordinary["wrong"] and not ordinary["missed"] and not ordinary["regressions"]):
            cells.append(dict(cwe=908, language=lang, contract="explicit-ticket-use-before-initialization",
                              positive=positive, negative=negative, positiveMissed=ordinary["FN"],
                              negativeRetained=ordinary["FP"], unknown=ordinary["unresolved"]))
    return cells


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key in packet["answers"]:
            jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end", "contract")})
            expected["before"][key], expected["after"][key] = packet["answers"][key]
            for group in ("lang-" + c["language"], c["group"]):
                groups.setdefault(group, []).append(key)
    return jobs, expected, groups


class _Timer(cost.Comparison):
    def header(self, jobs, engine):
        sites = [{k: v for k, v in j.items() if k != "contract"} for j in jobs]
        base = super().header(sites, engine)
        return dict(base, jobsSha256=cost._digest(jobs), protocol="ticket-choices-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            query = _request(job, arm)
            files = {job["file"]: job["source"]}
            start = perf_counter_ns()
            view = Inspector(files)
            first = view.decide(query)
            cold.append(perf_counter_ns() - start)
            decision = first.to_dict()
            start = perf_counter_ns()
            second = view.decide(query)
            repeat.append(perf_counter_ns() - start)
            _check(_json(second.to_dict()) == _json(decision), "inconsistent repeat")
            decisions.append([job["id"], decision])
            del view, first, second
        sample = dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions), engineSha256=engine)
        cost._samples(sample, len(jobs))
        return sample, decisions


TIMER = _Timer(FACT, {}, {"returns": "parameters"})
