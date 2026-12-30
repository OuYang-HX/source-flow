"""Check explicitly documented direct calls against a selected caller, as inert text."""
from collections import Counter
import os
from time import perf_counter_ns
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Inspector
from jstring.architecture import Architecture
from jstring.languages import grammar
from . import fact_cost as cost, finite_positions
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "chapter"
GENERATOR = "9eba6e88e19cd10cdcf4646cd44aefd827d0fbdc4c75e0e7bf488955106c2427"
REGISTERED = "09f578da3a254d6515ede3f148469440ffedca823eb7f5fc736697b7520d0078"
RULES = {"routine-java": "method_declaration", "routine-py": "function_definition"}
LANGUAGES = {"java", "python"}
ARMS = ("before", "after")


def boards():
    from . import chapter_cases
    path = HERE / "results" / "chapter_cases" / "registration.json"
    _check(digest(HERE / "chapter_cases.py") == GENERATOR and digest(path) == REGISTERED and
           _json(chapter_cases.registration()) == _json(read(path)), "different exercise registration")
    cases = chapter_cases.frozen()
    _check(len(cases) == len({c["id"] for c in cases}) == 72 and
           Counter((c["language"], c["group"], c["split"]) for c in cases) ==
           {(lang, group, split): n for lang in LANGUAGES for split in ("calibration", "holdout")
            for group, n in (("regular", 16), ("protection", 2))}, "different exercise manifest")
    return cases


def _points(cases, binary=None):
    points = {c["id"]: [] for c in cases}
    parsers, files, mapping = {}, {}, {}
    for case in cases:
        key, lang = case["id"], case["language"]
        for name, source in sorted(case["sources"].items()):
            ext = name.rsplit(".", 1)[-1]
            _check(EXTENSIONS[ext] == lang, "different grammar")
            if binary is None:
                if lang not in parsers:
                    parsers[lang] = Parser(grammar(lang))
                stack = [parsers[lang].parse(source.encode()).root_node]
                while stack:
                    node = stack.pop()
                    if node.type == RULES["routine-" + ext]:
                        points[key].append([name, *node.byte_range])
                    stack.extend(node.named_children)
            else:
                label = f"Page{len(files)}.{ext}"
                mapping[label] = key, name
                files[label] = (None, source, [])
    if binary is not None:
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(files, RULES)
        for label, group in hits.items():
            key, name = mapping[label]
            points[key].extend([name, a, b] for _, a, b in group)
    return {key: sorted(items) for key, items in points.items()}


def _job(c):
    # Never give the analyzer the list of expected call sites.
    return {k: c[k] for k in ("id", "caller", "documented", "sources")}


def _contract(job, arm):
    if arm == "before":
        file = job["caller"][0]
        return dict(version=1, kind="dependencies", source=file,
                    allowed=sorted({r[0] for r in job["documented"]} - {file}))
    return dict(version=1, kind="documented-calls", caller=job["caller"], documented=job["documented"])


def _ask(scope, question):
    return scope.describe(dict(question, snapshot=scope.snapshot))


def _capture(cases, points, baseline=False):
    outputs = {}
    for case in cases:
        job = _job(case)
        if job["caller"] not in points[job["id"]]:
            continue
        scope = Architecture(Inspector(job["sources"]))
        queries = [_contract(job, arm) for arm in (ARMS[:1] if baseline else ARMS)]
        rows = [_ask(scope, q) for q in queries]
        again = [_ask(scope, q) for q in reversed(queries)]
        fresh = [_ask(Architecture(Inspector(job["sources"])), q) for q in queries]
        _check(_json(rows) == _json(again[::-1]) == _json(fresh), "order changed a response")
        outputs[job["id"]] = rows
    return dict(anchors=points, answers=outputs)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, _points(cases, binary), baseline)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def _expected(c):
    known = {tuple(d) for d in c["documented"]}
    edges = [(s["span"], s["target"]) for s in c["sites"]]
    seen = {tuple(d) for _, d in edges if d is not None}
    pending = any(d is None for _, d in edges)
    missing = seen - known
    _check(not pending if c["group"] == "regular" else pending and not missing, "wrong group")
    status = "deviation" if missing else "unknown" if pending else "conforms"
    return dict(status=status, complete=not pending, missing=len(missing) if missing or not pending else None,
                sites=[dict(span=span, target=d, role="unresolved" if d is None else
                            "documented" if tuple(d) in known else "undocumented") for span, d in edges],
                definitions=[dict(span=c["caller"], role="caller")] + [
                    dict(span=list(ref), role="observed" if ref in seen else "uncertain" if pending else "unobserved")
                    for ref in sorted(known)])


def _observed(case, row, anchors):
    def span(result, declaration=True):
        offsets = result["byteOffset"]
        loc = [result["file"], offsets["start"], offsets["end"]]
        data = case["sources"][loc[0]].encode()
        _check(type(loc[1]) is type(loc[2]) is int and 0 <= loc[1] < loc[2] <= len(data) and
               result["line"] == 1 + data[:loc[1]].count(b"\n") and (not declaration or loc in anchors),
               "invalid result position")
        return loc

    edges = []
    for site in row["sites"]:
        _check(span(site["caller"]) == case["caller"], "unexpected caller")
        target = span(site["target"]) if site["target"] is not None else None
        edges.append(dict(span=span(site, False), target=target, role=site["role"]))
    definitions = [dict(span=span(d), role=d["role"]) for d in row["definitions"]]
    return dict(status=row["status"], complete=row["complete"], missing=row["observed"],
                sites=sorted(edges, key=lambda d: d["span"]), definitions=definitions)


