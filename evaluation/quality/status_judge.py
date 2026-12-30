"""Exact full-domain comparison of recorded public evidence with a paper walk."""
from __future__ import annotations

from collections import Counter, defaultdict

from .status_cases import LANG, NAMES, SELECTORS, digest, freeze, population, require, source_id


class _Unknown(Exception):
    pass


def _location(item):
    offset = item["byteOffset"]
    require(type(offset["start"]) is type(offset["end"]) is type(item["line"]) is int, "invalid location")
    return dict(byteOffset=offset, line=item["line"])


def _at(file, item):
    require(item["file"] == file, "unexpected source")
    return _location(item)


def _fact(file, answer, where, key):
    require(_at(file, answer) == where and list(answer["facts"]) == [key], "wrong selected fact")
    f = answer["facts"][key]
    if f["complete"] is False:
        require(f["reasons"], "unexplained refusal")
        if key == "guarded_events":
            require(f["status"] == "unknown" and not f["states"] and not f["before"] and not f["after"]
                    and not f["witnesses"] and f["target"] is None, "unsupported traversal asserts a result")
        raise _Unknown(f["reasons"][0])
    require(f["complete"] is True and f["reasons"] == [], "inconsistent completeness")
    return f


def _boundary(q, side):
    span = q["function"]["byteOffset"]
    pos = span[side]
    return dict(line=1 + q["source"].encode()[:pos].count(b"\n"), byteOffset=dict(start=pos, end=pos))


def _blocks(q, y, graph, protocol):
    """Map graph indices to distinct lexical sites. Check even dead bodies."""
    file, blocks, plan = q["file"], graph["blocks"], y["blocks"]
    require(graph["selectedBlock"] == 0 and graph["reachable"] is True and len(blocks) == len(plan) + 2,
            "wrong function entry or statement count")
    require(blocks[0]["kind"] == "entry" and blocks[1]["kind"] == "exit"
            and _location(blocks[0]) == _boundary(q, "start") and _location(blocks[1]) == _boundary(q, "end")
            and protocol["target"]["block"] == 1 and _at(file, protocol["target"]) == _boundary(q, "end"),
            "unconfirmed normal exit")
    by_line = {item["site"]["line"]: i for i, item in enumerate(plan)}
    require(len(plan) == len(by_line), "two instructions on one line")
    index = {}
    for i, block in enumerate(blocks):
        require(type(block["id"]) is int and block["id"] == i and block["reachable"] is True, "invalid CFG node")
        if i < 2:
            continue
        j = by_line[block["line"]]
        row = plan[j]
        positions = [row[k] for k in ("site", "inner", "statement") if k in row]
        require(j not in index and block["kind"] == row["kind"] and _location(block) in positions,
                "unconfirmed lexical instruction")
        index[j] = i

    # All events are single, exact leaves. The request may reverse them.
    for leaf, event in zip(y["order"], protocol["events"], strict=True):
        j = y["leaves"][leaf]
        require(_at(file, event) == plan[j]["site"] and event["block"] == index[j], "wrong action site")
    edges = [(e["from"], e["to"], e["kind"]) for e in graph["edges"]]
    expected = [(0, index[0], "next")]
    for j, row in enumerate(plan):
        source = index[j]
        if row["kind"] == "branch":
            expected.extend([(source, index[j + 1], "true"), (source, index[row["skip"]], "false")])
        elif row["kind"] == "statement":
            expected.append((source, index[j + 1], "next"))
        else:
            expected.append((source, 1, "return"))
    require(sorted(edges) == sorted(expected), "incorrect structural continuation")
    return {b: j for j, b in index.items()}, {(a, b): k for a, b, k in edges}


def _proof(q, y, answers):
    file, fn = q["file"], q["function"]
    f = _fact(file, answers["exit"], fn, "guarded_events")
    require(not y["stress"], "parameter limit unexpectedly accepted")
    graph = _fact(file, answers["graph"], fn, "control")
    require(f["kind"] == "guarded-events" and f["phase"] == "exit" and f["assumptions"]
            and any("boolean" in a.lower() for a in f["assumptions"]), "missing Boolean or exit premise")
    require([_at(file, p) for p in f["parameters"]] == y["parameters"], "different Boolean inputs")
    require(f["status"] == "all" and f["inputCount"] == f["reachedInputs"] == 8
            and f["states"] == f["before"] == f["after"] == list(range(8)), "incomplete exit state set")
    sites, edges = _blocks(q, y, graph, f)
    codes = {}
    terminals = (r for r in y["blocks"] if r["kind"] == "return")
    for answer, term in zip(answers["values"], terminals, strict=True):
        literal = _fact(file, answer, term["literal"], "value")
        require(literal["kind"] == "integer" and type(literal["value"]) is int
                and literal["value"] == term["value"], "wrong terminal value")
        codes[term["leaf"]] = literal["value"]

    rows = {}
    for w in f["witnesses"]:
        flags = w["inputs"]
        require(len(flags) == 3 and all(type(b) is bool for b in flags), "invalid Boolean input")
        ordinal = 4 * flags[0] + 2 * flags[1] + flags[2]
        require(ordinal not in rows and type(w["supportCount"]) is int and w["supportCount"] == 1
                and w["repeated"] is False and type(w["before"]) is type(w["after"]) is int
                and w["before"] == w["after"] == ordinal, "non-singleton or inconsistent row")
        route = w["blocks"]
        require(route[0] == 0 and route[-1] == 1 and all(type(i) is int for i in route)
                and len(set(route)) == len(route), "incomplete path")
        trace = [sites[i] for i in route[1:-1]]
        arcs = [edges[a, b] for a, b in zip(route, route[1:])]
        actions = [y["blocks"][i]["leaf"] for i in trace if "leaf" in y["blocks"][i]]
        require([i for i in actions if i < 3] == [i for i, bit in enumerate(flags) if bit],
                "different input observations")
        row = dict(row=ordinal, inputs=flags, trail=trace,
                   tests=[edge == "true" for edge in arcs if edge in {"true", "false"}],
                   actions=[i for i in actions if i >= 3], result=codes[actions[-1]])
        require(row == y["paths"][ordinal], "different path, conditional edge or terminal")
        rows[ordinal] = row
    require(sorted(rows) == list(range(8)), "missing input witnesses")
    return [rows[i] for i in range(8)]


