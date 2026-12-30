"""Neutral drawing questions for selected operands, paired edits and component witnesses."""
from __future__ import annotations

from collections import Counter
from importlib import import_module
import os
from unittest.mock import patch

from tree_sitter import Parser

from jstring import Inspector, Request
from jstring.architecture import Architecture
from jstring.languages import grammar
from . import chapter_probe, finite_positions, paired_questions, ports_probe, route_audit
from . import palette_probe, trellis_oracle, trellis_probe as prior
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "easel_cases"
SCENARIOS = ("border", "surround", "canvas")
SIDES = ("before", "after")
MODELS = {"platform": (1103, "listed-platform-differences-on-some-input"),
          "runtime": (1101, "generated-entry-requires-listed-runtime-on-all-inputs")}
STRICT = dict(prior.OPTIONS["vine"], selection="argument")
NAMED = dict(STRICT, resolution="direct-names")
CHECKS = dict(before="component-paths", after="component-routes")


def _population(name, cases):
    levels = {"border": dict.fromkeys(("literal-only", "parameter-component", "mixed", "unknown"), 3),
              "surround": dict.fromkeys(("changed", "equal", "unpaired"), 4),
              "canvas": dict(all=4, some=4, none=4, unknown=2)}[name]
    langs = {"border": prior.axis.LANGUAGES, "surround": prior.EXT, "canvas": chapter_probe.LANGUAGES}[name]
    models = MODELS if name == "canvas" else [name]
    expected = {(lang, model, split, label): n for lang in langs for model in models
                for split in paired_questions.SPLITS for label, n in levels.items()}
    _check(Counter((c["language"], c.get("model", name), c["split"], c["expected"])
                   for c in cases) == expected, "wrong population")
    _check([c["id"] for c in cases] == sorted({c["id"] for c in cases}), "duplicate or unordered ids")
    _check(len({c["family"] for c in cases}) == len({(c["family"], c["split"]) for c in cases}),
           "a structural family spans both partitions")


def _parts(name, c):
    regular = c["expected"] not in {"unknown", "unpaired"}
    _check(c["group"] == ("regular" if regular else "protection"), "different group")
    label = dict(id=c["id"], expected=c["expected"])
    data = dict(c)
    data.pop("expected")
    if name == "surround":
        for side in SIDES:
            data[side] = dict(c[side])
            label[side] = data[side].pop("value")
            _check(type(label[side]) is int, "expected integer label")
        _check(not regular or (label["before"] == label["after"]) == (c["expected"] == "equal"),
               "inconsistent result label")
    elif name == "border":
        label["leaves"] = spans = data.pop("leaves")
        if regular:
            _check(spans and spans == [list(v) for v in sorted(set(map(tuple, spans)))]
                   and all(0 <= lo < hi <= len(c["source"].encode()) for lo, hi in spans),
                   "incorrect leaf order or size")
        else:
            _check(spans is None, "protection has an answer")
    else:
        label["rows"] = rows = data.pop("rows")
        targets = c["components"]
        _check(c["entry"] not in targets and 2 <= len(targets) <= 4 and 2 <= c["inputs"] <= 4
               and len(set(map(tuple, targets))) == len(targets), "invalid components")
        if regular:
            size = 1 << c["inputs"]
            _check(len(rows) == len(targets) and all(r == sorted(set(r))
                   and all(type(i) is int and 0 <= i < size for i in r) for r in rows), "invalid bit rows")
            total = len(set().union(*rows))
            _check(c["expected"] == ("all" if total == size else "some" if total else "none"),
                   "inconsistent entry classification")
        else:
            _check(rows is None, "protected membership must be absent")
    return data, label


def boards(name):
    _check(name in SCENARIOS, "invalid group")
    registered = read(ROOT / "registration.json")[name]
    _check(digest(HERE / (name + "_cases.py")) == registered["generator"], "different generator")
    module = import_module("." + name + "_cases", __package__)
    raw, labels = [], []
    cases = module.cases()
    _population(name, cases)
    for case in cases:
        inputs, label = _parts(name, case)
        raw.append(inputs)
        labels.append(label)
    hashes = dict(inputs=prior._digest(raw), labels=prior._digest(labels), cases=prior._digest(cases))
    _check(hashes == registered["hashes"] == module.registration(), "different inputs or answers")
    if name == "canvas":
        cases = [dict(c, caller=[c["file"], *c["entry"]], sources={c["file"]: c["source"]},
                      targets=[[c["file"], *span] for span in c["components"]]) for c in cases]
    return cases


