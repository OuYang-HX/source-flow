"""Verify saved public observations. Policy decisions use only returned evidence."""
from __future__ import annotations

from collections import Counter, defaultdict

from .shared_cases import LANG, NAMED, NAMES, SELECTORS, digest, freeze, population, require, scope, source_id


class _Unknown(Exception):
    pass


def _pos(row):
    span = row["byteOffset"]
    require(type(row["line"]) is type(span["start"]) is type(span["end"]) is int, "invalid position")
    return dict(line=row["line"], byteOffset=span)


def _at(file, row):
    require(row["file"] == file, "different drawing file")
    return _pos(row)


def _fact(q, reply, site, key):
    require(_at(q["file"], reply) == site and list(reply["facts"]) == [key], "wrong selection or fact")
    f = reply["facts"][key]
    if f["complete"] is False:
        require(f["reasons"], "unexplained refusal")
        if key == "interleavings":
            require(f["status"] == f["order"] == "unknown" and not any(
                f[k] for k in ("witnesses", "waiting", "lanes", "initial", "assumptions"))
                and all(f[k] is None for k in ("states", "transitions", "target", "peer")),
                "refusal with a schedule")
        elif key == "event_balance":
            require(f["status"] == "unknown" and not f["witnesses"] and not f["balances"] and not f["states"],
                    "refusal with local totals")
        raise _Unknown(f["reasons"][0])
    require(f["complete"] is True and f["reasons"] == [], "conflicting completeness")
    return f


def _point(q, routine, side):
    offset = routine["byteOffset"][side]
    return dict(line=1 + q["source"].encode()[:offset].count(b"\n"), byteOffset=dict(start=offset, end=offset))


def _chain(q, lane, reply):
    routine, sites = lane["routine"], lane["calls"]
    f = _fact(q, reply, routine, "control")
    blocks = f["blocks"]
    require(f["selectedBlock"] == 0 and f["reachable"] is True and len(blocks) == len(sites) + 2
            and all(b["id"] == i and b["reachable"] is True for i, b in enumerate(blocks))
            and blocks[0]["kind"] == "entry" and blocks[1]["kind"] == "exit"
            and _pos(blocks[0]) == _point(q, routine, "start") and _pos(blocks[1]) == _point(q, routine, "end"),
            "incomplete routine entry or exit")
    path = []
    for block, site in zip(sorted(blocks[2:], key=lambda r: r["line"]), sites, strict=True):
        real, expected = _pos(block), site["byteOffset"]
        offsets = real["byteOffset"]
        suffix = q["source"].encode()[expected["end"]:offsets["end"]]
        require(block["kind"] == "statement" and real["line"] == site["line"]
                and offsets["start"] == expected["start"] and offsets["end"] >= expected["end"]
                and suffix in (b"", b";"), "wrong marker statement")
        path.append(block["id"])
    chain = [0, *path, 1]
    require(sorted((e["from"], e["to"], e["kind"]) for e in f["edges"]) ==
            sorted((a, b, "next") for a, b in zip(chain, chain[1:])), "not one complete lane")
    return path


def _balance(q, y, i, path, reply):
    lane, spec = q["locations"][i], q["balances"][i]
    f = _fact(q, reply, lane["routine"], "event_balance")
    target = f["target"]
    require(f["kind"] == "event-balance" and f["assumptions"] and f["phase"] == "exit"
            and target["block"] == 1 and _at(q["file"], target) == _point(q, lane["routine"], "end"),
            "unconfirmed independent draft boundary")
    for site, ref, item, block in zip(lane["calls"], spec["events"], f["events"], path, strict=True):
        require(_at(q["file"], item) == site and item["block"] == block
                and type(item["delta"]) is int and item["delta"] == ref["delta"], "wrong local change")
    value, = f["balances"]
    w, = f["witnesses"]
    require(type(value) is int and value == y["values"][i] and f["before"] == f["after"] == [value]
            and f["states"] == [dict(balance=value, everOutside=False)]
            and f["status"] == f["currentStatus"] == "all" and w["blocks"] == [0, *path, 1]
            and w["repeated"] is False and w["before"] == w["after"] == value
            and w["everOutsideBefore"] is w["everOutsideAfter"] is False,
            "unsupported terminal copy value")
    return value


