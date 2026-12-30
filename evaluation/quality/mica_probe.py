"""Compare exact finite enumeration to exact interval partitions for drawing SQL."""
from collections import Counter
import os
from time import perf_counter_ns
from unittest.mock import patch

from tree_sitter import Parser
from jstring import Inspector, Request
from jstring.languages import grammar
from . import fact_cost as cost, finite_positions
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "sql_predicate"
ROOT = HERE / "results" / "mica"
REGISTERED = "6363c46588b504b081e185a60ed209c35083a2b670a727372cbdc33e63c8b69b"
GENERATOR = "1628cbbefb398e7d752ac1359720fe20581b442ccf29c4c145d62c20a5944fdb"
LANGUAGES = frozenset({"sql"})
EXTENSIONS = {"sql": "sql"}
RULES = {"where-sql": "where"}
_ARMS = ("before", "after")
_UNKNOWN = "unknown"


def boards():
    from . import mica_cases
    record = HERE / "results" / "mica_cases" / "registration.json"
    _check(digest(record) == REGISTERED and digest(HERE / "mica_cases.py") == GENERATOR
           and _json(mica_cases.registration()) == _json(read(record)), "changed registration")
    cases = mica_cases.frozen()
    _check(len(cases) == len({c["id"] for c in cases}) == len({c["file"] for c in cases}) == 112,
           "missing or repeated exercise")
    _check(Counter((c["split"], c["group"], c["expected"]) for c in cases) ==
           {(split, group, outcome): weight for split, size in (("calibration", 32), ("holdout", 16))
            for group, outcome, weight in (("regular", "over", size), ("regular", "within", size),
                                           ("protection", "unknown", 8))}, "different partition")
    for c in cases:
        domain = c["contract"]
        _check(1 <= domain["maxKey"] - domain["minKey"] + 1 <= 4096 and
               -32767 <= domain["minKey"] <= domain["maxKey"] <= 32767, "outside enumeration study")
        if c["group"] == "regular":
            _check((domain["maxKey"]-domain["minKey"]+1)*domain["rowsPerKey"] >= 1_000_000,
                   "expected a large assumed table")
            _check(c["expected"] == ("over" if c["rows"] > domain["maximumRows"] else "within"),
                   "wrong row threshold")
    return cases


def _locations(cases, binary=None):
    names = {c["id"]: f"Q{i}.sql" for i, c in enumerate(cases)}
    if binary is not None:
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        return {key: [[a, b] for _, a, b in hits[file]] for key, file in names.items()}
    parser, points = Parser(grammar("sql")), {}
    for c in cases:
        stack = [parser.parse(c["source"].encode()).root_node]
        spans = []
        while stack:
            node = stack.pop()
            if node.type == "where":
                spans.append(list(node.byte_range))
            stack.extend(node.named_children)
        points[c["id"]] = sorted(spans)
    return points


def _hit(c, points):
    return [c["start"], c["end"]] in points[c["id"]]


def _finite(c):
    """A fair finite baseline can issue multiple requests for the same WHERE."""
    domain = c["contract"]
    data = c["source"].encode()
    root = Parser(grammar("sql")).parse(data).root_node
    node = root.descendant_for_byte_range(c["start"], c["end"])
    stack, fields = [node], []
    while stack:
        token = stack.pop()
        if token.type == "field":
            field = token.child_by_field_name("name")
            if field and field.text.lower() == domain["column"].lower().encode():
                fields.append(field.byte_range)
        stack.extend(token.named_children)
    if not fields:
        return []
    a, b = min(fields)
    upper = domain["maxKey"] + 1
    return [dict(columns=[dict(start=a, end=b, values=list(range(i, min(i+256, upper))))])
            for i in range(domain["minKey"], upper, 256)]


def _questions(job, arm):
    span = job["file"], job["start"], job["end"], FACT
    return [Request(*span, option) for option in job[arm]]


def _job(c):
    return dict(id=c["id"], file=c["file"], source=c["source"], start=c["start"], end=c["end"],
                before=_finite(c), after=[c["contract"]])