def rules(name):
    if name == "border":
        return prior.rules("sprig")
    if name == "canvas":
        return dict(chapter_probe.RULES)
    _check(name == "surround", "unexpected group")
    return {"expression-sql": "term", **{k: v for k, v in prior.rules("sprig").items()
                                          if k.startswith("binary-")}}


def points(name, cases, binary=None):
    if name == "border":
        return prior.points("sprig", cases, binary)
    if name == "canvas":
        return chapter_probe._points(cases, binary)
    forms = rules(name)
    batch = {c["id"] + s: (c["language"], c[s]["source"]) for c in cases for s in SIDES}
    if binary is not None:
        names = {key: "Block%d.%s" % (i, prior.EXT[lang]) for i, (key, (lang, _)) in enumerate(batch.items())}
        files = {names[key]: (None, src, []) for key, (_, src) in batch.items()}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            found = finite_positions.collect(files, forms)
        return {k: sorted([lo, hi] for _, lo, hi in found[v]) for k, v in names.items()}
    parsed, result = {}, {}
    for key, (lang, text) in batch.items():
        if lang not in parsed:
            parsed[lang] = Parser(grammar(lang))
        kind, = [v for k, v in forms.items() if k.endswith("-" + prior.EXT[lang])]
        results = []
        stack = [parsed[lang].parse(text.encode()).root_node]
        while stack:
            node = stack.pop()
            if node.type == kind:
                results.append(list(node.byte_range))
            stack.extend(node.named_children)
        result[key] = sorted(results)
    return result


def located(name, case, hits):
    if name == "canvas":
        return ports_probe._located(case, hits)
    return prior._located("frieze" if name == "surround" else "sprig", case, hits)


def job(name, c):
    if name == "canvas":
        return ports_probe._job(c)
    return prior.job("frieze" if name == "surround" else "sprig", c)


def question(item, arm):
    return dict(version=1, caller=item["caller"], targets=item["targets"], kind=CHECKS[arm])


def reports(item, baseline):
    args = dict(prior.arguments(item), explain_differences=True)
    first = prior._run(args)
    if baseline:
        return [first]
    last = prior._run(dict(args, pair_by_context=True))
    paired = last["contextPairing"]["paired"]
    _check(first["summary"]["needsReview"] == last["summary"]["needsReview"] + paired
           and all(i["needsReview"] for i in last["items"] if "edited-selection" in i["reasons"]),
           "an edited record escaped review")
    if not paired:
        _check(first == {k: v for k, v in last.items() if k != "contextPairing"}, "unrelated comparison changed")
    return [first, last]


def capture(name, binary, *, baseline=False):
    cases = boards(name)
    anchors = points(name, cases, binary)
    answers = {}
    for c in cases:
        if not located(name, c, anchors):
            continue
        item = job(name, c)
        if name == "border":
            opts = (STRICT,) if baseline else (STRICT, NAMED)
            asks = [Request(item["file"], item["start"], item["end"], prior.FACT, opt) for opt in opts]
            values = palette_probe._execute(item, asks)
        elif name == "surround":
            values = reports(item, baseline)
        else:
            view = Architecture(Inspector(item["sources"]))
            options = [question(item, arm) for arm in (("before",) if baseline else SIDES)]
            values = [chapter_probe._ask(view, q) for q in options]
            extra = [chapter_probe._ask(view, q) for q in reversed(options)]
            fresh = [chapter_probe._ask(Architecture(Inspector(item["sources"])), q) for q in options]
            _check(_json(values) == _json(extra[::-1]) == _json(fresh), "different call order")
        answers[c["id"]] = values
    return dict(anchors=anchors, answers=answers)


