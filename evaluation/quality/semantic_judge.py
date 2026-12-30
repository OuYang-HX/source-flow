"""Point, mechanism and conditional scoring for semantic_exercises.

The public analyzer never sees labels. A supplied policy compares raw public
facts, and an independent label audits the evidence, including every anchor.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .semantic_cases import LANG, NAMES, SELECTORS, digest, freeze, population, require, source_id


def _loc(row):
    pos = row["byteOffset"]
    require(type(row["line"]) is int and type(pos["start"]) is int and type(pos["end"]) is int,
            "non-integer source position")
    return dict(line=row["line"], byteOffset=pos)


def _positioned(file, row):
    require(row["file"] == file, "different evidence file")
    return _loc(row)


def _one(rows):
    require(len(rows) == 1, "nonunique source evidence")
    return rows[0]


def _query(fact, req, label):
    data = fact["query"]
    require(data["complete"] is True and not data["reasons"], "inconsistent SQL completeness")
    stmt = _one(data["statements"])
    require(stmt["kind"] == "select" and _loc(stmt) == req["site"], "different SQL statement")
    require([_loc(j) for j in stmt["joins"]] == label["joins"], "outer JOIN positions")
    require([_loc(q) for q in stmt["nested"]] == label["nested"], "direct subquery positions")
    require(all(q["kind"] == "select" and not q["nested"] for q in stmt["nested"]),
            "uncertain nesting level")
    table = stmt["relations"][0]
    require(table["kind"] == "object_reference" and _loc(table) == label["table"],
            "missing primary relation")
    return dict(relation=_loc(table), joins=len(stmt["joins"]), nested=len(stmt["nested"]))


def _objects(fact, q, label):
    policy, file = q["policy"], q["file"]
    require(fact["kind"] == "object-paths" and fact["point"] == "after-statement"
            and fact["assumptions"] and _loc(fact) == q["requests"][0]["site"], "object point")
    require([_positioned(file, t) for t in fact["inputFlags"]] == label["flags"], "flag order")
    ids = {v["id"]: _positioned(file, v) for v in fact["allocations"]}
    require(len(ids) == len(fact["allocations"]) and all(type(k) is int for k in ids), "allocation identity")
    variables = [v["declaration"] for v in fact["variables"]]
    indexes = [_one([i for i, site in enumerate(variables) if site == loc]) for loc in policy["variables"]]
    for read in policy["reads"]:
        field = _one([e for e in fact["fields"] if e["kind"] == "read" and _positioned(file, e["site"]) == read])
        require(_positioned(file, field["declaration"]) == policy["field"], "key field declaration")
    masks = {r["mask"]: r["objects"] for r in fact["paths"]}
    require(len(masks) == len(fact["paths"]) and all(type(k) is int for k in masks)
            and set(masks) == set(range(len(label["masks"]))), "incomplete Boolean rows")
    witness = []
    for mask, expected in enumerate(label["masks"]):
        row = masks[mask]
        require(len(row) == len(variables), "wrong object arity")
        actual = [row[i] for i in indexes]
        if any(v is None for v in actual):
            return None
        require(all(type(v) is int for v in actual)
                and [ids[v] for v in actual] == [label["origins"][i] for i in expected],
                "mismatched object origin")
        left, right, x, y = actual
        if left != right and x == y:
            witness.append(mask)
    return dict(sharedByDistinct=witness)


def _state(fact, q, req, label):
    target = label["values"][req["key"]]
    sites = [_positioned(q["file"], r) for r in fact["evidence"] if r["role"] == "call"]
    callees = [_positioned(q["file"], r) for r in fact["evidence"] if r["role"] == "callee"]
    if not sites or not callees:
        return None
    require(req["site"] in sites and target["callee"] in callees, "wrong call or declaration")
    value = fact["value"]
    if fact["kind"] == "finite" and fact["elementKind"] == "integer":
        require(all(type(v) is int for v in value) and sorted(value) == target["possible"],
                "wrong finite call result")
        return None
    require(fact["kind"] == "integer" and type(value) is int and value == target["value"], "wrong scalar")
    return value


def _summary(fact, q, req, label):
    root = req["key"].removeprefix("summary-")
    require(fact["kind"] == "int-summaries" and fact["status"] == "exact" and fact["assumptions"]
            and _loc(fact) == req["site"] and fact["inputs"] == 1 and not fact["parameters"],
            "wrong method summary")
    value = _one(fact["values"])
    require(type(value) is int and value == label["values"][root]["value"], "wrong method result")
    checks = {root}
    if root == "effect" and "result" in label["values"]:
        checks.add("result")
    calls = [r for r in fact["sites"] if r["kind"] == "call"]
    require(len(calls) == len(checks), "missing method call evidence")
    results = {}
    for key in sorted(checks):
        expected = label["values"][key]
        which = _one([a for a in q["requests"] if a["key"] == key])
        call = _one([r for r in calls if _positioned(q["file"], r) == which["site"]])
        require(call["visits"] == 1 and _positioned(q["file"], call["target"]) == expected["target"],
                "wrong summary target")
        x = call["result"]["lower"]
        require(type(x) is int and x == call["result"]["upper"] == expected["value"], "wrong call bounds")
        results[key] = x
    return results


def mechanism(q, label, req, row):
    """Audit one exact API request independently of the policy conclusion."""
    name = req["fact"]
    try:
        require(_positioned(q["file"], row) == req["site"] and list(row["facts"]) == [name],
                "different public selection")
        fact = row["facts"][name]
        if fact["complete"] is False:
            require(bool(fact["reasons"]), "unexplained refusal")
            return dict(status="unknown", reasons=fact["reasons"])
        require(fact["complete"] is True and fact["reasons"] == [], "inconsistent completeness")
        if name == "syntax":
            result = _query(fact, req, label)
        elif name == "object_paths":
            result = _objects(fact, q, label)
        elif name == "state":
            result = _state(fact, q, req, label)
        else:
            require(name == "int_summaries", "unknown observation")
            result = _summary(fact, q, req, label)
        if result is None:
            return dict(status="insufficient", reasons=["no unique value or direct evidence"])
        return dict(status="exact", value=result)
    except ValueError as exc:
        return dict(status="incorrect", reasons=[str(exc)])
    except (KeyError, IndexError, TypeError, AttributeError):
        return dict(status="incorrect", reasons=["malformed evidence"])


def compare(policy, facts):
    """Compare complete witnessed results with the caller's frozen requirement."""
    kind = policy["kind"]
    if kind == "shape":
        query = facts["query"]
        if query["relation"] != policy["relation"] or policy["rows"] is None:
            return None
        rows, joins, nested = policy["minimum"]
        return policy["rows"] >= rows and query["joins"] >= joins and query["nested"] >= nested
    if kind == "keys":
        if policy["required"] != "identity" or policy["namespace"] not in ("one", "two"):
            return None
        return policy["namespace"] == "one" and bool(facts["point"]["sharedByDistinct"])
    if kind == "fallback":
        if policy["supplied"] is None or policy["supplied"] in policy["supported"] or policy["fallback"] is None:
            return None
        return facts["effect"] != policy["fallback"]
    if kind == "report":
        if policy["sheet"] is None or policy["result"] is None or policy["result"] != policy["probe"]:
            return None
        return facts["result"] != policy["result"] and facts["effect"] != facts["comparison"]
    require(kind == "ordinary", "missing requirement")
    actions = dict(policy["actions"])
    if facts["result"] not in actions or facts["result"] in policy["anticipated"]:
        return None
    return facts["effect"] != actions[facts["result"]]


