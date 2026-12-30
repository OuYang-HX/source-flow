"""Recount local structural data leaves without executing any target."""
from collections import Counter

from jstring import Request
from . import axis_probe as selector, fact_cost as cost, finite_positions, palette_probe as previous
from .advanced_evidence import EXTENSIONS
from .replay import _check, _json
from .scaling import HERE, digest, read

FACT = "argument_sources"
OPTIONS = {"boundary": "function"}
TIMER = cost.Comparison(FACT, None, OPTIONS)
ROOT = HERE / "results" / "ochre"
REGISTERED = "2771810313bcddd66950ba29ddb7c3625cb3bef50d3ffed07a4cb8582aa7f423"
TEXT = frozenset({"java", "python", "javascript", "typescript", "tsx", "arkts"})
LANGUAGES = frozenset(EXTENSIONS.values())
RULES = selector.RULES
_LOCK = {"ochre_cases": ("829e94689b6174b68f74e44d98de737fa0dfdca29b9b6f54f3ece7752ad7c298",
                        "0aec6ac05bd88f1c834c5f305c1a03e5a8f97ee20fa07740c4b9538b33a0e5ab"),
         "ochre_text": ("894ebde379c691d2c1131a8cc5fd5e19f64541a8d68945f83779eec98ae846a1",
                        REGISTERED)}
_FORM = ("literal-only", "parameter-component")
_ABSTAIN = {"indeterminate", "unsupported", "exhausted"}


def boards():
    from . import ochre_cases, ochre_text
    result = []
    for name, module, langs, cohort in (("ochre_cases", ochre_cases, LANGUAGES, "number"),
                                        ("ochre_text", ochre_text, TEXT, "text")):
        record = HERE / "results" / name / "registration.json"
        _check((digest(HERE / (name + ".py")), digest(record)) == _LOCK[name]
               and _json(read(record)) == _json(module.registration()), "different registration")
        rows = module.frozen()
        _check(Counter((c["language"], c["group"], c["expected"], c["split"]) for c in rows) ==
               {(lang, kind, label, split): weight
                for lang in langs for split, size in (("calibration", 8), ("holdout", 4))
                for kind, labels, weight in (("regular", _FORM, size), ("protection", ("unknown",), 2))
                for label in labels}, "different partition")
        _check(all(len({c["source"] for c in rows if c["language"] == lang}) == 28 for lang in langs),
               "duplicate source in a language")
        result.extend(dict(c, cohort=cohort) for c in rows)
    _check(len(result) == len({r["id"] for r in result}) == 448, "different exercises")
    return result


def _capture(cases, points, baseline=False):
    answers = {}
    for c in cases:
        if previous._hit(c, points):
            args = c["file"], c["start"], c["end"], FACT
            jobs = [Request(*args)] if baseline else [Request(*args), Request(*args, OPTIONS)]
            answers[c["id"]] = previous._execute(c, jobs)
    return dict(anchors=points, answers=answers)


def capture(binary, *, baseline=False):
    cases = boards()
    return _capture(cases, selector._points(cases, binary), baseline)


def legacy(packet):
    return selector.legacy(packet)


def _leaves(c, fact):
    nodes = fact["nodes"]
    _check(fact["scope"] == "function-components" and not fact["indexUsed"]
           and fact["root"] == 0 and 0 < len(nodes) <= 96, "bad graph header")
    _check(selector._site(c, nodes[0]["site"]) == [c["start"], c["end"]], "wrong root")
    seen, result = set(), set()

    def visit(i, stack):
        _check(type(i) is int and 0 <= i < len(nodes) and i not in stack, "bad graph edge")
        if i in seen:
            return
        seen.add(i)
        entry = nodes[i]
        where = selector._site(c, entry["site"])
        _check(entry["id"] == i, "incorrect node identity")
        kind = entry["kind"]
        if kind in {"literal", "parameter"}:
            _check("edges" not in entry, "children on a terminal")
            result.add((*where, kind))
        else:
            edges = entry["edges"]
            _check(kind in {"read", "group", "plus", "alternatives"} and edges, "unexpected branch")
            _check(kind == "read" or len(edges) == (1 if kind == "group" else 2), "wrong child count")
            for edge in edges:
                if "definition" in edge:
                    selector._site(c, edge["definition"])
                visit(edge["to"], stack | {i})

    visit(0, set())
    _check(len(seen) == len(nodes) and result, "unreachable nodes or missing data")
    return sorted(result)