def _events(f, word):
    """Replay a single engine word. Never generate a successor or an alternative word."""
    held = list(f["initial"])
    progress, history = [0, 0], []
    for side in word:
        require(type(side) is int and side in {1, 2}, "unknown lane")
        i = side - 1
        at = progress[i]
        history.append((i, at))
        action = f["lanes"][i][at]["action"]
        if action != 0:
            k = abs(action) - 1
            require(held[k] == (0 if action > 0 else side), "unavailable ticket in witness")
            held[k] = side if action > 0 else 0
        progress[i] += 1
    blocked, enabled = [], []
    for i, lane in enumerate(f["lanes"]):
        if progress[i] < len(lane):
            step = lane[progress[i]]["action"]
            if step > 0 and held[step-1] != 0:
                blocked.append(i + 1)
            else:
                enabled.append(i + 1)
    lhs = (0, f["lanes"][0].index(f["target"]))
    rhs = (1, f["lanes"][1].index(f["peer"]))
    order = "unobserved"
    if lhs in history and rhs in history:
        order = "before" if history.index(lhs) < history.index(rhs) else "after"
    return dict(progress=progress, order=order, owners=held, blocked=blocked), enabled


def _audit(q, y, index, reply, paths):
    request = q["requests"][index]
    f = _fact(q, reply, request["site"], "interleavings")
    require(not y["invalid"], "malformed lane contract was accepted")
    expected = y["audits"][index]
    require(f["kind"] == "interleavings" and f["assumptions"] and f["initial"] == request["contract"]["initial"]
            and len(f["lanes"]) == 2, "wrong schedule contract")
    for i, lane in enumerate(f["lanes"]):
        for step, site, action, block in zip(lane, q["locations"][i]["calls"], y["actions"][i], paths[i], strict=True):
            require(_at(q["file"], step) == site and type(step["action"]) is int
                    and step["action"] == action and step["block"] == block, "wrong lane, step or ticket")
        require(lane[y["pairs"][index][i]] == f[("target", "peer")[i]], "wrong selected event")
    require(all(f[k] == expected[k] for k in ("states", "transitions", "order", "status")),
            "incorrect joint state, order or termination projection")
    terminals, waits = [], []
    for kind in ("witnesses", "waiting"):
        for w in f[kind]:
            record, ready = _events(f, w["schedule"])
            require(all(w[k] == value for k, value in record.items()), "inconsistent replay")
            if kind == "witnesses":
                require(not ready, "unfinished schedule presented as maximal")
                terminals.append(digest(record))
            else:
                require(ready and len(record["blocked"]) == 1, "unconfirmed temporary wait")
                waits.extend(record["blocked"])
    require(sorted(terminals) == sorted(map(digest, expected["endpoints"])) and sorted(waits) == expected["waiting"],
            "omitted endpoint or wait")
    return f


def _point_index(reply, i):
    side = "target" if i == 0 else "peer"
    return reply["lanes"][i].index(reply[side])


def decide(policy, replies, copies):
    """Compare only complete reported projections. No schedule search here."""
    if not replies or any(f["status"] != "finish" or not f["witnesses"] for f in replies):
        return None, dict(reason="joint completion is not universal")
    first = replies[0]

    def witness(i, j):
        return dict(query=i, terminal=j, schedule=replies[i]["witnesses"][j]["schedule"])

    if policy["kind"] == "copies":
        if not (policy["sameEdition"] and policy["privateDrafts"] and policy["onlyListedWriters"]
                and len(set(policy["initial"])) == 1 and len(copies) == 2):
            return None, dict(reason="independent drafts or common publication not established")
        return copies[0] != copies[1], dict(basis="joint finish and singleton local exit balances",
                                           values=copies, **witness(0, 0))
    if not all(any(step["action"] for step in lane) for lane in first["lanes"]):
        return None, dict(reason="no synchronization attempt on both lanes")
    if policy["kind"] == "handoff":
        if not policy["samePalette"] or not policy["requirePublication"]:
            return None, dict(reason="no common publication requirement")
        for j, w in enumerate(first["witnesses"]):
            if w["order"] == "after":
                return True, dict(basis="sample before publication", **witness(0, j))
        if first["order"] == "before":
            return False, dict(basis="publication before sample on all maximal words", query=0)
        return None, dict(reason="no decisive publication order")

    require(policy["kind"] == "window", "unsupported policy")
    if not all(policy[k] for k in ("sameBoard", "exclusive", "changesBoard")):
        return None, dict(reason="exclusive interval or same-board change not declared")
    opening, closing = replies
    require(opening["peer"] == closing["peer"] and opening["lanes"] == closing["lanes"]
            and opening["initial"] == closing["initial"], "different schedules for two boundaries")
    start = _point_index(opening, 0)
    end = _point_index(closing, 0)
    mark = _point_index(opening, 1)
    require(start < end, "inverted interval")
    for i, f in enumerate(replies):
        for j, w in enumerate(f["witnesses"]):
            points = [[p for p, lane in enumerate(w["schedule"]) if lane == k] for k in (1, 2)]
            if points[0][start] < points[1][mark] < points[0][end]:
                return True, dict(basis="one word has a mutation inside the stroke", **witness(i, j))
    if opening["order"] == "after":
        return False, dict(basis="mutation precedes every opening", query=0)
    if closing["order"] == "before":
        return False, dict(basis="mutation follows every closing", query=1)
    return None, dict(reason="separate pairwise orders do not prove a joint interval property")