def _evaluate(policy, readings, reached, expected, *, supplemental=False):
    wrong = any(item["status"] == "incorrect" for item in readings.values())
    measured = all(item["status"] == "exact" for item in readings.values())
    verdict = None
    if measured:
        facts = {}
        for name, item in readings.items():
            if supplemental:
                facts.update(item["value"])
            else:
                facts[name] = item["value"]
        verdict = compare(policy, facts)
    delivered = verdict if reached else None
    if wrong:
        category = "wrong-proof"
    elif expected is None:
        category = "overclaim" if verdict is not None else "guarded" if measured else "guard-unresolved"
    elif verdict is not None and verdict != expected:
        category = "wrong-verdict"
    elif not reached:
        category = "missed-anchor"
    elif delivered is None:
        category = "unknown"
    else:
        category = "conditional"
    return dict(positions=reached, measured=measured, direct=verdict, delivered=delivered, category=category)


def grade(q, label, replies, hits):
    require(q["id"] == label["id"] and set(replies) == {r["key"] for r in q["requests"]}, "changed requests")
    facts, groups = {}, {"primary": {}, "supplemental": {}}
    for req in q["requests"]:
        key = req["key"]
        item = mechanism(q, label, req, replies[key])
        facts[key] = item
        span = req["site"]["byteOffset"]
        item["position"] = (req["anchor"], span["start"], span["end"]) in hits
        item["fact"] = req["fact"]
        groups["supplemental" if req["fact"] == "int_summaries" else "primary"][key] = item
    result = dict(id=q["id"], cwe=label["cwe"], family=label["family"], mechanisms=facts,
                  expected=label["changed"], guard=label["guard"], stress=label["stress"])
    for name, group in groups.items():
        if group:
            result[name] = _evaluate(q["policy"], group, all(r["position"] for r in group.values()),
                                     label["changed"], supplemental=name != "primary")
    return result