def compare(policy, rows):
    """Use only explicit policy data and measured actions, never the labels."""
    if [r["row"] for r in rows] != list(range(8)):
        return None
    kind = policy["kind"]
    if kind in {"report", "check"}:
        mask = policy["cases"]
        if len(mask) != 8 or not all(type(b) is bool for b in mask) or not any(mask) or all(mask):
            return None
    if kind == "report":
        yes, no = set(policy["errorCodes"]), set(policy["ordinaryCodes"])
        if (not policy["throughResult"] or not yes or not no or yes & no
                or any(r["result"] not in yes | no for r in rows)):
            return None
        return [r["row"] for r in rows if mask[r["row"]] and r["result"] not in yes]
    if kind == "check":
        if policy["declaredInfrequent"] is not True or len(policy["gates"]) != 1:
            return None
        return [r["row"] for r in rows if mask[r["row"]] != (policy["gates"][0] in r["actions"])]
    require(kind == "resume", "unsupported status requirement")
    mark = policy["completion"]
    if not policy["nextAction"] or len(policy["destinations"]) != 1:
        return None
    reached = [row for row in rows if mark in row["actions"]]
    if not reached:
        return None
    return [row["row"] for row in reached if
            row["actions"][row["actions"].index(mark) + 1:][:1] != policy["destinations"]]


def grade(q, y, result, anchored):
    rows, deviations, wrong, reasons = [], None, False, []
    try:
        require(("plain" in result) == q["file"].endswith(".js"), "different JavaScript lane")
        if "plain" in result:
            try:
                _fact(q["file"], result["plain"], q["function"], "guarded_events")
            except _Unknown:
                pass
            else:
                raise ValueError("unqualified JavaScript parameter domain")
        rows = _proof(q, y, result)
        deviations = compare(q["policy"], rows)
    except _Unknown as exc:
        reasons = [str(exc)]
    except ValueError as exc:
        wrong, reasons = True, [str(exc)]
    except (TypeError, KeyError, IndexError, AttributeError):
        wrong, reasons = True, ["malformed evidence"]

    expected = y["changed"]
    direct = None if deviations is None else bool(deviations)
    actual = direct if anchored else None
    if wrong:
        category = "wrong-proof"
    elif expected is None:
        category = "overclaim" if direct is not None else "guarded" if rows else "guard-unresolved"
    elif deviations is not None and deviations != y["wrong"]:
        category = "wrong-verdict"
    elif not anchored:
        category = "missing-position"
    else:
        category = "conditional" if actual is not None else "unknown"
    return dict(id=q["id"], family=y["family"], cwe=y["cwe"], language=LANG[q["file"].rsplit(".", 1)[1]],
                expected=expected, direct=direct, actual=actual, anchored=anchored, category=category,
                stress=y["stress"], witnesses=len(rows), expectedRows=y["wrong"], observedRows=deviations,
                reasons=reasons)


def tally(answers, hits):
    from . import classroom_positions

    questions, labels = freeze()
    transport, reached = classroom_positions.account(population(questions), SELECTORS, hits)
    require(answers.keys() == {q["id"] for q in questions}, "incomplete response set")
    counts, details, additions = defaultdict(Counter), [], []
    for q, y in zip(questions, labels, strict=True):
        require(q["id"] == y["id"], "misaligned labels")
        row = grade(q, y, answers[q["id"]], source_id(q) in reached)
        details.append(row)
        category, expected, actual = row["category"], row["expected"], row["actual"]
        group = counts[y["cwe"], row["language"]]
        group.update(items=1, anchored=int(row["anchored"]), measured=int(row["witnesses"] == 8),
                     witnesses=row["witnesses"], stress=int(row["stress"]),
                     wrong=int(category in {"wrong-proof", "wrong-verdict", "overclaim"}))
        if expected is None:
            group.update(guards=1, guarded=int(category == "guarded"),
                         unresolvedGuard=int(category == "guard-unresolved"), overclaim=int(category == "overclaim"))
        else:
            group.update(positive=int(expected), negative=int(not expected), conditional=1,
                         positiveMissed=0, negativeRetained=int(not expected), unknown=int(actual is None),
                         correctPositive=int(expected and actual is True and category == "conditional"),
                         correctNegative=int(not expected and actual is False and category == "conditional"),
                         positiveUnknown=int(expected and actual is None), negativeUnknown=int(not expected and actual is None),
                         incorrectPositive=int(not expected and actual is True),
                         incorrectNegative=int(expected and actual is False))
    stats = {}
    for (number, lang), group in sorted(counts.items()):
        stats.setdefault(str(number), {})[lang] = group
        if group["correctPositive"] and group["correctNegative"] and not group["wrong"]:
            additions.append(dict(cwe=number, language=lang, contract=NAMES[number],
                                  **{field: group[field] for field in ("positive", "negative", "positiveMissed",
                                                                        "negativeRetained", "unknown")}))
    return additions, dict(transport=transport, grades=Counter(r["category"] for r in details),
                           stats=stats, rows=details, raw=digest(answers))
