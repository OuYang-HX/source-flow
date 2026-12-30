"""Independent position audit and three conditional classroom comparisons."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations, product
import operator

from .contract_cases import LANGUAGES, NAMES, SELECTORS, digest, freeze, population, require, source_id

_OPS = {"+=": operator.add, "-=": operator.sub, "*=": operator.mul, "^=": operator.xor,
        "|=": operator.or_, "&=": operator.and_}


class _Unresolved(Exception):
    pass


def _loc(row):
    span = row["byteOffset"]
    require(all(type(k) is int for k in (span["start"], span["end"], row["line"])), "invalid span")
    return dict(line=row["line"], byteOffset=span)


def _site(file, row):
    require(row["file"] == file, "different file")
    return _loc(row)


def _only(rows):
    require(len(rows) == 1, "nonunique evidence")
    return rows[0]


def _fact(file, row, name, site):
    require(_site(file, row) == site and list(row["facts"]) == [name], "wrong selected fact or location")
    data = row["facts"][name]
    if data["complete"] is False:
        require(data["reasons"], "unexplained refusal")
        raise _Unresolved(data["reasons"][0])
    require(data["complete"] is True and data["reasons"] == [], "inconsistent completeness")
    return data


def _literal(file, row, item):
    result = _fact(file, row, "value", item["site"])
    value = result["value"]
    require(result["kind"] == ("boolean" if type(value) is bool else "integer")
            and type(value) is type(item["value"]) and value == item["value"], "wrong literal")
    return value


def _call(file, data, request, label, index):
    answer = _fact(file, data["state"], "state", request["site"])
    calls = [_site(file, r) for r in answer["evidence"] if r["role"] == "call"]
    targets = [_site(file, r) for r in answer["evidence"] if r["role"] == "callee"]
    if not calls or not targets:
        raise _Unresolved("missing call or target location")
    require(_only(calls) == request["site"] and _only(targets) == label["target"], "wrong callee")
    values = [_literal(file, v, item) for v, item in zip(data["arguments"], label["arguments"][index], strict=True)]
    require(answer["kind"] == "integer" and type(answer["value"]) is int
            and answer["value"] == label["results"][index], "wrong direct result")
    return dict(args=values, result=answer["value"], declaration=targets[0])


def _leaf(file, data, request, label, index):
    leaf = _literal(file, data["literal"], label["leaves"][index])
    if "contract" not in request:
        return dict(leaf=leaf)
    g = _fact(file, data["visit"], "guarded_events", request["site"])
    require(g["kind"] == "guarded-events" and g["assumptions"] and g["phase"] == "after"
            and _site(file, g["target"]) == request["site"]
            and _site(file, _only(g["events"])) == request["site"], "wrong traversal anchor")
    require([_site(file, p) for p in g["parameters"]] == label["parameters"], "wrong flag identity")
    reached = label["reached"]
    require(g["inputCount"] == len(label["arguments"]) and g["reachedInputs"] == len(reached),
            "wrong number of supporting inputs")
    if reached:
        require(g["status"] == "all" and g["states"] == [1], "inconsistent selected visit")
        w = _only(g["witnesses"])
        possible = [[v["value"] for v in label["arguments"][i]] for i in reached]
        require(w["inputs"] in possible and all(type(a) is bool for a in w["inputs"])
                and w["supportCount"] == len(reached) and w["repeated"] is False
                and w["blocks"][-1] == g["target"]["block"] and w["before"] == 0 and w["after"] == 1,
                "unsupported visit witness")
    else:
        require(g["status"] == "unreachable" and not g["states"] and not g["witnesses"], "false traversal")
    return dict(leaf=leaf, support=g["reachedInputs"])


def _field(file, data, request, label):
    f = _fact(file, data["binding"], "class_state", request["site"])
    if data["synchronized"]:
        raise _Unresolved("synchronized method outside the independent entry model")
    require(f["kind"] == "class-state" and f["scope"] == "method" and f["assumptions"]
            and _loc(f) == request["site"], "wrong field scope")
    field, method = _only(f["fields"]), _only(f["methods"])
    require(field["declaration"] == label["field"] and field["type"] == "int"
            and field["initializer"] == label["initial"] and field["static"] is True and field["final"] is False
            and field["volatile"] is label["volatile"], "wrong field declaration")
    value = _literal(file, data["initializer"], dict(site=field["initializer"], value=label["start"]))
    require(method["static"] is True and method["declaration"] == label["method"], "wrong method")
    shadow = None
    if label["local"] is not None:
        shadow = _only(method["shadowed"])
        require(shadow["declaration"] == label["local"] and shadow["origin"] == "local"
                and shadow["field"] == 0, "incorrect local binding")
    else:
        require(not method["shadowed"], "unexplained shadowing")
    direct = bool(method["accesses"])
    require(direct == label["stores"] and field["writes"] == field["reads"] == int(direct), "wrong storage")
    if direct:
        site = _only(method["accesses"])
        require(site["field"] == 0 and site["receiver"] == ("type" if label["qualified"] else "simple")
                and (shadow is None or not shadow["accesses"]), "wrong field receiver")
    else:
        site = _only(shadow["accesses"])
    require(_loc(site) == label["target"] and site["mode"] == "read-write", "wrong access site")
    return dict(initial=value, volatile=field["volatile"], slot=field["declaration"], direct=direct)


def _update(file, data, request, label, owner):
    syntax = _fact(file, data["syntax"], "syntax", request["site"])
    require(syntax["kind"] == "assignment_expression" and syntax["parent"] == "expression_statement"
            and _loc(syntax["unit"]) == owner, "wrong compound update")
    require(data["operator"] == label["op"] and data["operatorSite"] == label["operator"]
            and data["target"] == label["target"] and data["oneStep"], "unknown update operation")
    right = _literal(file, data["rhs"], dict(site=label["rhs"], value=label["operand"]))
    return dict(operator=data["operator"], right=right)


def check(part, label, index, item):
    request, file = part["requests"][index], part["file"]
    try:
        if item.get("unavailable"):
            raise _Unresolved(item["unavailable"])
        if request["role"] == "call":
            result = _call(file, item, request, label, index)
        elif request["role"] == "return":
            result = _leaf(file, item, request, label, index - len(label["arguments"]))
        elif request["role"] == "field":
            result = _field(file, item, request, label)
        else:
            result = _update(file, item, request, label, part["requests"][0]["site"])
        return dict(status="exact", value=result)
    except _Unresolved as exc:
        return dict(status="unknown", reason=str(exc))
    except ValueError as exc:
        return dict(status="wrong", reason=str(exc))
    except (TypeError, KeyError, AttributeError, IndexError):
        return dict(status="wrong", reason="malformed evidence")


def platforms(policy, pieces):
    a, b = policy["implementations"]
    if a["profile"] == b["profile"] or a["operation"] != b["operation"] or a["unit"] != b["unit"]:
        return None, dict(kind="different-contract")
    tables = []
    for spec, rows in zip((a, b), pieces, strict=True):
        if any(r["declaration"] != spec["declaration"] for r in rows):
            return None, dict(kind="unverified-platform")
        table = {_only(r["args"]): r["result"] for r in rows}
        if len(table) != len(rows) or sorted(table) != policy["domain"]:
            return None, dict(kind="incomplete-domain")
        tables.append(table)
    left, right = tables
    different = [n for n in policy["domain"] if left[n] != right[n]]
    return bool(different), dict(kind="different" if different else "equivalent", differences=different)


def decision(policy, rows):
    leaves = [r["leaf"] for r in rows if "leaf" in r]
    selected = _only([r for r in rows if "support" in r])
    if not selected["support"]:
        return None, dict(kind="unreachable")
    if len(set(leaves)) != len(leaves):
        return None, dict(kind="ambiguous")
    table = {tuple(r["args"]): r["result"] for r in rows if "args" in r}
    domain = list(product((False, True), repeat=3))
    require(sorted(table) == domain and set(table.values()) <= set(leaves), "unverified total function")
    traversals = [i for i, row in enumerate(domain) if table[row] == selected["leaf"]]
    require(len(traversals) == selected["support"], "state and guarded support disagree")
    if len(policy["expected"]) != len(domain):
        return None, dict(kind="incomplete")
    disagreements = [i for i in traversals if table[domain[i]] != policy["expected"][i]]
    kind = "always" if disagreements == traversals else "mixed" if disagreements else "never"
    return kind == "always", dict(kind=kind, visits=traversals, different=disagreements)


def schedules(start, op, rhs, direct):
    """Enumerate all shuffles preserving each lane's read-before-write order."""
    require(type(start) is type(rhs) is int and op in _OPS and 0 <= start <= 32 and 0 <= rhs <= 16,
            "unsupported operation domain")
    totals = []
    for positions in combinations(range(4), 2):
        shared, loaded = start, [None, None]
        order = []
        for k in range(4):
            lane = int(k not in positions)
            order.append(lane)
            if loaded[lane] is None:
                loaded[lane] = shared
            elif direct:
                shared = _OPS[op](loaded[lane], rhs)
                require(0 <= shared <= 8192, "outside nonnegative arithmetic domain")
        totals.append(dict(order=order, final=shared))
    return totals