def _sites(case, reply, anchors):
    bank = reply["routeSites"]
    reached = set()
    total = 0
    output = {}
    for member in reply["members"]:
        target = tuple(ports_probe._ref(member["target"]))
        witness = member["witness"]
        if witness is None:
            _check(not member["rows"], "omitted reachable route")
            output[target] = None
            continue
        indexes, values = witness["sites"], witness["inputRows"]
        _check(0 < len(indexes) <= 17 and len(values) == 1 + len(indexes)
               and all(type(i) is int and 0 <= i < 256 for i in values)
               and values[0] == min(member["rows"]), "incorrect row witness")
        owner = case["caller"]
        positions = []
        for k in indexes:
            _check(type(k) is int and 0 <= k < len(bank), "nonexistent route step")
            reached.add(k)
            edge = bank[k]
            pos = ports_probe._ref(edge)
            _check(owner == ports_probe._ref(edge["caller"]) and owner[0] == pos[0]
                   and owner[1] <= pos[1] < pos[2] <= owner[2], "disconnected edge")
            owner = ports_probe._ref(edge["target"])
            _check(owner in anchors, "unselected declaration")
            positions.append(pos[1:])
        total += len(indexes)
        _check(tuple(owner) == target, "different terminal")
        output[target] = dict(sites=positions, inputRows=values)
    _check(total == reply["routeSteps"] <= 256 and reached == set(range(len(bank))), "unaccounted evidence")
    return [output[tuple(t)] for t in case["targets"]]


def _components(c, reply, arm, anchors):
    _check(reply["status"] in {"conforms", "deviation", "unknown"} and
           (reply["complete"] or reply["reasons"]), "unexplained result")
    if not reply["complete"]:
        _check(reply["status"] == "unknown" and not reply["sites"] and "members" not in reply,
               "partial route escaped")
        return None
    _check(reply["check"] == CHECKS[arm], "different query type")
    rows = ports_probe._members(c, [dict(reply, check="component-paths")], "after", anchors)
    result = dict(rows=rows)
    if arm == "after":
        result["witnesses"] = _sites(c, reply, anchors)
    return result


def audit(name, packet):
    _check(name in {"canvas", "border"}, "unexpected audit")
    result = []
    for c in boards(name):
        key = c["id"]
        measured = None
        if name == "border":
            label = dict(expected=c["expected"], leaves=c["leaves"]) if c["leaves"] else None
            check = trellis_oracle.check(c["language"], c["source"], c["start"], c["end"], snapshot=True)
            if key in packet["answers"]:
                measured = prior.components(c, packet["answers"][key][1])
        else:
            label = dict(rows=c["rows"]) if c["rows"] is not None else None
            independent = {k: c[k] for k in ("source", "inputs", "entry", "components", "language")}
            check = route_audit.declarations(independent)
            if key in packet["answers"]:
                measured = _components(c, packet["answers"][key][1], "after", packet["anchors"][key])
        result.append(dict(id=key, audit=check, label=label, after=measured))
    return result


def _canvas(c, reply, arm, anchors):
    found = _components(c, reply, arm, anchors)
    if c["group"] == "protection":
        return dict(sent=True, outcome="refused" if found is None else "failed")
    if found is None:
        return dict(sent=True, outcome="unknown")
    sent = reply["comparison"] == "all" if c["model"] == "runtime" else bool(reply["rows"])
    return dict(sent=sent, outcome="exact" if _json(found["rows"]) == _json(c["rows"]) else "wrong")


def _edit(c, reply):
    if c["group"] == "regular":
        return prior._paired(c, reply)
    sides = Counter(tuple(s for s in SIDES if s in i) for i in reply["items"] if i["needsReview"])
    separate = sides == {("before",): 1, ("after",): 1} and len(reply["items"]) == 2
    return dict(sent=True, outcome="refused" if separate else "failed")


def _positive(c):
    if c.get("model") == "runtime":
        return c["expected"] == "all"
    return c["expected"] in {"all", "some", "changed", "parameter-component", "mixed"}


def score(name, packet):
    cases = boards(name)
    anchors, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(anchors) == _json(points(name, cases)),
           "different syntax positions")
    _check(set(answers) == {c["id"] for c in cases if located(name, c, anchors)}, "missing comparisons")
    checks = {} if name == "surround" else {r["id"]: r for r in audit(name, packet)}
    records = []
    for c in cases:
        key = c["id"]
        rec = {k: c[k] for k in ("id", "language", "split", "expected", "group")}
        rec.update(model=c.get("model", name), positive=_positive(c))
        if key not in answers:
            for arm in SIDES:
                rec[arm] = dict(sent=False, outcome="missed")
        else:
            for arm, reply in zip(SIDES, answers[key], strict=True):
                if name == "canvas":
                    rec[arm] = _canvas(c, reply, arm, anchors[key])
                elif name == "border":
                    rec[arm] = prior._origin(c, reply)
                else:
                    rec[arm] = _edit(c, reply)
            if name == "surround":
                left, right = answers[key]
                rec["queue"] = [row["summary"]["needsReview"] for row in (left, right)]
                rec["pairs"] = right["contextPairing"]["paired"]
                rec["limited"] = right["contextPairing"]["limited"]
                rec["hint"] = next((i["difference"]["kind"] for i in right["items"]
                                    if "difference" in i), "absent")
            elif name == "canvas":
                after = answers[key][1]
                rec["steps"] = after.get("routeSteps", 0)
                rec["paths"] = sum(m["witness"] is not None for m in after.get("members", []))
        if key in checks:
            item = checks[key]
            label, independent = item["label"], item["audit"]
            rec["checked"] = independent is not None
            rec["labelAgreement"] = (independent is label is None or
                                     label is not None and independent is not None and
                                     all(_json(independent[k]) == _json(v) for k, v in label.items()))
            rec["answerAgreement"] = _json(independent) == _json(item["after"])
        records.append(rec)
    return summary(name, records, sum(map(len, anchors.values())), len(answers))


