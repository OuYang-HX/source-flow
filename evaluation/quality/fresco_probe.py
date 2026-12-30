"""One fixed comparison of three query contracts on inert drawing programs."""
from __future__ import annotations

from collections import Counter
from importlib import import_module
from itertools import product
import os
from pathlib import Path
import re
from unittest.mock import patch

from jstring import Request
from . import (atlas, boolean_locator, easel_followup, easel_probe as last, finite_positions,
               paired_questions as grade, palette_probe, toggle_audit, trellis_probe as earlier)
from .replay import _check, _json
from .scaling import HERE, digest, read

SCENARIOS = ("stencil", "paint_columns", "toggle")
REGISTER = HERE / "results" / "fresco_cases" / "registration.json"
SIDES = grade.ARMS
FACT = "boolean_outcomes"
SCALAR = dict(last.NAMED, effects="scalar-writes")
SQL = dict(dialect="sqlite", builtins="standard")
COLUMN = dict(SQL, projection="selected")
FIXED = {570: "always-false", 571: "always-true"}
EXT = {lang: ext for ext, lang in boolean_locator.LANG.items()}


def registration(name):
    _check(name in SCENARIOS, "unknown study")
    slug = name if name == "paint_columns" else name + "_cases"
    module = import_module("." + slug, __package__)
    rows = module.cases()
    return rows, dict(generator=digest(HERE / (slug + ".py")), hashes=module.registration(),
                      cases=atlas._hash(rows), size=len(rows))


def boards(name):
    rows, identity = registration(name)
    _check(_json(identity) == _json(read(REGISTER)[name]), "different classroom edition")
    levels, languages, families = {
        "stencil": ({"literal-only": 6, "parameter-component": 6, "unknown": 6}, ["cpp"], 3),
        "paint_columns": ({"equal": 12, "changed": 12, "unknown": 8}, ["sql"], 4),
        "toggle": ({"always-false": 6, "always-true": 6, "mixed": 6, "unknown": 3}, EXT, 3),
    }[name]
    expected = {(lang, split, label): n for lang in languages for split in grade.SPLITS
                for label, n in levels.items()}
    _check(Counter((r["language"], r["split"], r["expected"]) for r in rows) == expected,
           "unexpected population")
    _check([r["id"] for r in rows] == sorted({r["id"] for r in rows}), "different identities")
    for lang in languages:
        sets = [{r["family"] for r in rows if r["language"] == lang and r["split"] == split}
                for split in grade.SPLITS]
        _check(len(sets[0]) == len(sets[1]) == families and not sets[0] & sets[1], "family overlap")
    checked = []
    for r in rows:
        known = r["expected"] != "unknown"
        _check(r["group"] == ("regular" if known else "protection"), "different guard")
        _check(Path(r["file"]).suffix == "." + EXT[r["language"]], "unexpected grammar")
        for part in ([r[k] for k in SIDES] if name == "paint_columns" else [r]):
            _check(0 <= part["start"] < part["end"] <= len(part["source"].encode()), "unexpected selection")
        if name == "toggle":
            _check(len(set(r["inputs"])) == len(r["inputs"]) and
                   all(isinstance(x, str) for x in r["inputs"]), "different parameters")
            if known:
                _check(1 <= len(r["inputs"]) <= 4 and len(r["rows"]) == 2 ** len(r["inputs"])
                       and all(type(v) is bool for v in r["rows"])
                       and truth(r)["verdict"] == r["expected"], "inconsistent truth label")
            else:
                _check(r["rows"] is None, "unexpected table on protection case")
        if name == "stencil" and known:
            _check(r["leaves"] and r["leaves"] == [list(x) for x in sorted(set(map(tuple, r["leaves"])))],
                   "unordered leaves")
        if name == "paint_columns" and known:
            a, b = (r[s]["value"] for s in SIDES)
            _check((a != b) == (r["expected"] == "changed")
                   and all(v is None or type(v) is int for v in (a, b)), "different SQL label")
        checked.append(dict(r, model=name))
    return checked


def _cpp_rules():
    return {k: v for k, v in earlier.rules("sprig").items() if k.endswith("-cpp")}


def selectors(name):
    if name == "toggle":
        return {lang + ".yml": (boolean_locator.RULES / (lang + ".yml")).read_bytes() for lang in EXT}
    if name == "stencil":
        return {"stencil.yml": finite_positions.render(_cpp_rules())}
    _check(name == "paint_columns", "unregistered study")
    return {"columns.yml": finite_positions.render({"binary-sql": "binary_expression"})}