def overlap(policy, rows):
    field, update = rows
    if (policy["entries"] != 2 or policy["finalOnly"] is not True or policy["field"] != field["slot"]
            or policy["schedule"] != "all-read-before-own-write-shuffles" or not field["volatile"]):
        return None, dict(kind="unconfirmed-model")
    paths = schedules(field["initial"], update["operator"], update["right"], field["direct"])
    reference = paths[0]["final"]
    return any(p["final"] != reference for p in paths), dict(kind="modeled", paths=paths)


def compare(policy, pieces):
    if policy["kind"] == "platform":
        return platforms(policy, pieces)
    if policy["kind"] == "decision":
        return decision(policy, _only(pieces))
    require(policy["kind"] == "overlap", "unknown policy")
    return overlap(policy, _only(pieces))


def grade(q, y, response, selected):
    require(q["id"] == y["id"], "changed question")
    observations, parts, anchored = [], [], True
    for part, label in zip(q["parts"], y["parts"], strict=True):
        key = source_id(part)
        anchored &= key in selected
        answers = response[key]
        require(len(answers) == len(part["requests"]), "missing raw answer")
        records = [check(part, label, i, item) for i, item in enumerate(answers)]
        observations.extend(records)
        parts.append([r["value"] for r in records if r["status"] == "exact"])
    wrong = any(r["status"] == "wrong" for r in observations)
    complete = all(r["status"] == "exact" for r in observations)
    direct, proof = None, {}
    if complete:
        try:
            direct, proof = compare(q["policy"], parts)
            if y["cwe"] == 670:
                require(proof["kind"] == y["detail"], "incorrect traversal partition")
            if y["cwe"] == 1058 and direct is not None:
                oracle = y["parts"][0]
                expected = [oracle["serial"]] + [oracle["overlapping"]] * 4 + [oracle["serial"]]
                require([p["final"] for p in proof["paths"]] == expected, "wrong schedule effects")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            proof = dict(reason=str(exc))
            wrong = True
    delivered = direct if anchored else None
    if wrong:
        category = "wrong-proof"
    elif y["changed"] is None:
        category = "overclaim" if direct is not None else "guarded" if complete else "guard-unresolved"
    elif direct is not None and direct is not y["changed"]:
        category = "wrong-verdict"
    elif not anchored:
        category = "missing-position"
    else:
        category = "conditional" if delivered is not None else "unknown"
    return dict(id=q["id"], family=y["family"], cwe=y["cwe"], expected=y["changed"], proof=proof,
                direct=direct, actual=delivered, anchored=anchored, complete=complete, category=category,
                problems=[dict(index=i, **v) for i, v in enumerate(observations) if v["status"] != "exact"])