def summary(name, records, positions, targets):
    def group(rows):
        data = paired_questions.summary(rows)
        if name == "surround":
            data.update(queue={s: sum(r.get("queue", [0, 0])[i] for r in rows) for i, s in enumerate(SIDES)},
                        newlyPaired=sum(r.get("pairs", 0) for r in rows),
                        limited=sum(r.get("limited", False) for r in rows),
                        hints=Counter(r.get("hint", "missing") for r in rows if r["group"] == "regular"))
        else:
            data.update(independent=sum(r["checked"] for r in rows),
                        noLabelAgreement=sum(not r["labelAgreement"] for r in rows),
                        noAnswerAgreement=sum(not r["answerAgreement"] for r in rows))
            if name == "canvas":
                data.update(witnesses=sum(r.get("paths", 0) for r in rows), steps=sum(r.get("steps", 0) for r in rows))
        return data

    def groups(key):
        return {v: group([r for r in records if r[key] == v]) for v in sorted({r[key] for r in records})}

    return dict(positions=positions, targets=targets, total=group(records), splits=groups("split"),
                languages=groups("language"), models=groups("model"), records=records)


def project(report):
    """Only consider independently confirmed held-out component cases."""
    entries = []
    for model, (number, contract) in MODELS.items():
        counts = (4, 8) if model == "runtime" else (8, 4)
        for lang in sorted(chapter_probe.LANGUAGES):
            rows = [r for r in report["records"] if r["model"] == model and r["language"] == lang]
            scores = paired_questions.summary(rows)
            held = paired_questions.summary([r for r in rows if r["split"] == "heldout"])["after"]
            if (scores["after"]["exact"] == 24 and scores["after"]["refused"] == 4
                    and not scores["regressions"] and (held["TP"], held["TN"]) == counts
                    and all(r["labelAgreement"] and r["answerAgreement"] for r in rows)):
                entries.append(dict(cwe=number, language=lang, contract=contract, positive=held["TP"],
                                    negative=held["TN"], positiveMissed=held["FN"],
                                    negativeRetained=held["FP"], unknown=held["unknown"]))
    return sorted(entries, key=lambda r: (r["cwe"], r["language"]))


def revisit():
    """Recompute both arms for all earlier paired integer questions, retaining the old scores."""
    from . import trellis_study
    checks, _ = trellis_study.metadata()
    old = trellis_study.load(trellis_study.ROOT, "frieze", checks)
    records = []
    for c in prior.boards("frieze"):
        key = c["id"]
        pair = reports(prior.job("frieze", c), False)
        _check(_json(pair[0]) == _json(old["answers"][key][1]), "changed original PR")
        records.append(dict(id=key, language=c["language"], group="regular", model="earlier",
                            split=c["split"], positive=c["expected"] == "changed", expected=c["expected"],
                            before=prior._paired(c, pair[0]), after=prior._paired(c, pair[1]),
                            queue=[item["summary"]["needsReview"] for item in pair],
                            pairs=pair[1]["contextPairing"]["paired"], limited=pair[1]["contextPairing"]["limited"],
                            hint=next((i["difference"]["kind"] for i in pair[1]["items"] if "difference" in i),
                                      "absent")))
    return summary("surround", records, sum(map(len, old["anchors"].values())), len(old["answers"]))


def workload(name, packet):
    jobs, expected, groups = [], {"before": {}, "after": {}}, {}
    for c in boards(name):
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append(job(name, c))
        for arm, value in zip(SIDES, packet["answers"][key], strict=True):
            expected[arm][key] = value
        for group in (c["language"], c["split"], c["group"], c.get("model", name)):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
