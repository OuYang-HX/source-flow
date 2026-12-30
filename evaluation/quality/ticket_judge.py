"""Audit every lexical write and reachable witness before comparing the policy."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations

from .ticket_cases import LANG, NAMES, SELECTORS, digest, freeze, population, require, source_id


class _Unknown(Exception):
    pass


def _loc(item):
    span = item["byteOffset"]
    require(type(item["line"]) is int and type(span["start"]) is type(span["end"]) is int, "invalid position")
    return dict(line=item["line"], byteOffset=span)


def _at(file, item):
    require(item["file"] == file, "position in a different file")
    return _loc(item)


def _index(i, size):
    require(type(i) is int and 0 <= i < size, "index outside evidence table")
    return i


def _complete(file, raw, where, name):
    require(_at(file, raw) == where and list(raw["facts"]) == [name], "wrong selected fact")
    fact = raw["facts"][name]
    if fact["complete"] is False:
        require(fact["reasons"], "unexplained refusal")
        if name == "alias_events":
            require(fact["status"] == "unknown" and not fact["witnesses"] and not fact["states"],
                    "unsupported branch carries evidence")
        raise _Unknown(fact["reasons"][0])
    require(fact["complete"] is True and fact["reasons"] == [], "uncertain completeness")
    return fact


def _tables(q, y, f, graph):
    file = q["file"]
    require(f["kind"] == "alias-events" and f["assumptions"] and f["phase"] == q["contract"]["phase"],
            "missing assumptions or changed phase")
    require([_at(file, p) for p in f["parameters"]] == y["parameters"], "unverified Boolean declaration")
    slots = [y["slots"].index(_at(file, row)) for row in f["slots"]]
    require(sorted(slots) == list(range(len(y["slots"]))), "different local roster")
    tickets, events = y["ticketOrder"], y["order"]
    require([_at(file, item) for item in f["tickets"]] == [y["tickets"][i] for i in tickets], "ticket origins")
    ledger = {}
    writes = {s: [] for s in slots}
    calls = {}
    for i, step in enumerate(y["steps"]):
        if "event" in step:
            calls[step["event"]] = i, step
        else:
            writes[step["slot"]].append((i, step))

    def record(row, i):
        block = _index(row["block"], len(graph["blocks"]))
        require(block > 1 and block not in ledger and graph["blocks"][block]["kind"] == "statement",
                "inconsistent statement block")
        ledger[block] = i

    for local, slot in zip(f["slots"], slots, strict=True):
        for written, (i, step) in zip(local["writes"], writes[slot], strict=True):
            require(_at(file, written) == step["location"], "write target position")
            record(written, i)
            if step["role"] == "origin":
                index = _index(written["ticket"], len(tickets))
                require(tickets[index] == step["ticket"] and f["tickets"][index]["block"] == written["block"],
                        "origin bound to a different write")
            else:
                require(slots[_index(written["sourceSlot"], len(slots))] == step["source"]
                        and _at(file, written["read"]) == step["read"], "copy source or position")

    for row, e in zip(f["events"], events, strict=True):
        index, step = calls[e]
        require(_at(file, row) == step["call"] and _at(file, row["argument"]) == step["location"]
                and slots[_index(row["slot"], len(slots))] == step["slot"], "marker position or operand")
        record(row, index)
    where = f["target"]
    if y["chosen"] is None:
        end = y["function"]["byteOffset"]["end"]
        point = dict(line=1 + q["source"].encode()[:end].count(b"\n"), byteOffset=dict(start=end, end=end))
        require(where["block"] == 1 and _at(file, where) == point, "normal exit location")
    else:
        require(_at(file, where) == q["site"] and ledger[where["block"]] == calls[y["chosen"]][0],
                "selected prefix location")
    require(len(ledger) == len(y["steps"]), "missing statement evidence")
    return slots, ledger


def _row(y, slot_order, witness, side):
    """Convert from implementation indices to the paper declaration order."""
    tickets, events = y["ticketOrder"], y["order"]

    def ordered(order, array, is_id):
        result = [None] * len(order)
        for actual, value in zip(order, array, strict=True):
            if is_id and value is not None:
                value = tickets[_index(value, len(tickets))]
            elif not is_id:
                _index(value, 8)
            result[actual] = value
        return result

    return dict(vector=ordered(tickets, witness[side], False),
                env=ordered(slot_order, witness["bindings" + side.title()], True),
                recent=ordered(events, witness["last" + side.title()], True))


def _route(y, path, w, graph, terminal, ledger):
    route = w["blocks"]
    require(route[0] == 0 and route[-1] == terminal and len(route) == len(set(route)), "non-prefix witness")
    require([ledger[b] for b in route if b in ledger] == path["steps"], "lexical path replay")
    edges = {(e["from"], e["to"]): e["kind"] for e in graph["edges"]}
    taken = [edges[u, v] for u, v in zip(route, route[1:]) if graph["blocks"][u]["kind"] == "branch"]
    require(all((u, v) in edges for u, v in zip(route, route[1:])), "witness is not a control path")
    last = path["steps"][-1] if y["chosen"] is not None else len(y["steps"]) - 1
    guards = [s["guard"] for s in y["steps"][:last + 1] if s["guard"]]
    expected = ["true" if path["inputs"][0] == (k == "+") else "false" for k in guards]
    require(taken == expected, "branch replay")


def _pairs(y, phase):
    result = []
    for i, j in combinations(range(len(y["order"])), 2):
        relations = set()
        missing = False
        for path in y["paths"]:
            recent = path[phase]["recent"]
            left, right = recent[y["order"][i]], recent[y["order"][j]]
            if left is None or right is None:
                missing = True
            else:
                relations.add(left == right)
        relation = {frozenset(): "absent", frozenset([True]): "same", frozenset([False]): "distinct",
                    frozenset([True, False]): "mixed"}[frozenset(relations)]
        result.append(dict(left=i, right=j, missing=missing, relation=relation))
    return result


def _witnesses(q, y, f, graph, slots, ledger):
    require(f["inputCount"] == f["reachedInputs"] == len(y["paths"]), "different reachability")
    rows = {tuple(p["inputs"]): p for p in y["paths"]}
    counts = Counter(digest([p["before"], p["after"]]) for p in y["paths"])
    for w in f["witnesses"]:
        require(w["repeated"] is False and all(type(b) is bool for b in w["inputs"]), "invalid witness input")
        path = rows[tuple(w["inputs"])]
        before, after = _row(y, slots, w, "before"), _row(y, slots, w, "after")
        require(before == path["before"] and after == path["after"], "wrong state, binding or last event")
        require(type(w["supportCount"]) is int and w["supportCount"] == counts.pop(digest([before, after])),
                "incorrect number of merged inputs")
        _route(y, path, w, graph, f["target"]["block"], ledger)
    require(not counts, "missing reachable witness")
    phase = "after" if f["phase"] == "after" else "before"
    for side in ("before", "after"):
        vectors = sorted({tuple(p[side]["vector"][i] for i in y["ticketOrder"]) for p in y["paths"]})
        require(f[side] == list(map(list, vectors)), "wrong set of reachable states")
    require(f["states"] == f[phase] and f["pairs"] == _pairs(y, phase), "incorrect summary or event pairs")
    allowed = q["contract"]["allowed"]
    passed = [all(s in allowed for s in vector) for vector in f["states"]]
    status = "all" if all(passed) else "mixed" if any(passed) else "none"
    require(f["status"] == status, "wrong protocol acceptance")


def compare(policy, witnesses):
    """Only measured witnesses and caller-specified roles decide the contract."""
    roles, deviations = policy["roles"], []
    for w in witnesses:
        if policy["kind"] == "active":
            if not policy["allLocal"] or not policy["requiresToken"]:
                return None
            ticket = w["lastBefore"][roles["issue"]]
            if ticket is None:
                return None
            deviates = w["before"][ticket] == 1 and ticket not in w["bindingsBefore"]
        elif policy["kind"] == "document":
            if policy["handle"] != "sheet" or policy["returnBy"] != "normal-exit":
                return None
            ticket = w["lastBefore"][roles["start"]]
            if (ticket is None or ticket != w["lastBefore"][roles["end"]] or
                    ticket not in w["bindingsBefore"] or w["before"][ticket] not in (0, 2)):
                return None
            deviates = w["before"][ticket] == 2
        else:
            require(policy["kind"] == "exclusive", "unknown role")
            if policy["required"] is not True or not policy["ordinaryGuards"]:
                return None
            ticket = w["lastAfter"][roles["point"]]
            if ticket is None:
                return None
            deviates = w["before"][ticket] != 1 or w["after"][ticket] != 1
        deviations.append(deviates)
    return any(deviations) if deviations else None


def grade(q, y, result, anchored, *, opt_in=False):
    key = "boolean" if opt_in else "ordinary"
    reasons, direct, visits, measured, wrong = [], None, 0, False, False
    try:
        if "rejected" in result[key]:
            require(opt_in and q["jsBoolean"], "rejected ordinary request")
            raise _Unknown("Boolean ticket contract unavailable")
        f = _complete(q["file"], result[key], q["site"], "alias_events")
        graph = _complete(q["file"], result["control"], q["site"], "control")
        if opt_in:
            require(any("boolean" in text.lower() for text in f["assumptions"]), "unqualified Boolean answer")
        elif q["jsBoolean"]:
            raise ValueError("JavaScript argument types not supplied")
        if not y["paths"]:
            require(y["family"] != "duplicate", "combined duplicate origins")
            raise _Unknown("outside the registered branch conditions")
        slots, ledger = _tables(q, y, f, graph)
        _witnesses(q, y, f, graph, slots, ledger)
        measured = True
        visits = len(f["witnesses"])
        direct = compare(q["policy"], f["witnesses"])
    except _Unknown as exc:
        reasons = [str(exc)]
    except ValueError as exc:
        wrong, reasons = True, [str(exc)]
    except (KeyError, TypeError, AttributeError, IndexError):
        wrong, reasons = True, ["malformed evidence"]
    expected = y["changed"]
    actual = direct if anchored else None
    if wrong:
        category = "wrong-proof"
    elif expected is None:
        category = "overclaim" if direct is not None else "guarded" if measured else "guard-unresolved"
    elif direct is not None and direct is not expected:
        category = "wrong-verdict"
    elif not anchored:
        category = "missing-position"
    else:
        category = "conditional" if actual is not None else "unknown"
    return dict(id=q["id"], cwe=y["cwe"], language=LANG[q["file"].rsplit(".", 1)[1]], family=y["family"],
                expected=expected, category=category, anchored=anchored, measured=measured,
                witnesses=visits, direct=direct, actual=actual, reasons=reasons)


def _record(counts, row):
    target = counts[row["cwe"], row["language"]]
    category = row["category"]
    target.update(items=1, anchored=int(row["anchored"]), measured=int(row["measured"]),
                  witnesses=row["witnesses"], wrong=int(category in {"wrong-proof", "overclaim", "wrong-verdict"}))
    expected, actual = row["expected"], row["actual"]
    if expected is None:
        target.update(guards=1, guarded=int(category == "guarded"), unresolvedGuard=int(category == "guard-unresolved"),
                      overclaim=int(category == "overclaim"))
    else:
        target.update(positive=int(expected), negative=int(not expected), conditional=1,
                      positiveMissed=0, negativeRetained=int(not expected), unknown=int(actual is None),
                      correctPositive=int(expected and actual is True), correctNegative=int(not expected and actual is False),
                      positiveUnknown=int(expected and actual is None), negativeUnknown=int(not expected and actual is None),
                      incorrectPositive=int(not expected and actual is True), incorrectNegative=int(expected and actual is False))


def tally(answers, hits):
    from . import classroom_positions

    questions, labels = freeze()
    transport, reached = classroom_positions.account(population(questions), SELECTORS, hits)
    require(answers.keys() == {q["id"] for q in questions}, "incomplete answer stream")
    counts, extra, rows, additions = defaultdict(Counter), defaultdict(Counter), [], []
    for q, y in zip(questions, labels, strict=True):
        key = q["id"]
        require(key == y["id"] and ("boolean" in answers[key]) == q["jsBoolean"], "changed lane")
        row = grade(q, y, answers[key], source_id(q) in reached)
        _record(counts, row)
        if q["jsBoolean"]:
            comparison = grade(q, y, answers[key], source_id(q) in reached, opt_in=True)
            row["withBooleanInputs"] = comparison
            _record(extra, comparison)
        rows.append(row)
    stats = {}
    for (code, lang), group in sorted(counts.items()):
        stats.setdefault(str(code), {})[lang] = group
        if (group["correctPositive"] and group["correctNegative"] and not group["wrong"]
                and not extra.get((code, lang), {}).get("wrong", 0)):
            additions.append(dict(cwe=code, language=lang, contract=NAMES[code],
                                  **{k: group[k] for k in ("positive", "negative", "positiveMissed",
                                                          "negativeRetained", "unknown")}))
    return additions, dict(transport=transport, grades=Counter(r["category"] for r in rows),
                           stats=stats, supplemental={str(code): data for (code, _), data in extra.items()},
                           rows=rows, raw=digest(answers))