def account(inputs, hits):
    require(inputs.keys() == hits.keys(), "incomplete selection inventory")
    totals, groups, by_id = Counter(), defaultdict(Counter), {}
    for filename, (uid, source, targets) in inputs.items():
        ext = filename.rsplit(".", 1)[1]
        asked, actual = set(map(tuple, targets)), set(map(tuple, hits[filename]))
        require(asked and len(asked) == len(targets) and len(actual) == len(hits[filename]), "duplicate location")
        require(all(k in SELECTORS and k.endswith("-" + ext) and type(a) is type(b) is int
                    and 0 <= a < b <= len(source.encode()) for k, a, b in actual | asked), "invalid location")
        row = Counter(inputs=1, complete=int(asked <= actual), candidates=len(actual), required=len(asked),
                      reached=len(asked & actual), unlabelled=len(actual - asked), missed=len(asked - actual))
        totals.update(row)
        groups[ext].update(row)
        by_id[uid] = actual
    return dict(astGrep="ast-grep 0.51.4", totals=totals, perExtension=dict(groups)), by_id


def _record(row, expected, lane):
    # Preserve every conditional decision in the review queue. Counts for
    # exact direction and incomplete evidence have their own denominators.
    result = lane["delivered"]
    row.update(items=1, transported=int(lane["positions"]), measured=int(lane["measured"]),
               wrong=int(lane["category"] in {"wrong-proof", "wrong-verdict", "overclaim"}))
    if expected is None:
        row.update(guards=1, guarded=int(lane["category"] == "guarded"),
                   guardedUnresolved=int(lane["category"] == "guard-unresolved"),
                   overclaim=int(lane["category"] == "overclaim"))
        return
    row.update(positive=int(expected), negative=int(not expected), conditional=1,
               positiveMissed=0, negativeRetained=int(not expected), unknown=int(result is None),
               correctPositive=int(expected and result is True), correctNegative=int(not expected and result is False),
               positiveUnknown=int(expected and result is None), negativeUnknown=int(not expected and result is None),
               incorrectPositive=int(not expected and result is True), incorrectNegative=int(expected and result is False))


def tally(replies, hits):
    questions, labels = freeze()
    transport, by_id = account(population(questions), hits)
    require(set(replies) == {q["id"] for q in questions}, "changed response roster")
    lanes = {"primary": defaultdict(Counter), "supplemental": defaultdict(Counter)}
    mechanisms, grades, rows, pressure = defaultdict(Counter), Counter(), [], Counter()
    for q, y in zip(questions, labels, strict=True):
        result = grade(q, y, replies[q["id"]], by_id[source_id(q)])
        ext = q["file"].rsplit(".", 1)[1]
        language = LANG.get(ext, ext)
        result["language"] = language
        rows.append(result)
        for item in result["mechanisms"].values():
            mechanisms[item["fact"]].update([item["status"]])
        for lane in lanes:
            if lane in result:
                _record(lanes[lane][y["cwe"], language], y["changed"], result[lane])
        grades[result["primary"]["category"]] += 1
        if result["stress"]:
            pressure[result["primary"]["category"]] += 1
    additions, stats, supplemental = [], {}, {}
    for group, dest in (("primary", stats), ("supplemental", supplemental)):
        for (code, lang), items in sorted(lanes[group].items()):
            dest.setdefault(str(code), {})[lang] = items
            if (group == "primary" and items["correctPositive"] and items["correctNegative"]
                    and not items["wrong"] and not lanes["supplemental"].get((code, lang), {}).get("wrong", 0)):
                additions.append(dict(cwe=code, language=lang, contract=NAMES[code],
                                      **{k: items[k] for k in ("positive", "negative", "positiveMissed",
                                                               "negativeRetained", "unknown")}))
    return additions, dict(transport=transport, grades=grades, stress=pressure, mechanisms=dict(mechanisms),
                           stats=stats, supplemental=supplemental, rows=rows, responses=digest(replies))
