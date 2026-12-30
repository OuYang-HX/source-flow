"""Grouped questions on arithmetic inputs, references and changed truth tables."""
from __future__ import annotations

from collections import Counter
from importlib import import_module
from itertools import product
import os
from pathlib import Path
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from . import (atlas, easel_probe, finite_positions, fresco_probe as old, paired_questions as grade,
               palette_probe, trellis_probe as earlier)
from .replay import _check, _json
from .scaling import HERE, digest, read

SCENARIOS = ("motif", "charcoal", "layer")
SIDES = grade.ARMS
REGISTER = HERE / "results" / "operands_cases" / "registration.json"
ALIAS = dict(old.last.NAMED, effects="scalar-aliases")
OPTIONS = {"motif": (old.last.NAMED, dict(old.last.NAMED, operators="eager")),
           "charcoal": (old.SCALAR, ALIAS)}
SCALAR_LABELS = ("literal-only", "parameter-component", "mixed")
OLD_CASES = ("stencil", "border")
SUMMARY = ("verdict", "counts", "essential", "witnesses")


def registration(name):
    _check(name in SCENARIOS, "unknown question set")
    module = import_module("." + name + "_cases", __package__)
    cases = module.cases()
    return cases, dict(generator=digest(HERE / (name + "_cases.py")), hashes=module.registration(),
                       cases=atlas._hash(cases), size=len(cases))


def boards(name):
    if name in OLD_CASES:
        rows = old.boards(name) if name == "stencil" else easel_probe.boards(name)
        return [dict(c, model=name) for c in rows if c["language"] == "cpp"]
    rows, identity = registration(name)
    _check(_json(identity) == _json(read(REGISTER)[name]), "changed classroom materials")
    levels, languages = {
        "motif": (dict(dict.fromkeys(SCALAR_LABELS, 4), unknown=3), set(old.EXT) - {"sql"}),
        "charcoal": ({"literal-only": 6, "parameter-component": 6, "unknown": 6}, {"cpp"}),
        "layer": ({"equal": 6, "different": 6, "unknown": 3}, set(old.EXT)),
    }[name]
    expected = {(lang, split, label): n for lang in languages for split in grade.SPLITS
                for label, n in levels.items()}
    _check(Counter((r["language"], r["split"], r["expected"]) for r in rows) == expected,
           "different population")
    _check([c["id"] for c in rows] == sorted({c["id"] for c in rows}), "unordered ids")
    for lang in languages:
        sets = [{r["family"] for r in rows if r["language"] == lang and r["split"] == split}
                for split in grade.SPLITS]
        _check(sets[0] and sets[1] and not sets[0] & sets[1], "overlapping families")
    for c in rows:
        regular = c["expected"] != "unknown"
        _check(c["group"] == ("regular" if regular else "protection"), "different guard")
        _check(Path(c["file"]).suffix == "." + old.EXT[c["language"]], "different extension")
        for part in ([c[k] for k in SIDES] if name == "layer" else [c]):
            _check(0 <= part["start"] < part["end"] <= len(part["source"].encode()), "invalid question site")
        if name == "layer":
            left, right = (c[arm]["rows"] for arm in SIDES)
            if regular:
                size = 27 if c["language"] == "sql" else 8
                _check(len(left) == len(right) == size and (left == right) == (c["expected"] == "equal")
                       and all(type(v) is bool or (v is None and size == 27) for v in left + right),
                       "invalid independent truth table")
            else:
                _check(left is None and right is None, "unknown pair has concrete outcomes")
        elif regular:
            leaves = c["leaves"]
            _check(leaves and leaves == [list(t) for t in sorted(set(map(tuple, leaves)))]
                   and all(0 <= i < j <= len(c["source"].encode()) for i, j in leaves), "invalid source label")
        else:
            _check(c["leaves"] is None, "unexpected answer for protected read")
    return [dict(c, model=name) for c in rows]