def _records(cases, packet):
    positions, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(positions) == _json(_points(cases)),
           "changed declaration locations")
    _check(answers.keys() == {c["id"] for c in cases if c["caller"] in positions[c["id"]]},
           "changed response set")
    for c in cases:
        key, truth = c["id"], _expected(c)
        hit = key in answers
        seen = truth["status"] == "deviation"
        row = {field: c[field] for field in ("id", "group", "split", "language")}
        row.update(expected=truth, located=hit)
        for i, arm in enumerate(ARMS):
            reply = answers[key][i] if hit else None
            status = reply["status"] if hit else "missed"
            evidence = None
            if arm == "after" and hit:
                _check(len(answers[key]) == 2, "different options")
                evidence = _observed(c, reply, positions[key])
                exact = _json(evidence) == _json(truth) and reply["check"] == "documented-calls"
            else:
                exact = status == truth["status"]
            regular = c["group"] == "regular"
            sent = hit and status != "conforms"
            outcome = ("missed" if not hit else ("exact" if regular else "refused") if exact
                       else "unresolved" if regular and status == "unknown" else "wrong")
            row[arm] = dict(outcome=outcome, status=status, evidence=evidence, sent=sent,
                            queue=("T" if sent == seen else "F") + ("P" if sent else "N") if regular else None)
        yield row


def _tally(records):
    group = {}
    for kind in ("regular", "protection"):
        items = [row for row in records if row["group"] == kind]
        stats = {}
        for arm in ARMS:
            counts = Counter(row[arm]["outcome"] for row in items)
            counts.update(row[arm]["queue"] for row in items if row[arm]["queue"])
            keys = (("exact", "wrong", "unresolved", "missed", "TP", "FP", "TN", "FN") if kind == "regular"
                    else ("refused", "wrong", "missed"))
            good = "exact" if kind == "regular" else "refused"
            stats[arm] = dict({k: counts[k] for k in keys}, total=len(items),
                              regressions=sum(row["before"]["outcome"] == good and row[arm]["outcome"] != good
                                              for row in items))
        group[kind] = stats
    return group


def _score(cases, packet):
    records = list(_records(cases, packet))
    return dict(positions=sum(map(len, packet["anchors"].values())), targets=len(packet["answers"]),
                calls=sum(len(c["sites"]) for c in cases), total=_tally(records), records=records,
                languages={k: _tally([r for r in records if r["language"] == k]) for k in sorted(LANGUAGES)},
                splits={k: _tally([r for r in records if r["split"] == k]) for k in ("calibration", "holdout")})


def score(packet):
    return _score(boards(), packet)


def project(report):
    result = []
    for lang, stats in sorted(report["languages"].items()):
        checks, guards = stats["regular"]["after"], stats["protection"]["after"]
        if checks["exact"] != 32 or guards["refused"] != 4:
            continue
        held = _tally([r for r in report["records"] if r["language"] == lang and r["split"] == "holdout"])
        passed = held["regular"]["after"]
        if passed["TP"] != 8 or passed["TN"] != 8:
            continue
        result.append(dict(cwe=1110, language=lang, contract="declared-direct-call-relationships",
                           positive=passed["TP"] + passed["FN"], negative=passed["TN"] + passed["FP"],
                           positiveMissed=passed["FN"], negativeRetained=passed["FP"], unknown=passed["unresolved"]))
    return result


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key in packet["answers"]:
            jobs.append(_job(c))
            expected["before"][key], expected["after"][key] = packet["answers"][key]
            for group in (c["group"], "split-" + c["split"], "lang-" + c["language"]):
                groups.setdefault(group, []).append(key)
    return jobs, expected, groups


class _Timer(cost.Comparison):
    def header(self, jobs, engine):
        selected = [dict(id=c["id"], file=c["caller"][0], source=c["sources"][c["caller"][0]],
                         start=c["caller"][1], end=c["caller"][2]) for c in jobs]
        return dict(super().header(selected, engine), jobsSha256=cost._digest(jobs),
                    protocol="documented-call-comparison-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        for job in jobs:
            question = _contract(job, arm)
            start = perf_counter_ns()
            scope = Architecture(Inspector(job["sources"]))
            row = _ask(scope, question)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            again = _ask(scope, question)
            repeat.append(perf_counter_ns() - start)
            _check(_json(row) == _json(again), "different repeat")
            decisions.append([job["id"], row])
            del scope, row, again
        sample = dict(cold=cold, repeat=repeat, answersSha256=cost._digest(decisions), engineSha256=engine)
        cost._samples(sample, len(jobs))
        return sample, decisions


TIMER = _Timer("architecture", {"kind": "dependencies"}, {"kind": "documented-calls"})