def _boolean_ranges(cases, binary):
    if binary is not None:
        keys = {c["id"]: "Switch%d.%s" % (i, EXT[c["language"]]) for i, c in enumerate(cases)}
        hits = boolean_locator.scan({keys[c["id"]]: c["source"] for c in cases}, str(binary))
        return {key: hits[path] for key, path in keys.items()}
    # Offline replay checks both container and selection ranges without using labels.
    rules, parsers = {}, {}
    for lang in EXT:
        rule = (boolean_locator.RULES / (lang + ".yml")).read_text(encoding="utf-8")
        rules[lang] = set(re.findall(r"- kind: (\w+)", rule))
        parsers[lang] = boolean_locator._parser(lang)
    result = {}
    for c in cases:
        lang = c["language"]
        root = parsers[lang].parse(c["source"].encode()).root_node
        anchors = {n.byte_range: "drawing-boolean-" + lang for n in boolean_locator._walk(root)
                   if n.type in rules[lang]}
        found = [] if root.has_error else boolean_locator._review(lang, root, anchors)
        result[c["id"]] = sorted(found, key=lambda p: (p["start"], p["end"]))
    return result


def points(name, cases, binary=None):
    if name == "toggle":
        return _boolean_ranges(cases, binary)
    if name == "stencil":
        if binary is None:
            return earlier.points("sprig", cases)
        files = {c["id"]: f"Plot{i}.cpp" for i, c in enumerate(cases)}
        batch = {files[c["id"]]: (None, c["source"], []) for c in cases}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            matches = finite_positions.collect(batch, _cpp_rules())
        return {k: sorted([a, b] for _, a, b in matches[f]) for k, f in files.items()}
    return easel_followup.sql_points(cases, binary)


def located(name, c, places):
    if name == "toggle":
        return any((p["start"], p["end"]) == (c["start"], c["end"]) for p in places[c["id"]])
    return earlier._located("frieze" if name == "paint_columns" else "sprig", c, places)


def toggle_options(c):
    # Names are given only to the manual control, never to the inferred request.
    manual = {"inputs": [dict(name=key, nullable=False) for key in c["inputs"]]}
    inferred = (dict(inputs="columns", nulls="absent") if c["language"] == "sql"
                else dict(inputs="parameters"))
    return manual, inferred


def column_reports(job, baseline=False):
    args = dict(earlier.arguments(job), pair_by_context=True, explain_differences=True)
    models = (SQL,) if baseline else (SQL, COLUMN)
    return [earlier._run(dict(args, contract=opt)) for opt in models]


def job(name, c):
    result = earlier.job("frieze" if name == "paint_columns" else "sprig", c)
    if name == "toggle":
        result["options"] = dict(zip(SIDES, toggle_options(c), strict=True))
    return result


def capture(name, binary, *, baseline=False):
    cases = boards(name)
    hints = points(name, cases, binary)
    answers = {}
    for c in cases:
        if not located(name, c, hints):
            continue
        item = job(name, c)
        if name == "paint_columns":
            pair = column_reports(item, baseline)
        else:
            if name == "toggle":
                fact, models = FACT, toggle_options(c)
            else:
                fact, models = earlier.FACT, (last.NAMED, SCALAR)
            options = models[:1] if baseline else models
            requests = [Request(item["file"], item["start"], item["end"], fact, model) for model in options]
            pair = palette_probe._execute(item, requests)
        answers[c["id"]] = pair
    return dict(anchors=hints, answers=answers)


def truth(c):
    """Independent calculations on the expected table, including the first witnesses."""
    n = len(c["inputs"])
    rows = c["rows"]
    axes = list(product((False, True), repeat=n))
    _check(len(axes) == len(rows), "wrong table")
    essential = [i for i in range(n) if any(v != rows[j ^ (1 << (n-1-i))] for j, v in enumerate(rows))]
    label = "mixed" if len(set(rows)) > 1 else "always-true" if rows[0] else "always-false"
    counts = {k: rows.count(v) for k, v in (("true", True), ("false", False), ("null", None))}
    witnesses = {k: list(axes[rows.index(v)]) if v in rows else None
                 for k, v in (("true", True), ("false", False), ("null", None))}
    return dict(verdict=label, counts=counts, essential=essential, witnesses=witnesses)


def audit():
    output = []
    for c in boards("toggle"):
        other = toggle_audit.check(c["language"], c["source"], c["start"], c["end"])
        expected = None if c["rows"] is None else {key: c[key] for key in ("inputs", "rows")}
        output.append(dict(id=c["id"], label=expected, independent=other, group=c["group"]))
    return output