def _observe(c, item, arm):
    f = previous._fact(c, item, FACT)
    complete = item["reason"] == "solved"
    if not complete:
        _check(f is None or (not f["complete"] and f["reasons"]), "unexplained refusal")
        if arm == "after":
            _check(f is None or not f.get("nodes"), "partial graph used as an answer")
    else:
        _check(f["complete"] and not f["reasons"] and not item["diagnostics"], "incomplete answer")
    leaves = set()
    if arm == "before" and f:
        for path in f.get("paths", []):
            end = path["terminal"]
            if end["kind"] in {"literal", "open-parameter"}:
                kind = "literal" if end["kind"] == "literal" else "parameter"
                leaves.add((*selector._site(c, end["site"]), kind))
            if complete:
                _check(path["complete"] and end["kind"] == "literal", "unexpected complete endpoint")
        _check(not complete or leaves, "empty baseline")
    if arm == "after" and complete:
        leaves = set(_leaves(c, f))
    answer = ("literal-only" if arm == "before" else f["comparison"]) if complete else "unknown"
    return dict(answer=answer, reason=item["reason"], origins=[list(t) for t in sorted(leaves)])


def _grade(c, row):
    missing = row is None
    protected = c["group"] == "protection"
    if missing:
        return dict(outcome="missed", sameLeaves=False, sent=False)
    _check(row["answer"] in (*_FORM, "mixed", "unknown"), "bad conclusion")
    same = not protected and _json(row["origins"]) == _json(c["origins"])
    if protected:
        outcome = "refused" if row["reason"] in _ABSTAIN else "failed"
    elif row["answer"] == "unknown":
        outcome = "unknown"
    else:
        outcome = "exact" if same and row["answer"] == c["expected"] else "wrong"
    return dict(outcome=outcome, sameLeaves=same, sent=row["answer"] != "parameter-component")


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
            first = r["expected"] == "literal-only"
            nums[("T" if first == d["sent"] else "F") + ("P" if d["sent"] else "N")] += 1
        nums["refused"] = sum(r[arm]["outcome"] == "refused" for r in guards)
        nums["guardFailures"] = len(guards) - nums["refused"]
        result[arm] = {k: nums[k] for k in ("exact", "wrong", "unknown", "missed", "visible",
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
        r = {k: c[k] for k in ("id", "language", "group", "split", "cohort", "expected")}
        for arm, item in zip(("before", "after"), answers.get(key, (None, None)), strict=True):
            obs = _observe(c, item, arm) if item is not None else None
            r[arm] = _grade(c, obs)
        results.append(r)
    return dict(total=_summary(results), positions=sum(map(len, points.values())), targets=len(answers),
                records=results,
                cohorts={tag: _summary([r for r in results if r["cohort"] == tag])
                         for tag in ("number", "text")},
                splits={tag: _summary([r for r in results if r["split"] == tag])
                        for tag in ("calibration", "holdout")},
                languages={tag: {lang: _summary([r for r in results if r["cohort"] == tag
                                                   and r["language"] == lang]) for lang in sorted(langs)}
                           for tag, langs in (("number", LANGUAGES), ("text", TEXT))})


def score(packet):
    return _score(boards(), packet)


def project(report):
    cells = []
    for lang, row in sorted(report["languages"]["text"].items()):
        counts = row["after"]
        if (row["regular"] == 24 and row["protection"] == counts["refused"] == 4
                and row["regressions"] == 0 and counts["exact"] == 24
                and counts["TP"] == counts["TN"] == 12 and counts["FP"] == counts["FN"] == 0):
            cells.append(dict(cwe=1051, language=lang, contract="declared-drawing-node-name",
                              positive=12, negative=12, positiveMissed=0, negativeRetained=0, unknown=0))
    return cells


def workload(packet):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in boards():
        key = c["id"]
        if key not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        expected["before"][key], expected["after"][key] = packet["answers"][key]
        for group in (c["group"], c["cohort"], c["split"], "lang-" + c["language"]):
            groups.setdefault(group, []).append(key)
    return jobs, expected, groups