def _run(job, baseline):
    arms = _ARMS[:1] if baseline else _ARMS
    queries = [q for arm in arms for q in _questions(job, arm)]
    files = {job["file"]: job["source"]}
    forward = [x.to_dict() for x in Inspector(files).decide_many(queries)]
    reverse = [x.to_dict() for x in Inspector(files).decide_many(reversed(queries))]
    _check(_json(forward) == _json(reverse[::-1]) and len(forward) == len(queries), "unstable decisions")
    old = len(job["before"])
    return [forward[:old]] if baseline else [forward[:old], forward[old:]]


def _capture(cases, points, baseline=False):
    rows = {c["id"]: _run(_job(c), baseline) for c in cases if _hit(c, points)}
    return dict(points=points, answers=rows)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _locations(cases, binary), baseline)


def legacy(packet):
    return dict(packet, answers={key: rows[:1] for key, rows in packet["answers"].items()})


def _spans(values):
    result = []
    for n in sorted(values):
        if result and result[-1][1] + 1 == n:
            result[-1][1] = n
        else:
            result.append([n, n])
    return result


def _decision(c, response):
    if response["reason"] != "solved":
        _check(response["reason"] in {"indeterminate", "unsupported", "exhausted", "invalid_source",
                                      "invalid_input"} and response["diagnostics"], "unexplained response")
        return None
    answer = response["answer"]
    _check(not response["diagnostics"] and answer["language"] == "sql" and answer["file"] == c["file"]
           and answer["byteOffset"] == dict(start=c["start"], end=c["end"]), "different target")
    part = answer["facts"][FACT]
    _check(part["complete"] is True and not part["reasons"] and part["status"] == "exact"
           and part["byteOffset"] == answer["byteOffset"], "inconsistent result")
    return part


def _normalize(c, arm, rows):
    domain = c["contract"]
    lo, hi, weight = (domain[k] for k in ("minKey", "maxKey", "rowsPerKey"))
    count = len(_finite(c)) if arm == "before" else 1
    _check(len(rows) == count, "wrong number of decisions")
    parts = [_decision(c, row) for row in rows]
    if not parts or any(p is None for p in parts):
        return None
    if arm == "before":
        bits = ["".join(p[k + "Bits"] for p in parts) for k in ("true", "false", "unknown")]
        _check(all(len(b) == hi-lo+1 and set(b) <= {"1", "0"} for b in bits)
               and all(row.count("1") == 1 for row in zip(*bits, strict=True)), "invalid finite table")
        truth, _, missing = (_spans(i+lo for i, b in enumerate(s) if b == "1") for s in bits)
        n = bits[0].count("1") * weight
        return dict(ranges=truth, unknownRanges=missing, rows=n,
                    expected="over" if n > domain["maximumRows"] else "within")
    p, = parts
    _check(p["kind"] == "sql-key-ranges" and p["references"] and p["assumptions"]
           and p["column"] == domain["column"].lower() and p["rows"] == p["counts"]["true"]
           and all(p[k] == domain[k] for k in ("minKey", "maxKey", "rowsPerKey", "maximumRows"))
           and 1 <= p["partitions"] <= 129, "missing range evidence")
    seen = set()
    for label, field in (("true", "ranges"), ("false", "falseRanges"), ("unknown", "unknownRanges")):
        ranges = p[field]
        _check(all(type(a) is type(b) is int and lo <= a <= b <= hi for a, b in ranges),
               "invalid range")
        values = {v for a, b in ranges for v in range(a, b+1)}
        _check(ranges == _spans(values) and seen.isdisjoint(values)
               and p["counts"][label] == len(values)*weight, "overlap or incorrect count")
        seen.update(values)
    _check(len(seen) == hi-lo+1, "incomplete partition")
    return dict(ranges=p["ranges"], unknownRanges=p["unknownRanges"], rows=p["rows"], expected=p["comparison"])


