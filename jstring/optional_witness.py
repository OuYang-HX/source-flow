"""Trace the selected value on representative, independently replayed presence rows."""
from .optional_value import steps, verified
from .review_origins import _PATHS, _hop, _require, _route


def _value(term, values, row):
    op, site = term["op"], term["site"]
    if op == "invoke":
        args = {}
        for i, (actual, formal) in enumerate(zip(term["arguments"], term["parameters"], strict=True)):
            origin, path = _value(actual, values, row)
            args[i] = origin, [_hop("formal", formal, index=i),
                               _hop("argument", actual["site"], index=i), *path]
        origin, path = _trace(term["body"], row, None, args)
        return origin, [_hop("call", site), _hop("helper", term["scope"]), *path]
    if op == "read":
        origin, path = values[term["slot"]]
        return origin, [_hop("read", site, slot=term["slot"]), *path]
    if op == "pick":
        return term["source"], [_hop("provider", site, source=term["source"])]
    _require(op == "empty")
    return -1, [_hop("empty", site)]


def _trace(program, row, index, values):
    slots = {i: source for i, (source, _) in values.items()}
    for step in steps(program, row, slots):
        op, site = step["op"], step["site"]
        if op == "observe":
            value = step["values"][index]
            origin, path = _value(value, values, row)
            return origin, [_hop("observe", site), _hop("argument", value["site"], index=index), *path]
        if op == "return":
            origin, path = _value(step["value"], values, row)
            return origin, [_hop("return", site), *path]
        _require(op in ("init", "set"))
        slot = step["slot"]
        origin, path = _value(step["value"], values, row)
        values[slot] = origin, [_hop("definition", site, slot=slot), *path]
        slots[slot] = origin
    raise ValueError("observation did not reach a value")


def explain(f, side, file):
    result = verified(f, side, file)
    missing = set(result["missingRows"])
    examples = {}
    for row, origin in zip(result["reachedRows"], result["selectedOrigins"], strict=True):
        examples.setdefault((row in missing, origin), []).append(row)
    paths = []
    for (empty, source), rows in sorted(examples.items(), key=lambda e:(not e[0][0], e[1][0]))[:_PATHS]:
        value, hops = _trace(f["program"], rows[0], f["argument"], {})
        _require(value == source)
        paths.append(_route(hops, row=rows[0], missing=empty, origin=source, rowsInGroup=len(rows)))
    return dict(status="witness", paths=paths, omitted=len(examples)-len(paths))
