"""Expression truth on independent Java statements and fixed SARD teaching positions."""
from collections import Counter
from hashlib import sha256
import os
from unittest.mock import patch

from tree_sitter import Parser
from jstring import Request
from jstring.languages import grammar
from jstring.model import children

from . import branch_grading, branch_study, fact_cost as cost, finite_positions, lesson_probe, palette_probe
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "umber"
REGISTERED = "a1a1f6cdc19267cbea60d0f9a39dd717211350e36ac89ae27b13059ca90c2804"
GENERATOR = "c9e9363351fdaa85586b3f79c50c40b9172ffebdfba48385393d2d4ebbe50366"
FACT, MODEL = "truth", {"model": "java32"}
KINDS = {"guard": "if_statement", "expression": "return_statement", "assertion": "assert_statement"}
RULES = {k + "-java": v for k, v in KINDS.items()}
_ARMS = ("before", "after")


def boards():
    from . import umber_cases
    path = HERE / "results" / "umber_cases" / "registration.json"
    checked = umber_cases.registration()
    _check(digest(HERE / "umber_cases.py") == GENERATOR and digest(path) == REGISTERED
           and _json(checked) == _json(read(path)), "wrong independent registration")
    cases = umber_cases.frozen()
    _check(len(cases) == len({c["id"] for c in cases}) == len({c["file"] for c in cases}) == 120,
           "duplicate or missing exercise")
    _check(Counter((c["family"], c["group"], c["split"], c["expected"]) for c in cases) ==
           {(kind, group, split, outcome): weight for kind in KINDS for split in ("calibration", "holdout")
            for group, outcome, weight in (("regular", "always-true", 8), ("regular", "always-false", 8),
                                           ("protection", "unknown", 4))}, "changed distribution")
    return cases


def _term(statement):
    if statement.type == "if_statement":
        outer = statement.child_by_field_name("condition")
        _check(outer and outer.type == "parenthesized_expression" and len(children(outer)) == 1,
               "wrong Java condition")
        return children(outer)[0]
    if statement.type in {"assert_statement", "return_statement"} and children(statement):
        return children(statement)[0]
    return None