def _grade(c, arm, rows):
    guard = c["group"] == "protection"
    if rows is None:
        return "guardFailures" if guard else "missed", False
    output = _normalize(c, arm, rows)
    if guard:
        refused = output is None and all(r["reason"] not in ("invalid_input", "invalid_source") for r in rows)
        return ("refused" if refused else "guardFailures"), False
    if output is None:
        return "unknown", True
    target = {k: c[k] for k in ("ranges", "unknownRanges", "rows", "expected")}
    return ("exact" if _json(target) == _json(output) else "wrong"), output["expected"] != "within"


def _score(cases, packet):
    points, answers = packet["points"], packet["answers"]
    _check(_json(_locations(cases)) == _json(points), "different WHERE positions")
    _check(set(answers) == {c["id"] for c in cases if _hit(c, points)}, "wrong target set")
    fields = "exact wrong unknown missed refused guardFailures TP TN FP FN requests".split()
    groups, regressions = {}, []
    reasons = {arm: Counter() for arm in _ARMS}
    for c in cases:
        hit = _hit(c, points)
        labels = []
        for arm, records in zip(_ARMS, answers.get(c["id"], [None, None]), strict=True):
            state, sent = _grade(c, arm, records)
            labels.append(state)
            reasons[arm].update(r["reason"] for r in (records or []))
            for tag in ("total", c["group"], c["split"]):
                item = groups.setdefault(tag, {name: Counter(dict.fromkeys(fields, 0)) for name in _ARMS})[arm]
                item[state] += 1
                item["requests"] += len(records or [])
                if c["group"] == "regular":
                    positive = c["expected"] == "over"
                    item[("T" if sent == positive else "F") + ("P" if sent else "N")] += 1
        if labels[0] in ("exact", "refused") and labels[0] != labels[1]:
            regressions.append(c["id"])
        _check(hit or labels[1] in ("missed", "guardFailures"), "incorrect locator credit")
    return dict(positions=sum(map(len, points.values())), targets=len(answers), reasons=reasons,
                regressions=regressions, **groups)


def score(packet):
    return _score(boards(), packet)


def project(scores):
    """One teaching contract. Only the stipulated ordered access has this row count."""
    after = scores["total"]["after"]
    if (after["exact"] != 96 or after["refused"] != 16 or scores["regressions"]
            or after["TP"] != 48 or after["TN"] != 48):
        return []
    held = scores["holdout"]["after"]
    _check(held["TP"] == held["TN"] == 16, "changed held distribution")
    return [dict(cwe=1094, language="sql", contract="assumed-dense-index-ranges",
                 positive=held["TP"], negative=held["TN"], positiveMissed=0, negativeRetained=0, unknown=0)]


def workload(packet):
    jobs, expected, groups = [], {a: {} for a in _ARMS}, {}
    for c in boards():
        if _hit(c, packet["points"]):
            jobs.append(_job(c))
            for arm, rows in zip(_ARMS, packet["answers"][c["id"]], strict=True):
                expected[arm][c["id"]] = dict(decisions=rows)
            for tag in (c["group"], c["split"], "one" if len(jobs[-1]["before"]) == 1 else "other"):
                groups.setdefault(tag, []).append(c["id"])
    return jobs, expected, groups


class _RangeComparison(cost.Comparison):
    def header(self, jobs, engine):
        return dict(version=1, protocol="sql-per-position-requests-v1", jobsSha256=cost._digest(jobs),
                    engineSha256=engine, pairs=cost._PAIRS, fact=self.fact, answersSha256={},
                    contracts=dict(before="finite batches of 256", after="dense integer key ranges"))

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            queries = _questions(job, arm)
            files = {job["file"]: job["source"]}
            start = perf_counter_ns()
            view = Inspector(files)
            first = view.decide_many(queries)
            cold.append(perf_counter_ns() - start)
            output = [r.to_dict() for r in first]
            start = perf_counter_ns()
            check = view.decide_many(queries)
            repeat.append(perf_counter_ns() - start)
            _check(_json(output) == _json([r.to_dict() for r in check]), "changed repeat")
            decisions.append([job["id"], dict(decisions=output)])
            del view, first, check
        sample = dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions), engineSha256=engine)
        cost._samples(sample, len(jobs))
        return sample, decisions


TIMER = _RangeComparison(FACT, None, None)