def _toggle(c, decision, arm):
    reason = decision["reason"]
    if reason != "solved":
        _check(decision["diagnostics"] and reason in {
            "unsupported", "indeterminate", "exhausted", "invalid_input", "invalid_source"}, "unexpected failure")
        guard = c["group"] == "protection"
        return dict(sent=True, outcome=("failed" if reason.startswith("invalid") else "refused") if guard
                    else "unknown", reason=reason)
    obs = palette_probe._fact(c, decision, FACT)
    _check(obs["complete"] and not obs["reasons"] and obs["assumptions"], "incomplete Boolean answer")
    sent = obs["verdict"] in FIXED.values()
    if c["group"] == "protection":
        return dict(sent=sent, outcome="failed", verdict=obs["verdict"])
    manual, model = toggle_options(c)
    expected = truth(c)
    match = _json(expected) == _json({k: obs.get(k) for k in expected})
    if arm == "after":
        match &= (obs.get("inputOrder") == model["inputs"] and obs.get("inputCount") == len(manual["inputs"])
                  and obs.get("nulls") == model.get("nulls"))
    raw = c["source"].encode()
    for item in obs["evidence"]:
        _check(item["file"] == c["file"], "foreign input")
        palette_probe._span(c, item)
        where = item["byteOffset"]
        token = raw[where["start"]:where["end"]].decode()
        if c["language"] == "sql":
            token = token.lower()
        match &= (0 <= item["index"] < len(c["inputs"]) and token == c["inputs"][item["index"]])
    match &= bool(obs["evidence"])
    return dict(sent=sent, outcome="exact" if match else "wrong", verdict=obs["verdict"])


def _column(c, report, arm):
    """Hold a whole pair on an unresolved operand, counting NULL as a row value."""
    items = report["items"]
    _check(all(i["needsReview"] for i in items) and len(items) == report["summary"]["needsReview"],
           "a conditional answer was suppressed")
    guard = c["group"] == "protection"
    if len(items) != 1 or not all(k in items[0] for k in SIDES):
        return dict(sent=True, outcome="failed" if guard else "unpaired")
    item = items[0]
    exact, values, missing = True, [], False
    for side in SIDES:
        target = c[side]
        _check(item[side]["byteOffset"] == {k: target[k] for k in ("start", "end")}, "wrong SQL selection")
        fact = item[side]["facts"]["sql_logic"]
        if not fact["complete"]:
            missing = True
            continue
        value = fact["value"]
        _check(value is None or type(value) is int, "unexpected SQL result")
        exact &= (value == target["value"] and fact["rowCount"] == 1
                  and fact["kind"] == ("null" if value is None else "integer")
                  and fact.get("ordinal", 1 if arm == "before" else None) == target["ordinal"])
        values.append(value)
    if guard:
        return dict(sent=True, outcome="refused" if missing else "failed")
    if missing:
        return dict(sent=True, outcome="unknown")
    return dict(sent=values[0] != values[1], outcome="exact" if exact else "wrong")


def _origin(c, reply, arm):
    if reply["reason"] in ("invalid_input", "invalid_source"):
        return dict(outcome="failed" if c["group"] == "protection" else "unknown", sent=True,
                    reason=reply["reason"])
    answer = earlier._origin(c, reply)
    if reply["reason"] != "solved":
        answer["reason"] = reply["reason"]
    elif arm == "after":
        fact = reply["answer"]["facts"][earlier.FACT]
        _check(fact["effects"] == "scalar-writes", "missing write assumption")
        for site in fact["independentCalls"]:
            _check(site["file"] == c["file"], "wrong independent call file")
            palette_probe._span(c, site)
    return answer


def _predicate(records, verdict):
    for r in records:
        output = dict(r, positive=r["expected"] == verdict)
        for side in SIDES:
            item = r[side]
            output[side] = dict(item, sent=(item.get("verdict") == verdict if "verdict" in item else item["sent"]))
        yield output


def detail(rows):
    """Each binary question has its own denominator. The two rows overlap."""
    result = {}
    for number, verdict in FIXED.items():
        questions = list(_predicate(rows, verdict))
        for lang in sorted(EXT):
            group = [q for q in questions if q["language"] == lang]
            held = [q for q in group if q["split"] == "heldout"]
            result[str(number) + "/" + lang] = dict(
                total=grade.summary(group), heldout=grade.summary(held),
                audited=sum(q["audit"] == "confirmed" for q in held),
                auditDisagreement=sum(q["audit"] == "different" for q in held),
                unconfirmed=sum(q["audit"] == "abstained" for q in held))
    return result


