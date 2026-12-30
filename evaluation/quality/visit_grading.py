"""Offline comparison of complete finite assertion tables. No source evaluation.

Rows pair both modes for one Boolean input. A malformed decision raises
ValueError. A coherent but incorrect prediction remains in the denominator.
Witness validation covers target visits and assertion stops, not branch replay.
"""

MODES = ("enabled", "disabled")
FIRST = dict(passed="pass", stopped="fail", skipped="skip", earlierStop="prior",
             returned="return", bypassed="bypass")
EMPTY = dict(verdict="unknown", reached=None, checked=None, rows={}, counts={}, witnesses=[])


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _nat(value):
    return type(value) is int and value >= 0


def _point(item, case):
    offset = item["byteOffset"]
    a, b = offset["start"], offset["end"]
    _check(item["file"] == case["file"] and set(offset) == {"start", "end"}
           and _nat(a) and _nat(b) and a < b <= len(case["source"].encode()), "invalid location")
    _check(_nat(item["line"]) and item["line"] == case["source"].encode().count(b"\n", 0, a) + 1,
           "invalid line")
    return a, b


def _witness(case, witness, rows, outcome, enabled):
    args = witness["arguments"]
    _check(type(args) is list and len(args) == case["arity"] and all(type(x) is bool for x in args),
           "invalid witness arguments")
    bits = sum(x << i for i, x in enumerate(args))
    _check(bits == min(rows), "unexpected witness row")
    path = witness["path"]
    _check(type(path) is list, "invalid path")
    hits = []
    for i, step in enumerate(path):
        point = _point(step, case)
        kind, value = step["kind"], step["value"]
        _check(type(kind) is str and kind and (value is None or type(value) is bool), "invalid step")
        target = (case["start"], case["end"])
        if point == target:
            _check(kind == "assert", "invalid target step")
            hits.append(i)
        if kind == "assert":
            stopped = i == len(path) - 1 and outcome in ("stopped", "earlierStop", "later")
            _check(value is ((not stopped) if enabled else None), "invalid assertion observation")
    if outcome == "later":
        _check(_nat(witness["visit"]) and witness["visit"] == len(hits) > 1
               and hits[-1] == len(path) - 1, "invalid later failure path")
    elif outcome in ("passed", "stopped", "skipped"):
        _check(hits == [len(path) - 1], "invalid first visit path")
    else:
        _check(not hits, "unexpected target visit")
        if outcome == "earlierStop":
            _check(path and path[-1]["kind"] == "assert", "missing earlier stop")
    return bits


def _row(row, enabled):
    first, visits, failed = row["first"], row["visits"], row["failed"]
    allowed = ("pass", "fail", "prior") if enabled else ("skip",)
    _check(first in allowed + ("return", "bypass") and _nat(visits) and type(failed) is bool
           and (visits > 0) == (first in ("pass", "fail", "skip"))
           and (first != "fail" or (visits == 1 and failed))
           and (not failed or first == "fail" or (first == "pass" and visits > 1)),
           "impossible first outcome, visits or failure")
    return dict(first=first, visits=visits, failed=failed)


def _mode(case, table, enabled):
    size = 1 << case["arity"]
    groups, counts = table["rows"], table["counts"]
    _check(type(groups) is dict and type(counts) is dict and groups.keys() == counts.keys() == FIRST.keys(),
           "invalid outcome keys")
    first = {}
    for key, indexes in groups.items():
        _check(type(indexes) is list and _nat(counts[key]) and len(indexes) == counts[key], "invalid count")
        for i in indexes:
            _check(_nat(i) and i < size and i not in first, "invalid partition")
            first[i] = FIRST[key]
    _check(len(first) == size, "incomplete partition")
    checked = counts["passed"] + counts["stopped"]
    reached = checked + counts["skipped"]
    verdict = ("unreachable" if not reached else "skipped" if not enabled else
               "mixed" if counts["passed"] and counts["stopped"] else
               "always-pass" if counts["passed"] else "always-stop")
    visits, failures = table["visitCounts"], table["failureRows"]
    repeat = table["mayRepeat"]
    _check(type(repeat) is bool and type(visits) is list and len(visits) == size
           and all(_nat(n) and n <= (512 if repeat else 1) for n in visits), "invalid visits")
    _check(type(failures) is list and all(_nat(i) and i < size for i in failures)
           and failures == sorted(set(failures)), "invalid failure rows")
    _check(table["verdictScope"] == "first-visit" and table["verdict"] == verdict
           and table["anyVisitFails"] is bool(failures), "invalid verdict")
    for key, total in dict(reached=reached, checked=checked, totalVisits=sum(visits),
                           failingInputs=len(failures)).items():
        _check(_nat(table[key]) and table[key] == total, "invalid " + key)
    failed = set(failures)
    result = [_row(dict(first=first[i], visits=n, failed=i in failed), enabled)
              for i, n in enumerate(visits)]
    pending = {k for k in groups if groups[k]}
    _check(type(table["witnesses"]) is list, "invalid witnesses")
    for witness in table["witnesses"]:
        key = witness["outcome"]
        pending.remove(key)
        _witness(case, witness, groups[key], key, enabled)
    _check(not pending, "missing first witness")
    later = failed - set(groups["stopped"])
    witness = table["laterFailureWitness"]
    if later:
        i = _witness(case, witness, later, "later", enabled)
        _check(witness["visit"] == visits[i], "wrong later visit")
    else:
        _check(witness is None, "unexpected later witness")
    return result


