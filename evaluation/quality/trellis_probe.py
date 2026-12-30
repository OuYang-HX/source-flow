"""Observe and grade expression leaves and paired values without executing programs."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from importlib import import_module
import json
import os
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Request
from jstring.languages import grammar
from jstring.review import review
from jstring.review_context import context_pages
from . import axis_probe as axis, finite_positions, paired_questions, palette_probe as prior
from .replay import _check, _json
from .scaling import HERE, digest, read

SCENARIOS = ("sprig", "vine", "frieze")
SIDES = ("before", "after")
ROOT = HERE / "results" / "trellis_cases"
LOCAL = {"boundary": "function", "returns": "expressions"}
OPTIONS = {"sprig": dict(LOCAL, selection="argument"), "vine": dict(LOCAL, boundary="snapshot")}
FACT = "argument_sources"
EXT = {v: k for k, v in axis.EXTENSIONS.items()} | {"sql": "sql"}


def _digest(rows):
    return sha256((json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()).hexdigest()


def boards(name):
    _check(name in SCENARIOS, "unknown experiment")
    packet = read(ROOT / "registration.json")[name]
    _check(digest(HERE / (name + "_cases.py")) == packet["generator"], "different question generator")
    module = import_module("." + name + "_cases", __package__)
    cases = module.cases()
    _check(packet["hashes"] == module.registration() and _digest(cases) == packet["hashes"]["cases"],
           "different cases")
    _check([c["id"] for c in cases] == sorted({c["id"] for c in cases}), "duplicate or unsorted IDs")
    _check(len({c["family"] for c in cases}) == len({(c["split"], c["family"]) for c in cases}),
           "family occurs in two splits")
    expected = {"sprig": {"literal-only": 6, "parameter-component": 6, "unknown": 3},
                "vine": {"literal-only": 3, "parameter-component": 3, "mixed": 3, "unknown": 2},
                "frieze": {"changed": 4, "equal": 4}}[name]
    langs = EXT if name == "frieze" else axis.LANGUAGES
    _check(Counter((c["language"], c["split"], c["expected"]) for c in cases) ==
           {(lang, split, cat): n for lang in langs for split in paired_questions.SPLITS
            for cat, n in expected.items()}, "wrong group population")
    labels, inputs = [], []
    for c in cases:
        label = dict(id=c["id"], expected=c["expected"])
        if name == "frieze":
            item = {k: v for k, v in c.items() if k != "expected"}
            for side in SIDES:
                item[side] = {k: c[side][k] for k in ("source", "start", "end")}
                label[side] = c[side]["value"]
            _check(all(type(label[s]) is int for s in SIDES) and
                   (label["before"] == label["after"]) == (c["expected"] == "equal"), "invalid result label")
        else:
            item = {k: v for k, v in c.items() if k not in {"expected", "leaves"}}
            label["leaves"] = sites = c["leaves"]
            _check(c["group"] == ("protection" if c["expected"] == "unknown" else "regular"),
                   "different question type")
            if c["group"] == "regular":
                _check(sites and sites == [list(x) for x in sorted(set(map(tuple, sites)))]
                       and all(0 <= i < j <= len(c["source"].encode()) for i, j in sites),
                       "invalid leaf positions")
            else:
                _check(sites is None, "guard must have no expected leaves")
        inputs.append(item)
        labels.append(label)
    _check(_digest(labels) == packet["hashes"]["labels"] and _digest(inputs) == packet["hashes"]["inputs"],
           "different inputs or labels")
    return cases


def rules(name):
    if name == "vine":
        return dict(axis.RULES)
    if name == "frieze":
        return dict(axis.RULES, **{"expression-sql": "term"})
    _check(name == "sprig", "unexpected locator group")
    # Broad syntactic candidates. Selection eligibility belongs to the solver.
    selectors = dict(axis.RULES)
    for ext, language in axis.EXTENSIONS.items():
        forms = {"group": "parenthesized_expression",
                 "binary": "binary_operator" if language == "python" else "binary_expression",
                 "call": {"java": "method_invocation", "python": "call"}.get(language, "call_expression"),
                 "number": {"java": "decimal_integer_literal", "python": "integer", "go": "int_literal",
                            "rust": "integer_literal", "c": "number_literal", "cpp": "number_literal"}.get(
                                 language, "number")}
        selectors.update({k + "-" + ext: kind for k, kind in forms.items()})
    return selectors


def points(name, cases, binary=None):
    ruleset = rules(name)
    batch = {c["id"] + side: (c["language"], (c[side] if side else c)["source"])
             for c in cases for side in (SIDES if name == "frieze" else ("",))}
    if binary is not None:
        names = {key: "Board%d.%s" % (index, EXT[lang])
                 for index, (key, (lang, _)) in enumerate(batch.items())}
        files = {names[k]: (None, s, []) for k, (_, s) in batch.items()}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            result = finite_positions.collect(files, ruleset)
        return {k: sorted([x, y] for _, x, y in result[f]) for k, f in names.items()}
    parsers, result = {}, {}
    for key, (lang, src) in batch.items():
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        kinds = {v for k, v in ruleset.items() if k.endswith("-" + EXT[lang])}
        stack, selected = [parsers[lang].parse(src.encode()).root_node], []
        while stack:
            n = stack.pop()
            if n.type in kinds:
                selected.append([n.start_byte, n.end_byte])
            stack.extend(n.named_children)
        result[key] = sorted(selected)
    return result


def _located(name, c, anchors):
    if name == "frieze":
        return all([c[s]["start"], c[s]["end"]] in anchors[c["id"] + s] for s in SIDES)
    return [c["start"], c["end"]] in anchors[c["id"]]


def arguments(job):
    path = job["file"]
    args = dict(facts="sql_logic" if job["language"] == "sql" else "state", captures="X", include_values=True)
    for side in SIDES:
        point = job[side]
        raw = point["source"].encode()
        start, end = point["start"], point["end"]
        row = dict(text=raw[start:end].decode(), range=dict(byteOffset=dict(start=start, end=end)))
        args[side] = {path: raw}
        args[side + "_records"] = [dict(row, file=path, ruleId="drawing", metaVariables=dict(single={"X": row}))]
    return args


def _run(args):
    full = review(**args)
    brief = review(**args, pending_only=True)
    _check(brief == dict(full, pendingOnly=True, items=[r for r in full["items"] if r["needsReview"]])
           and list(context_pages(full)) == list(context_pages(brief)), "different brief reports")
    return full


def _reports(job, baseline):
    args = arguments(job)
    plain = _run(args)
    if baseline:
        return [plain]
    extra = _run(dict(args, explain_differences=True))
    stripped = dict(extra, items=[{k: v for k, v in item.items() if k != "difference"} for item in extra["items"]])
    _check(stripped.pop("explainDifferences") is True and stripped == plain, "changed queue or facts")
    return [plain, extra]


def job(name, c):
    if name == "frieze":
        return dict(id=c["id"], language=c["language"], file=c["file"],
                    **{s: {k: c[s][k] for k in ("start", "end", "source")} for s in SIDES})
    return {k: c[k] for k in ("id", "start", "end", "file", "source")}


def capture(name, binary, *, baseline=False):
    cases = boards(name)
    anchors = points(name, cases, binary)
    answers = {}
    for c in cases:
        if not _located(name, c, anchors):
            continue
        j = job(name, c)
        if name == "frieze":
            result = _reports(j, baseline)
        else:
            options = [LOCAL] if baseline else [LOCAL, OPTIONS[name]]
            queries = [Request(j["file"], j["start"], j["end"], FACT, opt) for opt in options]
            result = prior._execute(j, queries)
        answers[c["id"]] = result
    return dict(anchors=anchors, answers=answers)


def legacy(packet):
    return dict(anchors=packet["anchors"], answers={k: v[:1] for k, v in packet["answers"].items()})


def components(c, decision):
    fact = prior._fact(c, decision, FACT)
    if decision["reason"] != "solved":
        _check(decision["diagnostics"] and (not fact or not fact.get("nodes")), "partial structural report")
        return None
    nodes = fact["nodes"]
    _check(fact["complete"] and fact["root"] == 0 and fact["assumptions"] and not fact["reasons"]
           and 0 < len(nodes) <= 96, "inconsistent graph")
    seen, leaves = set(), set()
    calls = {}
    links = 0

    def location(site):
        _check(site["file"] == c["file"], "unexpected source")
        prior._span(c, site)
        loc = site["byteOffset"]
        return loc["start"], loc["end"]

    def visit(i, active):
        nonlocal links
        _check(type(i) is int and 0 <= i < len(nodes) and i not in active, "invalid graph")
        if i in seen:
            return
        seen.add(i)
        row = nodes[i]
        _check(row["id"] == i, "wrong graph id")
        pos = location(row["site"])
        if not i:
            _check(pos == (c["start"], c["end"]), "wrong read")
        for key in ("target", "returned", "argument", "formal"):
            if key in row:
                location(row[key])
        if "frame" in row:
            _check(0 <= row["frame"] < i and nodes[row["frame"]]["kind"] == "call-return", "wrong frame")
        if row["kind"] in ("literal", "parameter"):
            _check(not row.get("edges"), "unexpected terminal edge")
            leaves.add(pos)
        else:
            _check(row["edges"], "missing edges")
            for edge in row["edges"]:
                links += 1
                visit(edge["to"], active | {i})
                if "definition" in edge:
                    location(edge["definition"])
                if row["kind"] == "incoming-parameter":
                    lo, hi = location(edge["call"])
                    start, end = location(nodes[edge["to"]]["site"])
                    _check(lo < start < end < hi and calls.setdefault(edge["invocation"], (lo, hi)) == (lo, hi),
                           "argument belongs to another caller")
    visit(0, set())
    _check(len(seen) == len(nodes) and links <= 128 and len(calls) == fact.get("invocations", 0),
           "invalid component coverage")
    return dict(expected=fact["comparison"], leaves=[list(t) for t in sorted(leaves)])


def _origin(c, decision):
    actual = components(c, decision)
    if actual is None:
        return dict(sent=True, outcome="refused" if c["group"] == "protection" else "unknown")
    exact = _json(actual) == _json({k: c[k] for k in ("expected", "leaves")})
    return dict(sent=actual["expected"] != "literal-only",
                outcome="failed" if c["group"] == "protection" else "exact" if exact else "wrong")


def _paired(c, report):
    items = report["items"]
    if len(items) != 1 or any(s not in items[0] for s in SIDES):
        return dict(sent=True, outcome="unpaired")
    item = items[0]
    fact = "sql_logic" if c["language"] == "sql" else "state"
    values = []
    for s in SIDES:
        offset = {k: c[s][k] for k in ("start", "end")}
        _check(item[s]["byteOffset"] == offset, "mismatched PR selections")
        answer = item[s]["facts"][fact]
        if not answer["complete"] or type(answer.get("value")) is not int:
            return dict(sent=True, outcome="unknown")
        values.append(answer["value"])
    exact = values == [c[s]["value"] for s in SIDES]
    return dict(sent=values[0] != values[1], outcome="exact" if exact else "wrong")


def score(name, packet):
    cases = boards(name)
    anchors, answers = packet["anchors"], packet["answers"]
    _check(_json(anchors) == _json(points(name, cases)), "different syntax positions")
    _check(set(answers) == {c["id"] for c in cases if _located(name, c, anchors)}, "missing answers")
    records = []
    for c in cases:
        key = c["id"]
        row = {k: c[k] for k in ("id", "language", "split", "expected")}
        row.update(group=c.get("group", "regular"), model=name,
                   positive=c["expected"] not in {"literal-only", "equal", "unknown"})
        if key not in answers:
            for arm in SIDES:
                row[arm] = dict(sent=False, outcome="missed")
        else:
            for arm, response in zip(SIDES, answers[key], strict=True):
                row[arm] = _paired(c, response) if name == "frieze" else _origin(c, response)
            if name == "frieze":
                first, last = answers[key]
                row["pending"] = last["summary"]["needsReview"]
                _check(first["summary"] == last["summary"], "different review decisions")
                kinds = [i["difference"]["kind"] for i in last["items"] if "difference" in i]
                row["hint"] = kinds[0] if len(kinds) == 1 else "absent"
        records.append(row)

    def group(rows):
        data = paired_questions.summary(rows)
        if name == "frieze":
            data.update(pending=sum(r.get("pending", 0) for r in rows),
                        hints=Counter(r.get("hint", "missing") for r in rows),
                        changedWithoutResult=sum(r["positive"] and r.get("hint") != "result" for r in rows),
                        equalWithResult=sum(not r["positive"] and r.get("hint") == "result" for r in rows))
        return data

    return dict(positions=sum(map(len, anchors.values())), targets=len(answers), total=group(records),
                splits={s: group([r for r in records if r["split"] == s]) for s in paired_questions.SPLITS},
                languages={lang: group([r for r in records if r["language"] == lang])
                           for lang in sorted({c["language"] for c in cases})}, records=records)


def audit(name, packet):
    from .trellis_oracle import check
    _check(name in OPTIONS, "not an origins exercise")
    rows = []
    for c in boards(name):
        answer = check(c["language"], c["source"], c["start"], c["end"], snapshot=name == "vine")
        key = c["id"]
        measured = components(c, packet["answers"][key][1]) if key in packet["answers"] else None
        rows.append(dict(id=key, label={k: c[k] for k in ("expected", "leaves")} if c["leaves"] else None,
                         audit=answer, after=measured, located=key in packet["answers"]))
    return rows


def workload(name, packet):
    jobs, expected, groups = [], {"before": {}, "after": {}}, {}
    for c in boards(name):
        identifier = c["id"]
        if identifier not in packet["answers"]:
            continue
        jobs.append(job(name, c))
        for arm, value in zip(SIDES, packet["answers"][identifier], strict=True):
            expected[arm][identifier] = value
        for group in (c["language"], c["split"], c.get("group", "regular")):
            groups.setdefault(group, []).append(identifier)
    return jobs, expected, groups