def _rules(name):
    return {key: rule for key, rule in earlier.rules("sprig").items()
            if key.startswith("call-") and (name == "motif" or key.endswith("-cpp"))}


def selectors(name):
    if name == "layer":
        return old.selectors("toggle")
    return {name + ".yml": finite_positions.render(_rules(name))}


def points(name, cases, binary=None):
    """Expand every call container to *all* its plain argument ranges before grading."""
    if name == "layer":
        pairs = [dict(c[arm], id=c["id"] + arm, language=c["language"]) for c in cases for arm in SIDES]
        return old._boolean_ranges(pairs, binary)
    names = {c["id"]: f"Card{i}." + old.EXT[c["language"]] for i, c in enumerate(cases)}
    rules = _rules(name)
    if binary is not None:
        files = {names[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            actual = finite_positions.collect(files, rules)
    parsers, result = {}, {}
    for c in cases:
        lang, key = c["language"], c["id"]
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        root = parsers[lang].parse(c["source"].encode()).root_node
        rule = "call-" + old.EXT[lang]
        matches = None if binary is None else set(map(tuple, actual[names[key]]))
        stack, selected = [root], []
        while stack:
            call = stack.pop()
            stack.extend(call.named_children)
            anchor = (rule, *call.byte_range)
            if call.type != rules[rule] or matches is not None and anchor not in matches:
                continue
            args = call.child_by_field_name("arguments")
            if args is not None:
                selected.extend([call.start_byte, call.end_byte, arg.start_byte, arg.end_byte]
                                for arg in args.named_children if not arg.is_extra)
        result[key] = sorted(selected)
    return result


def located(name, c, places):
    if name == "layer":
        return all(any((p["start"], p["end"]) == (c[s]["start"], c[s]["end"])
                       for p in places[c["id"] + s]) for s in SIDES)
    return any(p[2:] == [c["start"], c["end"]] for p in places[c["id"]])


def job(name, c):
    return earlier.job("frieze" if name == "layer" else "sprig", c)


def arguments(item):
    options = dict(inputs="columns", nulls="possible") if item["language"] == "sql" else dict(inputs="parameters")
    return dict(earlier.arguments(item), facts=old.FACT, pair_by_context=True, contract=options)


def observe(name, c, baseline):
    item = job(name, c)
    if name != "layer":
        options = OPTIONS["charcoal" if name in OLD_CASES else name]
        queries = [Request(item["file"], item["start"], item["end"], earlier.FACT, opt)
                   for opt in (options[:1] if baseline else options)]
        return palette_probe._execute(item, queries)
    args = arguments(item)
    plain = earlier._run(args)
    if baseline:
        return [plain]
    extra = earlier._run(dict(args, align_boolean_inputs=True))
    stripped = dict(extra, items=[{k: v for k, v in item.items() if k != "booleanDelta"}
                                  for item in extra["items"]])
    _check(stripped.pop("booleanAlignment") == ("column" if c["language"] == "sql" else "position")
           and stripped == plain, "alignment changed review decisions or original evidence")
    return [plain, extra]


def capture(name, binary, *, baseline=False):
    cases = boards(name)
    anchors = points(name, cases, binary)
    answers = {c["id"]: observe(name, c, baseline) for c in cases if located(name, c, anchors)}
    return dict(anchors=anchors, answers=answers)


def truth(c):
    """Recompute first changed row and exact counts from independent truth labels."""
    left, right = (c[arm]["rows"] for arm in SIDES)
    domain = (False, True, None) if c["language"] == "sql" else (False, True)
    first = None
    count = passing = 0
    for inputs, a, b in zip(product(domain, repeat=3), left, right, strict=True):
        if a is not b:
            count += 1
            if first is None:
                first = dict(inputs=list(inputs), before=a, after=b)
        passing += (a is True) != (b is True)
    return dict(complete=True, reason="solved", side=None, verdict="different" if count else "equal",
                rows=len(left), same=len(left) - count, different=count, whereChanged=passing, first=first)


def _delta(c, report, arm):
    guard = c["group"] == "protection"
    items = report["items"]
    if len(items) != 1 or not all(key in items[0] for key in SIDES):
        return dict(sent=True, outcome="unpaired")
    item = items[0]
    facts = []
    for side in SIDES:
        _check(item[side]["byteOffset"] == {key: c[side][key] for key in ("start", "end")},
               "mismatched Boolean range")
        facts.append(item[side]["facts"][old.FACT])
    if arm == "before":
        # This is an intentionally limited *proxy*, not a claim made by
        # the old engine. Summary equality need not imply row identity.
        if not all(f["complete"] for f in facts):
            return dict(sent=True, outcome="refused" if guard else "unknown")
        changed = any(facts[0][k] != facts[1][k] for k in SUMMARY)
        return dict(sent=changed, outcome="failed" if guard else
                    "exact" if changed == (c["expected"] == "different") else "wrong")
    extra = item["booleanDelta"]
    if not extra["complete"]:
        _check(extra["verdict"] == "unknown" and extra["first"] is None, "partial comparison")
        refuse = guard and extra["reason"] not in ("invalid_input", "invalid_source")
        return dict(sent=True, outcome="refused" if refuse else "failed" if guard else "unknown",
                    reason=extra["reason"])
    _check(all(f["complete"] for f in facts), "completed comparison of incomplete facts")
    return dict(sent=extra["verdict"] != "equal", outcome="failed" if guard else
                "exact" if _json(extra) == _json(truth(c)) else "wrong")


def _sources(c, response, arm):
    if response["reason"] in {"invalid_input", "invalid_source"}:
        return dict(sent=True, outcome="failed" if c["group"] == "protection" else "unknown",
                    reason=response["reason"])
    result = earlier._origin(c, response)
    if response["reason"] != "solved":
        result["reason"] = response["reason"]
    elif arm == "after":
        data = response["answer"]["facts"][earlier.FACT]
        if c["model"] == "motif":
            _check(data["operators"] == "eager", "missing operator assumption")
        else:
            _check(data["effects"] == "scalar-aliases", "missing alias assumption")
            for node in data["nodes"]:
                for event in node.get("events", ()):
                    _check(event["file"] == c["file"] and event["role"] in {"read", "write", "alias"},
                           "incorrect reference evidence")
                    palette_probe._span(c, event)
    return result


def score(name, packet):
    cases = boards(name)
    anchors, answers = packet["anchors"], packet["answers"]
    _check(anchors == points(name, cases), "different positions")
    _check(set(answers) == {c["id"] for c in cases if located(name, c, anchors)}, "incomplete capture")
    rows = []
    for c in cases:
        key = c["id"]
        rec = {k: c[k] for k in ("id", "language", "family", "split", "group", "expected")}
        rec["positive"] = c["expected"] in {"different", "mixed", "parameter-component"}
        if key in answers:
            before, after = answers[key]
            for arm, response in zip(SIDES, (before, after), strict=True):
                rec[arm] = (_delta if name == "layer" else _sources)(c, response, arm)
            if name == "layer":
                stripped = dict(after, items=[{k: v for k, v in row.items() if k != "booleanDelta"}
                                              for row in after["items"]])
                _check(stripped.pop("booleanAlignment") == ("column" if c["language"] == "sql" else "position")
                       and _json(stripped) == _json(before), "changed actual review")
                rec["queue"] = [x["summary"]["needsReview"] for x in answers[key]]
        else:
            for arm in SIDES:
                rec[arm] = dict(outcome="missed", sent=False)
        rows.append(rec)
    return old.summarize("paint_columns" if name == "layer" else "stencil",
                         rows, sum(map(len, anchors.values())), len(answers))


def workload(name, packet):
    return grade.workload(boards(name), packet["answers"], lambda c: job(name, c))