def tally(response, hits):
    from . import classroom_positions

    questions, labels = freeze()
    inputs = population(questions)
    transport, selected = classroom_positions.account(inputs, SELECTORS, hits)
    require(set(response) == {r[0] for r in inputs.values()}, "changed response population")
    counts, grades, details = defaultdict(Counter), Counter(), []
    for q, y in zip(questions, labels, strict=True):
        result = grade(q, y, response, selected)
        expected, actual, category = result["expected"], result["actual"], result["category"]
        grades[category] += 1
        lang = LANGUAGES[q["parts"][0]["file"].rsplit(".", 1)[1]]
        result["language"] = lang
        details.append(result)
        row = counts[y["cwe"], lang]
        row.update(items=1, anchored=int(result["anchored"]), measured=int(result["complete"]),
                   wrong=int(category in {"wrong-proof", "overclaim", "wrong-verdict"}))
        if expected is None:
            row.update(guards=1, guarded=int(category == "guarded"), unresolvedGuard=int(category == "guard-unresolved"),
                       overclaim=int(category == "overclaim"))
        else:
            row.update(positive=int(expected), negative=int(not expected), conditional=1,
                       positiveMissed=0, negativeRetained=int(not expected), unknown=int(actual is None),
                       correctPositive=int(expected and actual is True), correctNegative=int(not expected and actual is False),
                       incorrectPositive=int(not expected and actual is True), incorrectNegative=int(expected and actual is False),
                       positiveUnknown=int(expected and actual is None), negativeUnknown=int(not expected and actual is None))
    stats, additions = {}, []
    for (code, lang), row in sorted(counts.items()):
        stats.setdefault(str(code), {})[lang] = row
        if row["correctPositive"] and row["correctNegative"] and not row["wrong"]:
            additions.append(dict(cwe=code, language=lang, contract=NAMES[code],
                                  **{k: row[k] for k in ("positive", "negative", "positiveMissed",
                                                         "negativeRetained", "unknown")}))
    return additions, dict(transport=transport, grades=grades, stats=stats, rows=details, raw=digest(response))