def grade(q, y, result, anchored):
    direct, proof, wrong, complete = None, {}, False, False
    try:
        require(len(result["schedules"]) == len(q["requests"]), "missing schedule response")
        paths = [_chain(q, lane, r) for lane, r in zip(q["locations"], result["graphs"], strict=True)]
        require(len(result["balances"]) == len(q["balances"]), "missing local balance")
        copies = [_balance(q, y, i, paths[i], r) for i, r in enumerate(result["balances"])]
        observations, unresolved = [], []
        for idx, reply in enumerate(result["schedules"]):
            try:
                observations.append(_audit(q, y, idx, reply, paths))
            except _Unknown as exc:
                unresolved.append(str(exc))
        if unresolved:
            proof = dict(reason=unresolved[0], refused=len(unresolved))
        else:
            complete = True
            direct, proof = decide(q["policy"], observations, copies)
    except _Unknown as exc:
        proof = dict(reason=str(exc))
    except ValueError as exc:
        wrong, proof = True, dict(reason=str(exc))
    except (IndexError, KeyError, TypeError, AttributeError):
        wrong, proof = True, dict(reason="malformed proof")
    expected = y["changed"]
    actual = direct if anchored else None
    if wrong:
        category = "wrong-proof"
    elif expected is None:
        category = "overclaim" if direct is not None else "guarded" if complete else "guard-unresolved"
    elif direct is not None and direct is not expected:
        category = "wrong-verdict"
    elif not anchored:
        category = "missing-position"
    else:
        category = "conditional" if actual is not None else "unknown"
    language = LANG[q["file"].rsplit(".", 1)[1]]
    return dict(id=q["id"], family=y["family"], cwe=y["cwe"], language=language, category=category,
                expected=expected, direct=direct, actual=actual, complete=complete, anchored=anchored,
                proof=proof, named362=(language in NAMED if y["cwe"] == 362 else None))


def tally(answers, hits):
    from . import classroom_positions

    questions, labels = freeze()
    transport, included = classroom_positions.account(population(questions), SELECTORS, hits)
    require(answers.keys() == {q["id"] for q in questions}, "incomplete answer roster")
    groups, details, additions = defaultdict(Counter), [], []
    for q, y in zip(questions, labels, strict=True):
        require(q["id"] == y["id"], "mismatched contract label")
        row = grade(q, y, answers[q["id"]], source_id(q) in included)
        details.append(row)
        data = groups[row["cwe"], row["language"]]
        category, expected, actual = row["category"], row["expected"], row["actual"]
        data.update(items=1, anchored=int(row["anchored"]), measured=int(row["complete"]),
                    wrong=int(category in {"wrong-proof", "wrong-verdict", "overclaim"}))
        if expected is None:
            data.update(guards=1, guarded=int(category == "guarded"),
                        unresolvedGuard=int(category == "guard-unresolved"), overclaim=int(category == "overclaim"))
        else:
            data.update(positive=int(expected), negative=int(not expected), conditional=1,
                        positiveMissed=0, negativeRetained=int(not expected), unknown=int(actual is None),
                        correctPositive=int(expected and actual is True), correctNegative=int(not expected and actual is False),
                        positiveUnknown=int(expected and actual is None), negativeUnknown=int(not expected and actual is None),
                        incorrectPositive=int(not expected and actual is True), incorrectNegative=int(expected and actual is False))
    cells = scope()
    stats = {}
    for (code, lang), data in sorted(groups.items()):
        stats.setdefault(str(code), {})[lang] = data
        if (cells[str(code)][lang] == "open" and data["correctPositive"] and data["correctNegative"]
                and not data["wrong"]):
            additions.append(dict(cwe=code, language=lang, contract=NAMES[code],
                                  **{k: data[k] for k in ("positive", "negative", "positiveMissed",
                                                         "negativeRetained", "unknown")}))
    return additions, dict(transport=transport, grades=Counter(d["category"] for d in details), stats=stats,
                           named362=sorted(NAMED), other362=sorted(set(LANG.values()) - NAMED),
                           rows=details, raw=digest(answers))