def _points(cases, binary=None):
    parser = Parser(grammar("java"))
    actual = {}
    if binary is not None:
        files = {c["file"]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            actual = finite_positions.collect(files, RULES)
    result = {}
    for c in cases:
        node = parser.parse(c["source"].encode()).root_node
        _check(not node.has_error, "bad educational syntax")
        points, stack = [], [node]
        while stack:
            n = stack.pop()
            if n.type in KINDS.values():
                child = _term(n)
                points.append([n.type, *n.byte_range, *(child.byte_range if child else [])])
            stack.extend(n.named_children)
        result[c["id"]] = sorted(points)
        if actual:
            _check(sorted([RULES[k], a, b] for k, a, b in actual[c["file"]]) ==
                   sorted(p[:3] for p in points), "different outer statements")
    return result


def _hit(c, points):
    return any(p[0] == KINDS[c["family"]] and p[3:] == [c["start"], c["end"]]
               for p in points[c["id"]])


def _public(archive, binary):
    src = lesson_probe.sources(archive)
    anchors = lesson_probe.locate(binary, "java", src)
    _check(_json(anchors) == _json(branch_study.raw()["public"]["anchors"]), "different public targets")
    parser = Parser(grammar("java"))
    positions = {}
    for key, info in anchors.items():
        root = parser.parse(src[key]).root_node
        positions[key] = []
        for i, j in info["assertions"]:
            stmt = root.descendant_for_byte_range(i, j)
            _check(stmt.byte_range == (i, j) and stmt.type == "assert_statement", "incorrect statement anchor")
            positions[key].append(list(_term(stmt).byte_range))
    return anchors, positions, src


def _queries(file, start, end, baseline):
    args = file, start, end, FACT
    keys = [Request(*args)]
    if not baseline:
        keys.append(Request(*args, MODEL))
    return keys


def capture(binary, archive, *, baseline=False):
    cases = boards()
    points = _points(cases, binary)
    answers = {c["id"]: palette_probe._execute(c, _queries(c["file"], c["start"], c["end"], baseline))
               for c in cases if _hit(c, points)}
    anchors, positions, src = _public(archive, binary)
    for key, spans in positions.items():
        file = anchors[key]["file"]
        for index, span in enumerate(spans):
            q = _queries(file, *span, baseline)
            name = f"sard-{key}-{index}"
            _check(name not in answers, "duplicate position")
            answers[name] = palette_probe._execute(dict(file=file, source=src[key]), q)
    return dict(points=points, anchors=anchors, positions=positions, answers=answers)


def legacy(packet):
    return dict(packet, answers={k: rows[:1] for k, rows in packet["answers"].items()})


def _verdict(row, file, span, enhanced):
    c = dict(file=file, language="java", start=span[0], end=span[1])
    part = palette_probe._fact(c, row, FACT)
    if enhanced:
        _check(part and part["domain"] == "closed-java32" and part["status"] == row["reason"],
               "wrong Java expression domain")
    if row["reason"] != "solved":
        _check(not part or (not part["complete"] and part["reasons"]), "partial result")
        return "unknown"
    _check(part["complete"] and not part["reasons"] and not row["diagnostics"]
           and part["verdict"] in ("always-true", "always-false"), "bad Boolean result")
    return part["verdict"]


def _primary(cases, packet):
    answers = packet["answers"]
    panels = {}
    for c in cases:
        here = _hit(c, packet["points"])
        _check(here == (c["id"] in answers), "missing or unexpected query")
        for group in ("all", c["family"], c["split"]):
            data = panels.setdefault(group, {k: Counter(exact=0, wrong=0, missed=0, unknown=0,
                                                       refused=0, guardFailures=0) for k in _ARMS})
            for arm, row in zip(_ARMS, answers.get(c["id"], [None, None]), strict=True):
                value = _verdict(row, c["file"], [c["start"], c["end"]], arm == "after") if here else None
                if c["group"] == "protection":
                    data[arm]["refused" if value == "unknown" else "guardFailures"] += 1
                elif not here:
                    data[arm]["missed"] += 1
                elif value == "unknown":
                    data[arm]["unknown"] += 1
                else:
                    data[arm]["exact" if value == c["expected"] else "wrong"] += 1
    return panels


def _review(state, verdict):
    # A true expression cannot fail its assertion. A false expression
    # may never be evaluated. Do not upgrade it to an observed failure.
    if state == "unknown" and verdict == "always-true":
        return "exclude"
    return state


def _classroom(packet):
    from . import pigment_study
    prior = pigment_study.raw()["public"]
    existing = branch_study.raw()["public"]
    anchors = packet["anchors"]
    _check(_json(anchors) == _json(prior["anchors"]) == _json(existing["anchors"]), "wrong public inventory")
    _check(anchors.keys() == packet["positions"].keys(), "missing public file")
    by_arm = {"original": {}, "before": {}, "after": {}}
    transitions, verdicts = Counter(), Counter()
    conflicts = []
    for key, loc in anchors.items():
        file = loc["file"]
        for view in by_arm.values():
            view[key] = []
        for i, (outer, span, left, right) in enumerate(zip(loc["assertions"], packet["positions"][key],
                  existing[branch_grading.LOCAL][key], prior["after"][key], strict=True)):
            _check(outer[0] < span[0] < span[1] < outer[1], "expression outside statement")
            state = branch_grading._pair(left, right, outer, file)[-1]
            by_arm["original"][key].append(state)
            name = f"sard-{key}-{i}"
            for arm, item in zip(_ARMS, packet["answers"][name], strict=True):
                verdict = _verdict(item, file, span, arm == "after")
                by_arm[arm][key].append(_review(state, verdict))
                if arm == "after":
                    verdicts[state + "/" + verdict] += 1
                    if state == "retain" and verdict == "always-true":
                        conflicts.append(name)
            transitions[state + "/" + by_arm["after"][key][-1]] += 1
    cases = lesson_probe.labels()
    scores = {k: branch_grading._score(cases, anchors, rows) for k, rows in by_arm.items()}
    earlier = read(pigment_study.ROOT / "observations.json")["public"]["after"]["combined"]
    _check(_json(scores["original"]) == _json(earlier), "changed previous combined report")
    lost = []
    for a, b in zip(scores["original"]["records"], scores["after"]["records"], strict=True):
        _check(all(a[k] == b[k] for k in ("id", "group", "label", "selected")), "different denominator")
        if bool(a["retained"]) == a["label"] != bool(b["retained"]):
            lost.append(a["id"])
    return dict(scores=scores, transitions=transitions, verdicts=verdicts, conflicts=conflicts,
                regressions=lost, positions=sum(transitions.values()))


def score(packet):
    cases = boards()
    _check(_json(packet["points"]) == _json(_points(cases)), "different statements")
    primary = _primary(cases, packet)
    public = _classroom(packet)
    keys = {f"sard-{k}-{i}" for k, v in packet["positions"].items() for i in range(len(v))}
    keys.update(c["id"] for c in cases if _hit(c, packet["points"]))
    _check(set(packet["answers"]) == keys, "wrong questions")
    return dict(primary=primary, public=public, targets=len(keys),
                positions=sum(map(len, packet["points"].values())) + public["positions"])


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}

    def add(name, file, sha, span, labels):
        jobs.append(dict(id=name, file=file, sha256=sha, start=span[0], end=span[1]))
        expected["before"][name], expected["after"][name] = packet["answers"][name]
        for key in labels:
            groups.setdefault(key, []).append(name)

    for c in boards():
        if c["id"] in packet["answers"]:
            add(c["id"], c["file"], sha256(c["source"].encode()).hexdigest(),
                [c["start"], c["end"]], ("primary", c["group"], c["family"], c["split"]))
    for k, spans in sorted(packet["positions"].items()):
        for i, span in enumerate(spans):
            loc = packet["anchors"][k]
            add(f"sard-{k}-{i}", loc["file"], loc["sha256"], span, ("public",))
    return jobs, expected, groups


def online(jobs, archive):
    files = {c["id"]: c["source"] for c in boards()}
    texts = lesson_probe.sources(archive)
    result = []
    for entry in jobs:
        key = entry["id"]
        src = files[key] if key in files else texts[key.split("-")[1]].decode()
        _check(entry["sha256"] == sha256(src.encode()).hexdigest() and
               0 <= entry["start"] < entry["end"] <= len(src.encode()), "incorrect question text")
        result.append(dict(entry, source=src))
    return result


class _Comparison(cost.Comparison):
    def header(self, jobs, engine):
        clean = []
        for job in jobs:
            record = job.copy()
            if "source" in record:
                _check(sha256(record.pop("source").encode()).hexdigest() == record["sha256"], "changed source")
            clean.append(record)
        return dict(version=1, protocol="java-condition-only-v1", jobsSha256=cost._digest(clean),
                    engineSha256=engine, pairs=cost._PAIRS, fact=self.fact,
                    contracts=dict(before=self.before, after=self.after), answersSha256={})


TIMER = _Comparison(FACT, None, MODEL)
