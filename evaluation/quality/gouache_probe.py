"""Check agreement between paint state and branch decisions in the registered classroom plans."""
from collections import Counter
from time import perf_counter_ns
from unittest.mock import patch
import os

from tree_sitter import Parser

from jstring import Inspector, Request
from jstring.languages import grammar
from . import gouache_grading, fact_cost as cost, finite_positions, palette_probe as previous
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "guarded_events"
ROOT = HERE / "results" / "gouache"
REGISTERED = "0eb38a875d2ad503d1d5f6f66ccab1c05d9b03ce1c54682b79952922229288da"
GENERATOR = "55d56fe7995a6b082f97e048e25aca292a544ca0a5ffa524837cc0a4dbefa77c"
LANGUAGES = frozenset(EXTENSIONS.values())
KINDS = {lang: "if_expression" if lang == "rust" else "if_statement" for lang in LANGUAGES}
RULES = {"decision-" + ext: KINDS[lang] for ext, lang in EXTENSIONS.items()}
ARMS = ("before", "after")


def boards():
    from . import gouache_cases
    path = HERE / "results" / "gouache_cases" / "registration.json"
    _check(digest(HERE / "gouache_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(gouache_cases.registration()) == _json(read(path)), "different registration")
    cases = gouache_cases.frozen()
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
        contract = dict(contract, comparison="condition")
    return Request(c["file"], c["start"], c["end"], FACT, contract)


def _capture(cases, points, baseline=False):
    arms = ARMS[:1] if baseline else ARMS
    answers = {c["id"]: previous._execute(c, [_request(c, arm) for arm in arms])
               for c in cases if previous._hit(c, points)}
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: r[:1] for k, r in packet["answers"].items()})


def _observe(c, row, arm):
    fact = previous._fact(c, row, FACT)
    if row["reason"] != "solved":
        _check(fact is None or (fact["complete"] is False and fact["reasons"]
                               and not fact["witnesses"] and not fact["states"]), "partial decision")
        return None
    # Plain membership is not enough to conclude anything about correlation.
    _check(fact["complete"] and not fact["reasons"] and not row["diagnostics"], "incomplete observation")
    if arm == "before":
        _check("comparison" not in fact, "changed original contract")
        return None
    _check(fact["comparison"] == "condition" and fact["phase"] == "before"
           and fact["inputCount"] == 4 and len(fact["parameters"]) == 2, "different observation")
    target, where = fact["target"], fact["conditionSite"]
    for site in (target, where, *fact["events"], *fact["parameters"]):
        _check(site["file"] == c["file"], "different source")
        previous._span(c, site)
    _check(target["byteOffset"] == {"start": c["start"], "end": c["end"]}
           and target["block"] == where["block"] and
           c["start"] < where["byteOffset"]["start"] < where["byteOffset"]["end"] < c["end"],
           "different decision")
    for loc, event in zip(fact["events"], c["contract"]["events"], strict=True):
        _check(loc["byteOffset"] == {k: event[k] for k in ("start", "end")}, "different marker")
    for w in fact["witnesses"]:
        _check(w["blocks"][0] == 0 and w["blocks"][-1] == target["block"]
               and w["before"] == w["after"], "incomplete route")
    _check(fact["before"] == fact["states"] == fact["after"] ==
           sorted({w["before"] for w in fact["witnesses"]}), "inconsistent support")
    return {k: fact[k] for k in ("status", "reachedInputs", "witnesses")}


def _score(cases, packet):
    points, replies = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(_points(cases)),
           "different syntax locations")
    _check(replies.keys() == {c["id"] for c in cases if previous._hit(c, points)}, "different query set")
    results = {arm: {} for arm in ARMS}
    checked = 0
    for c in cases:
        key = c["id"]
        if key in replies:
            for arm, reply in zip(results, replies[key], strict=True):
                value = _observe(c, reply, arm)
                results[arm][key] = value
                if value is not None:
                    checked += len(value["witnesses"])
    report = gouache_grading.grade(cases, points, results)
    return dict(report, positions=sum(map(len, points.values())), targets=len(replies), witnesses=checked)


def score(packet):
    return _score(boards(), packet)


def project(report):
    """Compare two explicit descriptions of the same paint state."""
    cells = []
    for lang, record in sorted(report["languages"].items()):
        ordinary, guards = record["regular"], record["protection"]
        new = ordinary["after"]
        exact = {r["positive"] for r in report["records"] if r["language"] == lang and
                 r["group"] == "regular" and r["after"]["outcome"] == "exact" and
                 r["expected"]["status"] != "unreachable"}
        if (exact == {False, True} and guards["after"]["refused"] == guards["cases"] > 0
                and not ordinary["regressions"] and not guards["regressions"]
                and not new["wrong"] and not new["missed"]):
            cells.append(dict(cwe=372, language=lang, contract="event-membership-equals-condition",
                              positive=new["TP"] + new["FN"], negative=new["TN"] + new["FP"],
                              positiveMissed=new["FN"], negativeRetained=new["FP"], unknown=new["unknown"]))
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
        return dict(base, jobsSha256=cost._digest(jobs), protocol="condition-choices-v1")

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


TIMER = _Timer(FACT, {}, {"comparison": "condition"})