def score(name, packet):
    cases = boards(name)
    hints, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(hints) == _json(points(name, cases)),
           "different syntax selection")
    _check(answers.keys() == {c["id"] for c in cases if located(name, c, hints)}, "missing or extra decisions")
    peer = {row["id"]: row for row in audit()} if name == "toggle" else {}
    records = []
    observe = {"paint_columns": _column, "stencil": _origin, "toggle": _toggle}[name]
    for c in cases:
        key = c["id"]
        positive = c["expected"] in {"always-true", "always-false", "changed", "parameter-component"}
        rec = dict(id=key, language=c["language"], split=c["split"], group=c["group"], positive=positive,
                   expected=c["expected"])
        if key not in answers:
            for arm in SIDES:
                rec[arm] = dict(outcome="missed", sent=False)
        else:
            for arm, reply in zip(SIDES, answers[key], strict=True):
                rec[arm] = observe(c, reply, arm)
            if name == "paint_columns":
                rec["queue"] = [r["summary"]["needsReview"] for r in answers[key]]
        if peer:
            p = peer[key]
            if p["independent"] is None:
                rec["audit"] = "guard" if p["label"] is None else "abstained"
            else:
                rec["audit"] = "confirmed" if _json(p["label"]) == _json(p["independent"]) else "different"
        records.append(rec)
    return summarize(name, records, sum(map(len, hints.values())), len(answers))


def summarize(name, records, positions, targets):
    def group(rows):
        total = grade.summary(rows)
        if name == "toggle":
            total["audit"] = Counter(r["audit"] for r in rows)
            total["byPredicate"] = {str(n): grade.summary(list(_predicate(rows, v))) for n, v in FIXED.items()}
        elif name == "paint_columns":
            total["queue"] = {side: sum(r.get("queue", [0, 0])[i] for r in rows)
                              for i, side in enumerate(SIDES)}
        if name != "paint_columns":
            total["issues"] = {side: Counter(r[side]["reason"] for r in rows if "reason" in r[side])
                               for side in SIDES}
        return total

    def partition(key):
        return {v: group([r for r in records if r[key] == v]) for v in sorted({r[key] for r in records})}
    return dict(positions=positions, targets=targets, total=group(records), splits=partition("split"),
                languages=partition("language"), records=records)


def revisit(binary, replies=None):
    """Keep all prior SQL pairs (including guards) and all prior native reads."""
    from . import branch_probe, easel_study
    folder = easel_study.ROOT / "followup"
    saved = branch_probe.load(folder / "sql.json.gz", read(folder / "checks.json")["sql"])
    sql = [c for c in last.boards("surround") if c["language"] == "sql"]
    raw = easel_followup.sql_points(sql, binary)
    _check(raw == saved["anchors"] and len(saved["answers"]) == len(sql) == 24, "changed comparison population")
    prior_rows, native_rows, answers = [], [], {}
    for c in sql:
        key = c["id"]
        item = last.job("surround", c)
        if replies is None:
            current = last.reports(item, False)
            _check(_json(current) == _json(saved["answers"][key]), "changed archived SQL")
            query = dict(earlier.arguments(item), pair_by_context=True, explain_differences=True, contract=COLUMN)
            answer = earlier._run(query)
        else:
            answer = replies[key]
        answers[key] = answer
        pair = saved["answers"][key][1], answer
        prior_rows.append(dict(id=key, group=c["group"], split=c["split"], language="sql",
                               expected=c["expected"], positive=last._positive(c),
                               before=last._edit(c, pair[0]), after=last._edit(c, pair[1]),
                               queue=[r["summary"]["needsReview"] for r in pair]))
    checks = easel_study.metadata()[0]
    old = easel_study.load(easel_study.ROOT, "border", checks)
    for c in last.boards("border"):
        if c["language"] != "cpp":
            continue
        item = job("stencil", c)
        requests = [Request(item["file"], item["start"], item["end"], earlier.FACT, opt)
                    for opt in (last.NAMED, SCALAR)]
        before = old["answers"][c["id"]][1]
        if replies is None:
            observed, after = palette_probe._execute(item, requests)
            _check(_json(observed) == _json(before), "changed archived C++")
        else:
            after = replies[c["id"]]
        answers[c["id"]] = after
        native_rows.append(dict(id=c["id"], group=c["group"], split=c["split"], language="cpp",
                                expected=c["expected"], positive=last._positive(c),
                                before=_origin(c, before, "before"), after=_origin(c, after, "after")))
    _check(len(native_rows) == 24, "missing earlier C++ reads")
    names = {r["id"] for r in native_rows}
    native_locations = sum(len(v) for k, v in old["anchors"].items() if k in names)
    _check(replies is None or answers.keys() == replies.keys(), "extra prior results")
    return answers, dict(columns_again=summarize("paint_columns", prior_rows, sum(map(len, raw.values())), len(prior_rows)),
                stencil_again=summarize("stencil", native_rows, native_locations, len(native_rows)))


def workload(name, packet):
    return grade.workload(boards(name), packet["answers"], lambda c: job(name, c))