def _decision(case, reply):
    reason, answer, diagnostics = reply["reason"], reply["answer"], reply["diagnostics"]
    solved = reason == "solved"
    _check(set(reply) == {"reason", "answer", "diagnostics"}
           and reason in ("solved", "unsupported", "exhausted")
           and type(diagnostics) is list and all(type(d) is str and d.strip() for d in diagnostics)
           and bool(diagnostics) != solved, "invalid decision")
    if answer is None:
        _check(not solved, "missing answer")
        return None
    fact = answer["facts"]["finite_assertions"]
    target = case["start"], case["end"]
    _check(_point({"line": fact["line"], **answer}, case) == _point({"file": case["file"], **fact}, case) == target
           and fact["kind"] == "finite-assertions" and fact["status"] == reason
           and fact["complete"] is solved and fact["reasons"] == diagnostics, "scope or status mismatch")
    if not solved:
        _check(fact["inputs"] is fact["universe"] is None and fact["domain"] == "unknown"
               and fact["parameters"] == fact["assumptions"] == [] and not fact.get("evidence")
               and all(fact[m] == EMPTY for m in MODES), "partial unknown answer")
        return None
    size = 1 << case["arity"]
    params = fact["parameters"]
    _check(_nat(fact["inputs"]) and _nat(fact["universe"]) and fact["inputs"] == fact["universe"] == size
           and fact["domain"] == "all-boolean-inputs" and type(params) is list and len(params) == case["arity"]
           and type(fact["assumptions"]) is list and all(type(a) is str for a in fact["assumptions"]),
           "invalid domain")
    last = 0
    for param in params:
        start, end = _point(param, case)
        _check(last <= start < end <= case["start"], "invalid parameter order")
        last = end
    result = {m: _mode(case, fact[m], m == "enabled") for m in MODES}
    _check(fact["enabled"]["mayRepeat"] == fact["disabled"]["mayRepeat"], "repeat mismatch")
    for on, off in zip(result["enabled"], result["disabled"], strict=True):
        _check(on["visits"] <= off["visits"] and
               (on["first"] not in ("return", "bypass") or on["first"] == off["first"]),
               "incompatible modes")
    return result


def _counts():
    return dict(total=0, correct=0, wrong=0, unknown=0)


def _stats():
    return dict(cases=_counts(), rows=_counts(), modes={m: _counts() for m in MODES})


def _add(counts, status):
    counts["total"] += 1
    counts[status] += 1


def _score(case, reply, report):
    key, group, outcomes = case["id"], case["group"], case["outcomes"]
    _check(type(case["file"]) is str and case["file"] and type(case["source"]) is str
           and type(group) is str and group and _nat(case["arity"])
           and _nat(case["start"]) and _nat(case["end"])
           and case["start"] < case["end"] <= len(case["source"].encode()), "invalid case")
    actual = _decision(case, reply)
    record = dict(id=key, group=group, reason=reply["reason"], diagnostics=reply["diagnostics"])
    if outcomes is None:
        report["controls"].append(dict(record, passed=actual is None))
        return
    _check(type(outcomes) is list and len(outcomes) == 1 << case["arity"], "invalid reference size")
    stats = report["overall"], report["groups"].setdefault(group, _stats()), _stats()
    default = "unknown" if actual is None else "correct"
    case_status = default
    seen = set()
    for row in outcomes:
        bits = row["bits"]
        _check(_nat(bits) and bits < len(outcomes) and bits not in seen, "invalid reference row")
        seen.add(bits)
        row_status = default
        for mode in MODES:
            expected = _row(row[mode], mode == "enabled")
            status = default
            if actual is not None and expected != actual[mode][bits]:
                status = row_status = case_status = "wrong"
                report["errors"].append(dict(id=key, group=group, bits=bits, mode=mode,
                                             expected=expected, actual=actual[mode][bits]))
            for summary in stats:
                _add(summary["modes"][mode], status)
        for summary in stats:
            _add(summary["rows"], row_status)
    for summary in stats:
        _add(summary["cases"], case_status)
    report["records"].append(dict(record, status=case_status, rows=stats[-1]["rows"], modes=stats[-1]["modes"]))
    if actual is None:
        report["unknowns"].append(record)


def grade(cases, replies):
    """Return JSON-ready stats, excluding null-outcome controls from all denominators."""
    report = dict(overall=_stats(), groups={}, controls=[], errors=[], unknowns=[], records=[])
    key = None
    try:
        _check(type(cases) is list and type(replies) is dict, "expected case list and reply mapping")
        ids = [case["id"] for case in cases]
        _check(len(ids) == len(set(ids)) and set(ids) == replies.keys(), "duplicate or mismatched ids")
        for case in cases:
            key = case["id"]
            _score(case, replies[key], report)
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, OverflowError) as exc:
        raise ValueError(f"invalid visit data for {key!r}: {exc}") from exc
    return report
